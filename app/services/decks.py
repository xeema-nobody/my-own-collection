"""Decks (roadmap Step 8b): named decks built from the Deck cards inventory.

A deck lists `{stack_id, quantity}` entries (cards are RESERVED, never moved) plus virtual basic energy counts.
Reservation is computed from `decks.cards` (`deck_cards.reserved_map`): one source of truth, a stack's copies can
split across decks. Rules and the cohesion report live in `deck_rules` (pure)."""
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.db.models import ENERGY_TYPES, DeckIn, DeckPatch, DeckEntry
from app.services import deck_cards as inv
from app.services import deck_rules
from app.services.refresh import refresh_prices


def oid(id_: str) -> ObjectId:
    try:
        return ObjectId(id_)
    except Exception:
        raise HTTPException(404, "deck not found")


async def _get(db, id_: str) -> dict:
    d = await db.decks.find_one({"_id": oid(id_)})
    if not d:
        raise HTTPException(404, "deck not found")
    return d


def _entry(row: dict, qty: int) -> dict:
    c, it = row["card"] or {}, row["item"]
    unit = None if row["value"] is None else row["value"] / it["quantity"]
    return {"stack_id": str(it["_id"]), "card_id": it["card_id"], "variant": it.get("variant"), "quantity": qty,
            "name": c.get("name") or it["card_id"], "supertype": c.get("supertype"), "subtypes": c.get("subtypes") or [],
            "types": c.get("types") or [], "evolves_from": c.get("evolves_from"), "attacks": c.get("attacks") or [],
            "abilities": c.get("abilities") or [], "has_data": "attacks" in c,
            "value": None if unit is None else round(unit * qty), "unit": None if unit is None else round(unit),
            "image": (c.get("images") or {}).get("small"), "set": (c.get("set") or {}).get("name"), "number": c.get("number")}


def _deck_entries(deck: dict, by_stack: dict[str, dict]) -> list[dict]:
    return [_entry(by_stack[c["stack_id"]], c["quantity"]) for c in deck.get("cards") or [] if c["stack_id"] in by_stack]


def estimate(entries: list[dict]) -> dict:
    """Sum of the deck's card values (cents). Missing price stays None, never 0; `value` None only if nothing is priced."""
    priced = [e["value"] for e in entries if e["value"] is not None]
    return {"value": sum(priced) if priced else None, "unpriced": sum(1 for e in entries if e["value"] is None)}


async def _rows_by_stack(db) -> dict[str, dict]:
    return {str(r["item"]["_id"]): r for r in await inv.valuate(db)}


def _head(d: dict, entries: list[dict], rep: dict) -> dict:
    return {"id": str(d["_id"]), "name": d["name"], "level": d["level"], "power": d["power"], "theme": d.get("theme"),
            "notes": d.get("notes"), "energy": d.get("energy") or {}, "allow_missing": bool(d.get("allow_missing")),
            "total": rep["counts"]["total"], "ready": rep["ready"], "verdict": rep["verdict"],
            "estimate": estimate(entries), "updated_at": d["updated_at"].isoformat()}


async def list_decks(db) -> list[dict]:
    rows = await _rows_by_stack(db)
    out = []
    async for d in db.decks.find().sort("updated_at", -1):
        ents = _deck_entries(d, rows)
        out.append(_head(d, ents, deck_rules.analyse(d, ents)))
    return out


async def create(db, i: DeckIn) -> dict:
    now = datetime.now(timezone.utc)
    doc = {**i.model_dump(), "cards": [], "energy": {}, "allow_missing": False, "created_at": now, "updated_at": now}
    doc["_id"] = (await db.decks.insert_one(doc)).inserted_id
    return await get(db, str(doc["_id"]))


async def get(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ents = _deck_entries(d, rows)
    held = await inv.reserved_map(db)
    for e in ents:   # copies of this stack still free for this deck (own reservation excluded)
        stack = rows[e["stack_id"]]["item"]
        e["stack_quantity"] = stack["quantity"]
        e["max"] = stack["quantity"] - held.get(e["stack_id"], 0) + e["quantity"]
    return {**_head(d, ents, deck_rules.analyse(d, ents)), "cards": ents}


async def patch(db, id_: str, p: DeckPatch) -> dict:
    await _get(db, id_)
    upd = p.model_dump(exclude_unset=True)
    if "energy" in upd:
        e = upd["energy"] or {}
        bad = [k for k in e if k not in ENERGY_TYPES]
        if bad or any(v < 0 or v > 60 for v in e.values()):
            raise HTTPException(422, f"energy: types {', '.join(ENERGY_TYPES)}, counts 0-60")
        upd["energy"] = {k: v for k, v in e.items() if v > 0}
    if not upd:
        raise HTTPException(422, "nothing to change")
    upd["updated_at"] = datetime.now(timezone.utc)
    await db.decks.update_one({"_id": oid(id_)}, {"$set": upd})
    return await get(db, id_)


async def delete(db, id_: str) -> dict:
    """Dissolve: the deck goes, its reserved cards become free again (nothing else to undo)."""
    r = await db.decks.delete_one({"_id": oid(id_)})
    if not r.deleted_count:
        raise HTTPException(404, "deck not found")
    return {"deleted": True}


async def set_cards(db, id_: str, entries: list[DeckEntry]) -> dict:
    """Replace the card list. Each quantity must fit the stack's free copies (other decks' reservations excluded)."""
    await _get(db, id_)
    merged: dict[str, int] = {}
    for e in entries:
        merged[e.stack_id] = merged.get(e.stack_id, 0) + e.quantity
    held = await inv.reserved_map(db, exclude_deck=id_)
    rows = await _rows_by_stack(db)
    for sid, n in merged.items():
        if sid not in rows:
            raise HTTPException(404, f"deck card not found: {sid}")
        free = rows[sid]["item"]["quantity"] - held.get(sid, 0)
        if n > free:
            raise HTTPException(409, f"{rows[sid]['card']['name'] if rows[sid]['card'] else sid}: {n} wanted, {max(free, 0)} free")
    await db.decks.update_one({"_id": oid(id_)}, {"$set": {
        "cards": [{"stack_id": k, "quantity": v} for k, v in merged.items()], "updated_at": datetime.now(timezone.utc)}})
    return await get(db, id_)


async def report(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ents = _deck_entries(d, rows)
    held = await inv.reserved_map(db)
    mine = {c["stack_id"] for c in d.get("cards") or []}
    pool = [{**_entry(r, 0), "quantity": r["item"]["quantity"] - held.get(sid, 0)} for sid, r in rows.items() if sid not in mine]
    pool = [p for p in pool if p["quantity"] > 0]
    rep = deck_rules.analyse(d, ents, pool)
    rep["estimate"] = estimate(ents)
    return rep


async def price(db, id_: str) -> dict:
    """Fetch catalog prices for this deck's own cards that have none (not tracked, on demand)."""
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ids = sorted({rows[c["stack_id"]]["item"]["card_id"] for c in d.get("cards") or [] if c["stack_id"] in rows})
    if not ids:
        return {"started": False, "cards": 0}
    return {"started": True, "cards": len(ids), "run": refresh_prices("deck", only_missing=True, card_ids=ids)}
