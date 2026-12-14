import logging
from collections import defaultdict
from datetime import timedelta

from app.config import DEFAULT_GAME, enabled_games, settings
from app.core.time import utcnow
from app.game import current, gf, use_game
from app.services.collection import acquisition, sealed
from app.services.collection import ownership as own
from app.services.collection.collection import source_ids, valuate
from app.services.system import alerts

log = logging.getLogger(__name__)
# 2 = graded stacks without a graded price are not valued. Snapshots without it used the raw fallback.
VALUATION_VERSION = 2


async def take_snapshot(db) -> dict:
    """Idempotent per UTC date. Same valuation as the collection screens (graded-aware)."""
    every = await valuate(db)                       # alerts judge stack / card rules on both sides
    vals = own.by_scope(every, own.SELLING)         # headline, cost and P/L stay on the selling stock
    mine = own.by_scope(every, own.OWN)
    srcs = [s for s in source_ids() if any(v["values"][s] is not None for v in vals)]
    totals = {s: 0 for s in srcs}
    unpriced = {s: 0 for s in srcs}
    by_kind: dict[str, int] = defaultdict(int)
    weak = {s: False for s in srcs}  # any item valued thin / not exact via that source
    by_set, by_rarity, by_tcg = defaultdict(int), defaultdict(int), defaultdict(int)
    for v in vals:
        for s in srcs:
            if v["values"][s] is None:
                unpriced[s] += 1
            else:
                totals[s] += v["values"][s]
                src = v["sources"][s]
                weak[s] = weak[s] or src["thin"] or src["match"] != "exact"
        if v["value"] is not None:
            by_kind[v["price_kind"]] += v["value"]
        if v["value"] is not None and v["card"]:
            by_set[v["card"]["set"]["name"]] += v["value"]
            by_rarity[v["card"].get("rarity") or "Unknown"] += v["value"]
            by_tcg[v["card"]["tcg"]] += v["value"]
    cs = acquisition.cost_stats(vals)
    date = utcnow().strftime("%Y-%m-%d")
    doc = {"game": current(), "date": date, "base_currency": settings.base_currency, "totals_by_source": totals, "weak_by_source": weak,
           "total_value": sum(v["value"] or 0 for v in vals), "value_kind_breakdown": dict(by_kind),
           "estimated_count": sum(1 for v in vals if v["estimated"]),
           "total_cost": cs["cost"], "total_cost_ex_pulled": cs["cost_ex_pulled"],
           "cost_basis_value": cs["cost_basis_value"], "pulled_value": cs["pulled_value"],
           "cost_missing_count": cs["cost_missing"], "item_count": len(vals),
           "card_count": sum(v["item"]["quantity"] for v in vals), "unpriced_count": unpriced,
           "needs_price_count": sum(1 for v in vals if v["needs_price"]),
           "ref_raw_value": sum(v["ref_raw_value"] or 0 for v in vals), "valuation_version": VALUATION_VERSION,
           "sealed_value": (await sealed.summary(db, own.SELLING))["value"],
           # Step 10A: the own collection beside the selling stock (older docs lack these)
           "own_value": sum(v["value"] or 0 for v in mine), "own_cards": sum(v["item"]["quantity"] for v in mine),
           "own_stacks": len(mine), "own_unpriced": sum(1 for v in mine if v["value"] is None),
           "own_sealed_value": (await sealed.summary(db, own.OWN))["value"],
           "breakdowns": {"by_set": dict(by_set), "by_rarity": dict(by_rarity), "by_tcg": dict(by_tcg)},
           "taken_at": utcnow()}
    await db.collection_snapshots.update_one(gf(date=date), {"$set": doc}, upsert=True)
    try:
        await alerts.evaluate(db, every)
    except Exception:  # noqa: BLE001 - alerts must never break a snapshot
        log.exception("alert evaluation failed")
    return doc


async def take_all(db) -> dict:
    """Background callers have no request: one snapshot per enabled game. Returns the default game's document."""
    docs = {}
    for g in enabled_games():
        with use_game(g):
            docs[g] = await take_snapshot(db)
    return docs[DEFAULT_GAME]


async def evaluate_alerts_all(db) -> None:
    for g in enabled_games():
        with use_game(g):
            await alerts.evaluate(db)


async def history(db, days: int, include_legacy: bool = False) -> list[dict]:
    """Snapshots of the last `days` days, oldest first. Snapshots from before `VALUATION_VERSION` 2 priced graded stacks at
    their raw price: hidden unless asked (Step 24F: moved out of the router)."""
    since = (utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
    flt: dict = gf(date={"$gte": since})
    if not include_legacy:
        flt["valuation_version"] = {"$gte": VALUATION_VERSION}
    return [{**{k: v for k, v in s.items() if k != "_id"}, "legacy_valuation": s.get("valuation_version", 1) < VALUATION_VERSION}
            async for s in db.collection_snapshots.find(flt).sort("date", 1)]
