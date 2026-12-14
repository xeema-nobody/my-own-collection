"""Pop reports read in the user's own Chrome through the extension (Step 15E, PSA). The extension is dumb: claim the next
page url, open it, wait for the table, post the rendered HTML, repeat. Everything else happens here, testable on fixtures:

    category (years) -> year (sets, our set mapped by printed code / name) -> set page (rows -> ingest_rows)

One `pop_fetch` job record (same type as the fetcher route: one run at a time) carries the progress; the items live in
`pop_queue`. A login / challenge page ends the run ("log in to PSA in this Chrome"), never retried, never bypassed."""
import logging
import re
from urllib.parse import urlparse

from bson import ObjectId

from app.core.time import utcnow
from app.db.mongo import get_db
from app.providers.pop import psa
from app.providers.price.match import norm
from app.services.pricing.pop_fetch import (
    CAP,
    TYPE,
    get_mapping,
    grader_info,
    ingest_rows,
    save_mapping,
    sets_for,
)
from app.services.system import jobs

log = logging.getLogger(__name__)
HASH = "#moc-pop"
MAX_HTML = 8_000_000
LOGIN_PATH = re.compile(r"/(log-?in|sign-?in|signup)(/|$)|collectors\.com", re.I)


class QueueError(Exception):
    def __init__(self, msg: str, status: int = 409):
        super().__init__(msg)
        self.status = status


def _now():
    return utcnow()


def _out(item: dict) -> dict:
    return {"id": str(item["_id"]), "kind": item["kind"], "grader": item["grader"], "url": item["url"] + HASH,
            "set_id": item.get("set_id")}


async def _counts(db, job) -> dict:
    out = {"waiting": 0, "claimed": 0, "blocked": 0, "done": 0, "failed": 0}
    async for r in db.pop_queue.aggregate([{"$match": {"job": job}}, {"$group": {"_id": "$state", "n": {"$sum": 1}}}]):
        if r["_id"] in out:
            out[r["_id"]] = r["n"]
    return out


async def _stats(db, job) -> dict:
    d = await db.jobs.find_one({"_id": job}, {"stats": 1}) or {}
    return d.get("stats") or {}


async def _save_stats(db, job, stats: dict):
    stats["queue"] = await _counts(db, job)
    await jobs.progress(db, job, stats)


async def _enqueue(db, job, grader: str, kind: str, url: str, state: str = "waiting", **extra):
    await db.pop_queue.insert_one({"job": job, "grader": grader, "kind": kind, "url": url, "state": state,
                                   "created_at": _now(), **extra})


async def year_url(db, grader: str, year: str) -> str | None:
    d = await db.grader_sets.find_one({"_id": f"{grader}|year|{year}"})
    return d["url"] if d else None


async def start_run(grader: str, scope: str = "owned", set_ids: list[str] | None = None, trigger: str = "manual") -> dict:
    """Create the queue for a run. Raises `jobs.JobRunning`. Returns `{open_url, items}`; the UI opens `open_url` in a
    new tab of the user's Chrome (the extension content script takes it from there)."""
    grader = grader.upper()
    info = grader_info(grader)
    if info["via"] != "extension":
        raise ValueError(f"{grader} is read through the host fetcher")
    db = get_db()
    sets = await sets_for(db, scope, set_ids)
    job = await jobs.start(db, TYPE, trigger)
    try:
        stats = {"grader": grader, "scope": scope, "via": "extension", "sets_total": len(sets), "sets_done": 0, "current": None,
                 "cards_updated": 0, "unmatched": [], "unmatched_n": 0, "needs_confirm": [], "errors": [], "summary": None}
        years: dict[str, list[str]] = {}
        for s in sets:
            m = await get_mapping(db, grader, s["external_id"])
            if m:
                await _enqueue(db, job, grader, "set", m["url"], set_id=s["external_id"], name=s["name"])
            else:
                years.setdefault(str(s.get("release_date") or "")[:4], []).append(s["external_id"])
        need_category = False
        for y, ids in years.items():
            u = await year_url(db, grader, y) if y else None
            if u:
                await _enqueue(db, job, grader, "year", u, year=y, set_ids=ids)
            elif y:
                need_category = True
                await _enqueue(db, job, grader, "year", psa.CATEGORY_URL, "blocked", year=y, set_ids=ids)
            else:
                stats["needs_confirm"] += [{"set_id": i, "name": i, "candidates": []} for i in ids]
        if need_category:
            await _enqueue(db, job, grader, "category", psa.CATEGORY_URL)
        n = await db.pop_queue.count_documents({"job": job})
        if not n:
            await _save_stats(db, job, stats)
            await _finish(db, job, stats)
            return {"open_url": None, "items": 0}
        await _save_stats(db, job, stats)
        first = await db.pop_queue.find_one({"job": job, "state": "waiting"}, sort=[("_id", 1)])
        return {"open_url": first["url"] + HASH if first else None, "items": n}
    except Exception as e:  # noqa: BLE001
        await jobs.finish(db, job, "error", {}, str(e))
        raise


