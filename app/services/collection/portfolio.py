"""Portfolio now (Step 23F, docs/investment-ledger.md): the value of everything held today, each copy counted once.

Every stack / deck-card row lands in exactly one group, in this order: deck cards (the separate `deck_cards`
inventory, whether or not a deck reserves them) -> sealed products -> graded slabs -> Others (mystery products are an
Others entry valued at their asking price, the cards inside left their stacks) -> raw singles by side (own / selling).
A stack reserved by an MTG deck stays in its own group (the reservation is a lock, not a second copy).
Unpriced copies are counted, never valued 0; a missing cost is counted apart, never 0."""
from app.services.collection import collection as coll
from app.services.collection import origins as og
from app.services.decks import deck_cards

GROUPS = ("own", "selling", "decks", "sealed", "slabs", "others")
TRACKED_COST_TYPES = ("purchased", "traded")


def _blank() -> dict:
    return {"copies": 0, "value": 0, "cost": 0, "cost_missing": 0, "unpriced": 0}


def group_of(row: dict, deck: bool) -> str:
    if deck:
        return "decks"
    kind = coll.row_kind(row)
    if kind == "sealed":
        return "sealed"
    if kind == "slab":
        return "slabs"
    if kind == "other":
        return "others"
    return "own" if row["item"].get("ownership") == "own" else "selling"


async def portfolio(db) -> dict:
    groups = {k: _blank() for k in GROUPS}
    by_origin = {"opening": 0, "bundle": 0, "item": 0, "unlinked": 0}
    unpriced_by_origin = {k: 0 for k in by_origin}
    rows = [(r, False) for r in await coll.valuate(db, kind="all")] + [(r, True) for r in await deck_cards.valuate(db)]
    for r, deck in rows:
        it, q = r["item"], r["item"]["quantity"]
        g = groups[group_of(r, deck)]
        g["copies"] += q
        if r["value"] is None:
            g["unpriced"] += q
        else:
            g["value"] += r["value"]
        if r["cost"] is None:
            g["cost_missing"] += q
        else:
            g["cost"] += r["cost"]
        # value by where the copies came from: openings / bundles by origin, the rest by whether a purchase price is recorded
        per = None if r["value"] is None else r["value"] / q
        tracked = og.norm(it.get("origins"), q)
        for x in tracked:
            by_origin[x["kind"]] += round(per * x["quantity"]) if per is not None else 0
            unpriced_by_origin[x["kind"]] += x["quantity"] if per is None else 0
        rest = q - og.total(tracked)
        bucket = "item" if (it.get("acquired") or {}).get("type") in TRACKED_COST_TYPES and (it.get("acquired") or {}).get("price") else "unlinked"
        by_origin[bucket] += round(per * rest) if per is not None else 0
        unpriced_by_origin[bucket] += rest if per is None else 0
    total = {k: sum(g[k] for g in groups.values()) for k in ("copies", "value", "cost", "cost_missing", "unpriced")}
    return {"groups": [{"key": k, **groups[k]} for k in GROUPS], "total": total,
            "by_origin": {**by_origin, "unpriced": unpriced_by_origin}}
