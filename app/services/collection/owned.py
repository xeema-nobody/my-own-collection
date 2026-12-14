"""Owned check (Step 10C): is a card in the OWN collection? Same `card_id`, any variant, language, condition, grader
and grade; own collection stacks (slab or raw) and own deck cards both count, sealed products never. Read-only:
raw finds of the own rows, no valuation, so it is cheap enough to build per request."""
from app.services.collection import ownership as own
from app.services.collection import placement as pl
from app.services.collection.collection_query import grade_str


async def own_index(db) -> dict[str, dict]:
    """`{card_id: {copies, rows[{source collection|deck, id, quantity, grader, grade, placements}]}}`."""
    idx: dict[str, dict] = {}

    def put(source: str, it: dict) -> None:
        g = it.get("grading") or {}
        e = idx.setdefault(it["card_id"], {"copies": 0, "rows": []})
        e["copies"] += it["quantity"]
        e["rows"].append({"source": source, "id": str(it["_id"]), "quantity": it["quantity"],
                          "grader": g.get("company"), "grade": None if g.get("grade") is None else grade_str(g["grade"]),
                          "placements": it.get("placements") or []})

    flt = {**own.flt(own.OWN), "quantity": {"$gt": 0}}
    async for it in db.collection_items.find({**flt, "card_id": {"$not": {"$regex": "^sealed:"}}}):
        put("collection", it)
    async for it in db.deck_cards.find(flt):
        put("deck", it)
    return idx


def where(entry: dict | None, paths: dict[str, str]) -> list[dict]:
    """Where the own copies of one card sit: one entry per own row, places by path, plus the loose copies."""
    out = []
    for r in (entry or {}).get("rows", []):
        cur = [x for x in pl.norm(r["placements"], r["quantity"]) if x["place_id"] in paths]
        out.append({"source": r["source"], "id": r["id"], "quantity": r["quantity"], "grader": r["grader"], "grade": r["grade"],
                    "places": [{"place_id": x["place_id"], "path": paths[x["place_id"]], "quantity": x["quantity"]} for x in cur],
                    "unplaced": pl.unplaced(r["quantity"], cur)})
    return out


def summary(entry: dict | None, paths: dict[str, str]) -> dict | None:
    return {"copies": entry["copies"], "where": where(entry, paths)} if entry else None


def annotate(items: list[dict], idx: dict[str, dict], paths: dict[str, str]) -> None:
    """Add `own` (None = not in the own collection) to presented rows; an own row is its own check, so it gets None."""
    for i in items:
        i["own"] = None if own.is_own(i) else summary(idx.get(i["card_id"]), paths)