async def _running(db):
    j = await db.jobs.find_one({"type": TYPE, "status": "running", "trigger": {"$ne": None}, "stats.via": "extension"})
    return j


async def claim_next(db) -> dict | None:
    """The oldest waiting item of the running extension run, or None (queue empty / no run). Finishes the run when nothing
    is left to do."""
    j = await _running(db)
    if not j:
        return None
    item = await db.pop_queue.find_one_and_update({"job": j["_id"], "state": "waiting"},
                                                  {"$set": {"state": "claimed", "claimed_at": _now()}}, sort=[("_id", 1)])
    if item:
        stats = j["stats"]
        stats["current"] = item.get("name") or item["kind"]
        await _save_stats(db, j["_id"], stats)
        return _out(item)
    await _maybe_finish(db, j["_id"])
    return None


async def _maybe_finish(db, job):
    c = await _counts(db, job)
    if c["waiting"] or c["claimed"]:
        return
    stats = await _stats(db, job)
    if c["blocked"]:   # a year page waits for a category page that never came back
        await db.pop_queue.update_many({"job": job, "state": "blocked"}, {"$set": {"state": "failed"}})
        stats["errors"].append("year pages were never reached")
    await _finish(db, job, stats)


async def _finish(db, job, stats: dict, status: str | None = None, error: str | None = None):
    stats["current"] = None
    stats["queue"] = await _counts(db, job)
    stats["summary"] = (f"{stats['grader']}: {stats['sets_done']} of {stats['sets_total']} sets, {stats['cards_updated']} cards "
                        f"updated, {stats['unmatched_n']} not matched"
                        + (f", {len(stats['needs_confirm'])} sets need a confirmed page" if stats["needs_confirm"] else ""))
    status = status or ("ok" if not (stats["errors"] or stats["needs_confirm"]) else "partial")
    await jobs.finish(db, job, status, stats, error)


async def _item(db, item_id: str) -> dict:
    try:
        item = await db.pop_queue.find_one({"_id": ObjectId(item_id)})
    except Exception:  # noqa: BLE001
        item = None
    if not item or item.get("state") != "claimed":
        raise QueueError("no such claimed item", 404)
    return item


def _blocked(final_url: str | None, title: str | None, blocked_flag: bool = False) -> bool:
    if blocked_flag:
        return True
    p = urlparse(final_url or "")
    return bool(LOGIN_PATH.search((p.hostname or "") + p.path)) or (title or "").strip().lower().startswith(
        ("just a moment", "attention required", "access denied"))


async def _stop_blocked(db, item: dict, why: str):
    job = item["job"]
    await db.pop_queue.update_one({"_id": item["_id"]}, {"$set": {"state": "failed", "error": why}})
    await db.pop_queue.update_many({"job": job, "state": {"$in": ["waiting", "blocked"]}}, {"$set": {"state": "cancelled"}})
    stats = await _stats(db, job)
    stats["errors"].append(why)
    await _finish(db, job, stats, "partial", why)
    return {"ok": False, "stopped": True, "reason": why}


