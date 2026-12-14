"""Official grading population (Step 15C): the manual `pop_fetch` job and the shared ingest.

Two routes, one parser per grader: the host fetcher (CGC) and the user's own Chrome through the extension (PSA, ...,
see `pop_queue`). Both end in `ingest_rows`: rows -> match to our cards of the set -> `store_grade_pop`. Never scheduled,
not part of the daily update (census changes monthly). Pop is an override of the PriceCharting number, never a requirement."""
import asyncio
import logging
from datetime import datetime

from app.core.time import utcnow
from app.db.mongo import get_db
from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.providers.pop import cgc
from app.providers.price.match import norm
from app.services.pricing.pop_match import match_rows
from app.services.pricing.pricing import tracked_card_ids
from app.services.pricing.sales import store_grade_pop
from app.services.system import jobs

log = logging.getLogger(__name__)
TYPE = "pop_fetch"
MAX_PAGES = 40
CAP = 50          # unmatched entries kept in the job record


class Cancelled(Exception):
    pass


# grader -> how it is read. via "fetcher": the host fetcher; via "extension": the user's Chrome (services/pop_queue).
GRADERS: dict[str, dict] = {
    "CGC": {"via": "fetcher", "site": "cgc", "source": "cgc", "label": "CGC"},
    "PSA": {"via": "extension", "source": "psa", "label": "PSA"},
}


def grader_info(grader: str) -> dict:
    g = GRADERS.get((grader or "").upper())
    if not g:
        raise ValueError(f"no population report for grader {grader!r}")
    return g


# ---- sets ---------------------------------------------------------------------------------------------------------

async def sets_for(db, scope: str, set_ids: list[str] | None = None) -> list[dict]:
    """Our set docs to read. `owned` = sets of tracked cards (collection + wishlist), `sets` = the given ids
    (external ids, e.g. `sv3pt5`), `all` is not offered (hundreds of page loads)."""
    if scope == "owned":
        ids = list(await tracked_card_ids(db))
        ext = {c["set"]["id"] async for c in db.cards.find({"_id": {"$in": ids}, "kind": {"$ne": "sealed"}}, {"set.id": 1})
               if (c.get("set") or {}).get("id")}
    elif scope == "sets":
        ext = set(set_ids or [])
    else:
        raise ValueError(f"unknown scope {scope!r}")
    return [s async for s in db.sets.find({"external_id": {"$in": sorted(ext)}}).sort("release_date", -1)]


async def get_mapping(db, grader: str, set_ext_id: str) -> dict | None:
    return await db.grader_sets.find_one({"_id": f"{grader}|{set_ext_id}"})


async def save_mapping(db, grader: str, set_doc: dict, url: str, confirmed: bool, name: str | None = None) -> dict:
    doc = {"_id": f"{grader}|{set_doc['external_id']}", "grader": grader, "set_id": set_doc["external_id"], "url": url,
           "name": name, "confirmed": confirmed, "updated_at": utcnow()}
    await db.grader_sets.replace_one({"_id": doc["_id"]}, doc, upsert=True)
    return doc


async def _read(client: FetcherClient, site: str, url: str, **kw):
    r = await client.fetch(site, url, **kw)
    return r.html if r.status == "ok" and r.html else None


async def resolve_set(db, client, grader: str, set_doc: dict) -> tuple[dict | None, list[dict]]:
    """(mapping, candidates). A stored mapping wins and is never re-searched. CGC: series list -> series page -> set row by
    printed code (else name). Exactly one hit is saved unconfirmed (`confirmed: false`); none / several = (None, candidates)
    and the user confirms through `POST /api/admin/pop-sets`."""
    stored = await get_mapping(db, grader, set_doc["external_id"])
    if stored:
        return stored, []
    info = grader_info(grader)
    html = await _read(client, info["site"], cgc.GAME_URL, wait_ms=3000)
    series = cgc.find_series(cgc.parse_links(html or ""), set_doc.get("series") or "", norm)
    if not series:
        return None, []
    html = await _read(client, info["site"], series["url"], wait_ms=3000)
    hits = cgc.find_sets(cgc.parse_links(html or ""), set_doc["name"], set_doc.get("ptcgo_code"), norm)
    if len(hits) == 1:
        return await save_mapping(db, grader, set_doc, hits[0]["url"], False, hits[0]["text"]), []
    return None, [{"name": h["text"], "url": h["url"]} for h in hits]


async def read_set_rows(client, grader: str, url: str, control=None) -> tuple[list[dict], str | None]:
    """All rows of a set report: `?page=N` slices (50 rows) until one comes back empty. (rows, error)."""
    info = grader_info(grader)
    rows: list[dict] = []
    for n in range(1, MAX_PAGES + 1):
        if control:
            await control()
        r = await client.fetch(info["site"], cgc.page_url(url, n), wait_selector=cgc.WAIT_SELECTOR)
        page = cgc.parse_set_page(r.html) if r.status == "ok" else {"rows": []}
        if not page["rows"]:
            if n == 1:
                return rows, r.detail or f"no table on page 1 ({r.status})"
            break
        rows += page["rows"]
    return rows, None


