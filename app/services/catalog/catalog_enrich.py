"""Backfill deck-builder data (evolution link, attacks, abilities, trainer effect text) onto cards we already hold.

Why: the default TCGdex provider stored none of it and never rewrites known cards, so a catalog re-import cannot
fill it (Step 8f finding, 2026-11-14). This job asks the provider for just those fields and `$set`s them, nothing
else (never prices, ids, images, rarity). Idempotent and resumable: a card that has `attacks` is done. Only the
provider talks to the network.
"""
import logging

from app.core.time import utcnow
from app.db.mongo import get_db
from app.providers.catalog.pokemontcg import IncompletePage
from app.services.pricing import valuation_cache
from app.services.system import jobs

log = logging.getLogger(__name__)
SCOPES = ("deck", "collection", "all")
_MISSING = {"tcg": "pokemon", "language": {"$ne": "ja"}, "kind": {"$nin": ["sealed", "other"]}, "attacks": {"$exists": False}}


async def _scope_filter(db, scope: str) -> dict:
    if scope not in SCOPES:
        raise ValueError(f"unknown scope {scope!r} ({' | '.join(SCOPES)})")
    if scope == "all":
        return dict(_MISSING)
    coll = db.deck_cards if scope == "deck" else db.collection_items
    return {**_MISSING, "_id": {"$in": await coll.distinct("card_id")}}


async def status(db=None) -> dict:
    """Cards still missing the data, per scope, and the latest run."""
    db = get_db() if db is None else db
    out = {s: await db.cards.count_documents(await _scope_filter(db, s)) for s in SCOPES}
    last = await db.jobs.find_one({"type": "catalog_enrich"}, sort=[("started_at", -1)])
    return {"missing": out, "last": {"status": last["status"], "stats": last.get("stats")} if last else None}


async def enrich(scope: str = "deck", provider=None, sets: list[str] | None = None, trigger: str = "manual") -> dict:
    db = get_db()
    if provider is None:
        from app.services.catalog.catalog_provider import get_catalog
        provider = await get_catalog()
    if not hasattr(provider, "deck_fields_for"):
        raise ValueError("the configured catalog provider cannot backfill deck data (use CATALOG_PROVIDER=tcgdex)")
    flt = await _scope_filter(db, scope)
    job = await jobs.start(db, "catalog_enrich", trigger)
    stats = {"scope": scope, "sets": 0, "wanted": 0, "updated": 0, "not_upstream": 0, "failed_sets": []}
    try:
        by_set: dict[str, set[str]] = {}
        async for c in db.cards.find(flt, {"number": 1, "set.id": 1}):
            by_set.setdefault(c["set"]["id"], set()).add(c["number"])
        stats["wanted"] = sum(len(v) for v in by_set.values())
        for sid in sorted(sets or by_set):
            numbers = by_set.get(sid)
            if not numbers:
                continue
            seen = 0
            try:
                try:
                    async for number, fields in provider.deck_fields_for(sid, numbers):
                        r = await db.cards.update_many({"tcg": "pokemon", "language": {"$ne": "ja"}, "set.id": sid, "number": number,
                                                        "attacks": {"$exists": False}},
                                                       {"$set": {**fields, "deck_data_at": utcnow()}})
                        stats["updated"] += r.modified_count
                        seen += 1
                except IncompletePage:
                    stats["failed_sets"].append(sid)   # the rest of the set was stored; a re-run takes the missing ones
            except Exception as e:  # noqa: BLE001 - one set failing must not abort the rest
                log.warning("deck data of set %s failed: %s", sid, e)
                stats["failed_sets"].append(sid)
            stats["not_upstream"] += max(len(numbers) - seen, 0) if sid not in stats["failed_sets"] else 0
            stats["sets"] += 1
            await jobs.progress(db, job, stats)
        valuation_cache.bump(soft=True)
        await jobs.finish(db, job, "partial" if stats["failed_sets"] else "ok", stats)
    except Exception as e:  # noqa: BLE001
        await jobs.finish(db, job, "error", stats, str(e))
        raise
    return stats