async def submit_page(db, item_id: str, html: str, final_url: str | None = None, title: str | None = None) -> dict:
    """The extension posts the rendered page of a claimed item. Parses by kind, may enqueue follow-up items."""
    item = await _item(db, item_id)
    if len(html or "") > MAX_HTML:
        raise QueueError("page too large", 413)
    if _blocked(final_url, title):
        return await _stop_blocked(db, item, f"{item['grader']} asked for a login or a check: log in to PSA in this Chrome, then run again")
    job, grader = item["job"], item["grader"]
    stats = await _stats(db, job)
    state, err = "done", None
    if item["kind"] == "category":
        years = {y["year"]: y["url"] for y in psa.parse_years(html)}
        for y, u in years.items():
            await db.grader_sets.replace_one({"_id": f"{grader}|year|{y}"}, {"_id": f"{grader}|year|{y}", "grader": grader, "year": y,
                                                                             "url": u, "updated_at": _now()}, upsert=True)
        async for it in db.pop_queue.find({"job": job, "kind": "year", "state": "blocked"}):
            if it["year"] in years:
                await db.pop_queue.update_one({"_id": it["_id"]}, {"$set": {"state": "waiting", "url": years[it["year"]]}})
            else:
                await db.pop_queue.update_one({"_id": it["_id"]}, {"$set": {"state": "failed", "error": "year not listed"}})
                stats["needs_confirm"] += [{"set_id": i, "name": i, "candidates": []} for i in it["set_ids"]]
        if not years:
            state, err = "failed", "no years on the category page"
    elif item["kind"] == "year":
        sets = psa.parse_year_sets(html)
        if not sets:
            state, err = "failed", f"no sets on the {item.get('year')} page"
            stats["needs_confirm"] += [{"set_id": i, "name": i, "candidates": []} for i in item["set_ids"]]
        for sid in item["set_ids"] if sets else []:
            s = await db.sets.find_one({"external_id": sid})
            if not s:
                continue
            hits = psa.find_sets(sets, s["name"], s.get("ptcgo_code"), norm)
            if len(hits) == 1:
                await save_mapping(db, grader, s, hits[0]["url"], False, hits[0]["name"])
                await _enqueue(db, job, grader, "set", hits[0]["url"], set_id=sid, name=s["name"])
            else:
                stats["needs_confirm"].append({"set_id": sid, "name": s["name"],
                                               "candidates": [{"name": h["name"], "url": h["url"]} for h in hits[:6]]})
    elif item["kind"] == "set":
        rows = psa.parse_set_page(html)["rows"]
        if not rows:
            state, err = "failed", f"no table on the set page ({item.get('name')})"
        else:
            out = await ingest_rows(db, grader, item["set_id"], rows, item["url"])
            stats["cards_updated"] += out["updated"]
            stats["unmatched_n"] += len(out["unmatched_cards"])
            room = CAP - len(stats["unmatched"])
            stats["unmatched"] += [{"set": item.get("name"), **u} for u in out["unmatched_cards"][:max(room, 0)]]
        stats["sets_done"] += 1
    if err:
        stats["errors"].append(err)
    await db.pop_queue.update_one({"_id": item["_id"]}, {"$set": {"state": state, "error": err, "done_at": _now()}})
    await _save_stats(db, job, stats)
    await _maybe_finish(db, job)
    return {"ok": state == "done"}


async def fail_item(db, item_id: str, reason: str, blocked: bool = False) -> dict:
    """The extension could not read the page (no table, timeout, challenge). `blocked` ends the whole run."""
    item = await _item(db, item_id)
    if blocked:
        return await _stop_blocked(db, item, reason[:300] or f"{item['grader']} blocked the page: log in to PSA in this Chrome")
    job = item["job"]
    await db.pop_queue.update_one({"_id": item["_id"]}, {"$set": {"state": "failed", "error": reason[:300]}})
    stats = await _stats(db, job)
    stats["errors"].append(f"{item.get('name') or item['kind']}: {reason[:200]}")
    if item["kind"] == "set":
        stats["sets_done"] += 1
    await _save_stats(db, job, stats)
    await _maybe_finish(db, job)
    return {"ok": True}


async def cancel_run(db) -> bool:
    """Stop button: waiting items dropped, the claimed one released, the job ends `cancelled`."""
    j = await _running(db)
    if not j:
        return False
    await db.pop_queue.update_many({"job": j["_id"], "state": {"$in": ["waiting", "claimed", "blocked"]}}, {"$set": {"state": "cancelled"}})
    await _finish(db, j["_id"], await _stats(db, j["_id"]), "cancelled")
    return True
