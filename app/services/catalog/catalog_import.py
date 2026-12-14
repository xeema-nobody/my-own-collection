import logging

from pymongo import UpdateOne

from app.db.mongo import get_db
from app.services.catalog.catalog_provider import get_catalog
from app.services.catalog.sets import sets_with_stats
from app.services.pricing import valuation_cache
from app.services.system import jobs

log = logging.getLogger(__name__)


async def import_catalog(set_ids: list[str] | None = None, provider=None, retry: bool = False,
                         trigger: str = "manual", tcg: str = "pokemon") -> dict:
    """Idempotent: upserts sets/cards by _id. Stores NO prices (price scope: only tracked cards, see services/pricing).

    `set_ids=None` imports the full catalog. `stats.origin` (full | selected | retry) lets
    `last_failed_sets` find the run whose failures still need retrying.
    """
    db = get_db()
    provider = provider or await get_catalog(tcg)
    job = await jobs.start(db, "catalog_import", trigger)
    stats = {"tcg": tcg, "sets": 0, "cards": 0, "set": set_ids[0] if set_ids and len(set_ids) == 1 else None,
             "set_ids": set_ids, "origin": "retry" if retry else "selected" if set_ids else "full"}
    try:
        sets = await provider.list_sets()
        ops = [UpdateOne({"_id": s["_id"]}, {"$set": s}, upsert=True)
               for s in sets]  # always keep the full set list for the filter UI
        if ops:
            await db.sets.bulk_write(ops, ordered=False)
        stats["sets"] = len(ops)
        await sync_set_fields(db, sets, set_ids)
        # Per-set batches: deep pagination on the upstream API is flaky, and one bad set
        # must not abort the rest.
        targets = set_ids or [s["external_id"] for s in sets]
        stats["failed_sets"] = []
        for sid in targets:
            try:
                async for card in provider.iter_cards(sid):
                    if card.get("_prices_only"):  # price-only stubs (TCGdex, known cards): nothing to store here
                        continue
                    await db.cards.update_one({"_id": card["_id"]}, {"$set": _without_raw(card)}, upsert=True)
                    valuation_cache.bump(soft=True)
                    stats["cards"] += 1
            except Exception as e:  # noqa: BLE001
                log.warning("set %s failed: %s", sid, e)
                stats["failed_sets"].append(sid)
            if not await _record_completeness(db, sid, tcg) and sid not in stats["failed_sets"]:
                stats["failed_sets"].append(sid)  # upstream returned fewer cards than the set total, silently
            await jobs.progress(db, job, stats)
        stats["incomplete_sets"] = await _incomplete_ids(db, targets, tcg)
        if stats["incomplete_sets"]:
            log.warning("catalog health: %d incomplete set(s): %s", len(stats["incomplete_sets"]),
                        ", ".join(stats["incomplete_sets"]))
        await jobs.finish(db, job, "partial" if stats["failed_sets"] else "ok", stats)
    except Exception as e:  # noqa: BLE001
        log.exception("catalog import failed")
        await jobs.finish(db, job, "error", stats, str(e))
        raise
    return stats


async def sync_set_fields(db, sets: list[dict], only: list[str] | None = None) -> int:
    """Copy set-level fields onto the cards' embedded `set`, so typed number + set-code lookups work for cards
    imported before the provider sent the printed code. Every set gets its code; the other fields (name, totals)
    only for the sets being imported (`only`; all when None). Idempotent; returns cards touched."""
    n = 0
    for s in sets:
        keys = ("ptcgo_code", "name", "printed_total", "total") if not only or s["external_id"] in only else ("ptcgo_code",)
        fields = {f"set.{k}": s.get(k) for k in keys if s.get(k) is not None}
        if fields:
            n += (await db.cards.update_many({"tcg": s.get("tcg", "pokemon"), "language": {"$ne": "ja"}, "set.id": s["external_id"]}, {"$set": fields})).modified_count
    return n


def _game_jobs(tcg: str) -> dict:
    """Import jobs of one game (jobs from before `stats.tcg` existed are Pokémon)."""
    return {"stats.tcg": {"$in": ["pokemon", None]}} if tcg == "pokemon" else {"stats.tcg": tcg}


async def last_failed_sets(db, tcg: str = "pokemon") -> list[str]:
    """Failed set ids of the latest full-catalog import or retry (jobs before `origin` existed: set=None)."""
    job = await db.jobs.find_one({"type": "catalog_import", "status": {"$ne": "running"}, **_game_jobs(tcg), "$or": [
        {"stats.origin": {"$in": ["full", "retry"]}},
        {"stats.origin": {"$exists": False}, "stats.set": None}]}, sort=[("started_at", -1)])
    return list(((job or {}).get("stats") or {}).get("failed_sets") or [])


async def _record_completeness(db, sid: str, tcg: str = "pokemon") -> bool:
    """Store `imported_count` / `complete` on the set doc (imported vs upstream `total`); True when complete."""
    doc = await db.sets.find_one({"_id": f"{tcg}:{sid}"}) or {}
    expected = doc.get("total") or doc.get("printed_total")
    count = await db.cards.count_documents({"tcg": tcg, "language": {"$ne": "ja"}, "set.id": sid})
    complete = expected is None or count >= expected
    await db.sets.update_one({"_id": f"{tcg}:{sid}"}, {"$set": {"imported_count": count, "complete": complete}})
    return complete


async def _incomplete_ids(db, only: list[str] | None = None, tcg: str = "pokemon") -> list[str]:
    """Sets with some cards imported but fewer than the upstream total (live counts, so old imports count too)."""
    return [s["external_id"] for s in await sets_with_stats(db, tcg)
            if s["cards_missing"] and (not only or s["external_id"] in only)]


async def incomplete_sets(db, tcg: str = "pokemon") -> list[str]:
    """What "Retry incomplete" re-imports: short sets plus sets that failed in the latest full import/retry."""
    ids = await _incomplete_ids(db, None, tcg)
    return ids + [s for s in await last_failed_sets(db, tcg) if s not in ids]


def _without_raw(card: dict) -> dict:
    return {k: v for k, v in card.items() if k not in ("_prices_raw", "_prices_only", "_sources")}
