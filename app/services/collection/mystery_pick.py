"""Mystery products (Step 10E), pure part: which stacks may fill a product and the seeded proposal. No database.

Eligible = Selling, priced (missing price = None, never 0), not on a sale list, not in the publish queue, not
reserved by a deck. A booster takes singles and deck cards; a box adds sealed products; slabs only when ticked.
`extra=True` (editing an accepted product) also allows manual Others items, never another mystery product."""
import random

from app.services.collection import collection as coll
from app.services.collection import ownership as own


def _stack(source: str, item: dict, card: dict | None, value: int, free: int) -> dict:
    qty = item["quantity"]
    return {"source": source, "stack_id": str(item["_id"]), "card_id": item["card_id"], "name": (card or {}).get("name") or item["card_id"],
            "free": free, "unit_value": round(value / qty) if qty else 0}


def eligible(coll_rows: list[dict], deck_rows: list[dict], *, kind: str, include_slabs: bool, blocked: set[str],
             reserved: dict[str, int], extra: bool = False) -> list[dict]:
    """Stacks that may be picked, each with its `free` copies and `unit_value` (cents per copy)."""
    out = []
    for r in coll_rows:
        it, k = r["item"], coll.row_kind(r)
        sid = str(it["_id"])
        if own.is_own(it) or r["value"] is None or sid in blocked or ((it.get("sale") or {}).get("status") or "none") != "none":
            continue
        if k == "slab" and not include_slabs:
            continue
        if k == "sealed" and kind != "box":
            continue
        if k == "other" and (not extra or (r.get("card") or {}).get("mystery_id")):
            continue
        out.append(_stack("collection", it, r.get("card"), r["value"], it["quantity"] - reserved.get(sid, 0)))
    for r in deck_rows:
        it = r["item"]
        free = it["quantity"] - reserved.get(str(it["_id"]), 0)
        if own.is_own(it) or r["value"] is None or free <= 0 or str(it["_id"]) in blocked:
            continue
        out.append(_stack("deck", it, r.get("card"), r["value"], free))
    return [s for s in out if s["free"] > 0]


def propose(stacks: list[dict], price: int, lo: int, hi: int, seed: int) -> dict:
    """Seeded shuffle of single copies, added while the total stays at or under `hi` % of the price, stopping at a
    seeded point between `lo` and `hi` % (so rerolls spread over the range, not all at `lo`). `reached` False = the
    pool could not get to `lo` % (the best effort is still returned)."""
    rng = random.Random(seed)
    units = [i for i, s in enumerate(stacks) if s["unit_value"] > 0 for _ in range(s["free"])]
    rng.shuffle(units)
    stop = lo + (hi - lo) * rng.random()
    take: dict[int, int] = {}
    total = 0
    for i in units:
        if total * 100 >= price * stop:
            break
        v = stacks[i]["unit_value"]
        if (total + v) * 100 <= price * hi:
            take[i] = take.get(i, 0) + 1
            total += v
    picks = [{**{k: stacks[i][k] for k in ("source", "stack_id", "card_id", "name", "unit_value")}, "quantity": q}
             for i, q in sorted(take.items())]
    return {"picks": picks, "total": total, "ratio": round(total / price, 4) if picks else 0.0,
            "reached": bool(picks) and total * 100 >= price * lo, "seed": seed}