# ---- ingest (shared by the fetcher route and the extension route) ---------------------------------------------------

async def ingest_rows(db, grader: str, set_ext_id: str, rows: list[dict], url: str | None = None,
                      at: datetime | None = None) -> dict:
    """Match `rows` to the cards of our set and store them. Returns `{updated, unmatched_cards, unused_rows}`."""
    info = grader_info(grader)
    cards = [c async for c in db.cards.find({"set.id": set_ext_id, "kind": {"$ne": "sealed"}},
                                            {"name": 1, "number": 1, "rarity": 1})]
    m = match_rows(rows, cards)
    updated = 0
    for card_id, row in m["matched"].items():
        if await store_grade_pop(db, card_id, {grader: row["pop"]}, source=info["source"], at=at, url=url,
                                 top={grader: {k: v for k, v in (row.get("top") or {}).items() if v}} if row.get("top") else None):
            updated += 1
    return {"updated": updated, "unmatched_cards": m["unmatched_cards"], "unused_rows": m["unused_rows"]}


# ---- the job -----------------------------------------------------------------------------------------------------------

async def _control(db, job):
    while True:
        c = await jobs.get_control(db, job)
        if c == "cancel":
            raise Cancelled()
        if c != "pause":
            return
        await asyncio.sleep(1)


async def run(grader: str, scope: str = "owned", set_ids: list[str] | None = None, trigger: str = "manual",
              client: FetcherClient | None = None) -> dict:
    """Fetcher route (CGC). Raises `jobs.JobRunning`; otherwise never raises. Sequential, paced by the fetcher."""
    grader = grader.upper()
    info = grader_info(grader)
    if info["via"] != "fetcher":
        raise ValueError(f"{grader} is read through the extension, see pop_queue")
    db = get_db()
    job = await jobs.start(db, TYPE, trigger)
    stats = {"grader": grader, "scope": scope, "sets_total": 0, "sets_done": 0, "current": None, "cards_updated": 0,
             "unmatched": [], "unmatched_n": 0, "needs_confirm": [], "errors": [], "summary": None}
    status, error = "ok", None
    try:
        client = client or FetcherClient()
        await client.status()
        sets = await sets_for(db, scope, set_ids)
        stats["sets_total"] = len(sets)
        await jobs.progress(db, job, stats)

        async def control():
            await _control(db, job)

        for s in sets:
            stats["current"] = s["name"]
            await jobs.progress(db, job, stats)
            try:
                mapping, cands = await resolve_set(db, client, grader, s)
                if not mapping:
                    stats["needs_confirm"].append({"set_id": s["external_id"], "name": s["name"], "candidates": cands})
                    status = "partial"
                    continue
                rows, err = await read_set_rows(client, grader, mapping["url"], control)
                if err and not rows:
                    stats["errors"].append(f"{s['name']}: {err}")
                    status = "partial"
                    continue
                out = await ingest_rows(db, grader, s["external_id"], rows, mapping["url"])
                stats["cards_updated"] += out["updated"]
                stats["unmatched_n"] += len(out["unmatched_cards"])
                room = CAP - len(stats["unmatched"])
                stats["unmatched"] += [{"set": s["name"], **u} for u in out["unmatched_cards"][:max(room, 0)]]
            except FetcherUnavailable:
                raise
            except Cancelled:
                raise
            except Exception as e:  # noqa: BLE001 - one set failing must not stop the others
                log.exception("pop fetch of %s failed", s["name"])
                stats["errors"].append(f"{s['name']}: {e}")
                status = "partial"
            stats["sets_done"] += 1
        stats["current"] = None
    except Cancelled:
        status = "cancelled"
    except FetcherUnavailable as e:
        status, error = "error", f"fetcher not running ({e})"
    except Exception as e:  # noqa: BLE001
        status, error = "error", str(e)
        log.exception("pop_fetch failed")
    stats["summary"] = (f"{grader}: {stats['sets_done']} of {stats['sets_total']} sets, {stats['cards_updated']} cards "
                        f"updated, {stats['unmatched_n']} not matched"
                        + (f", {len(stats['needs_confirm'])} sets need a confirmed page" if stats["needs_confirm"] else ""))
    await jobs.finish(db, job, status, stats, error)
    return stats


async def set_by_external_id(db, set_id: str) -> dict | None:
    """The catalog set doc a grader set page is mapped to (Step 24F: moved out of the router)."""
    return await db.sets.find_one({"external_id": set_id})
