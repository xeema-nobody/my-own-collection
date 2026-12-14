"""Deck cards inventory (roadmap Step 8a): bulk / promo cards kept for decks, apart from the collection.

Own `deck_cards` collection, one stack per card/variant/language (no condition, grading or cost). It is never read
by the collection valuation, snapshots, alerts, exports or the sell flows, so it cannot leak into collection value.
Money = integer cents; no price = None, never 0."""

from bson import ObjectId
from fastapi import HTTPException

from app.config import enabled_games
from app.core.ids import to_oid
from app.core.time import utcnow
from app.db.models import CollectionIn, DeckCardIn
from app.game import current, gf
from app.services.collection import collection as collection_svc
from app.services.collection import collection_query as cq
from app.services.collection import copies as copies_svc
from app.services.collection import origins as og
from app.services.collection import ownership as own
from app.services.collection import placement, reservation
from app.services.pricing import valuation_cache
from app.services.trade import sale


def make_key(card_id: str, variant: str | None, language: str, ownership: str | None = None) -> str:
    return own.key(f"{card_id}|{variant or ''}|{language}", ownership)


def oid(id_: str) -> ObjectId:
    return to_oid(id_, lambda: HTTPException(404, "deck card not found"))


async def add(db, i: DeckCardIn, origins: list[dict] | None = None) -> dict:
    """Upsert on the natural key and add the copies (re-running with the same input only adds again by design:
    quantity is the user's confirmed count, same as the collection)."""
    if not await db.cards.find_one({"_id": i.card_id}, {"_id": 1}):
        raise HTTPException(404, "card not found")
    from app.services.collection import places
    await places.check_place(db, i.place_id)
    now = utcnow()
    key = make_key(i.card_id, i.variant, i.language, i.ownership)
    await db.deck_cards.update_one(
        gf(stack_key=key),
        {"$inc": {"quantity": i.quantity}, "$set": {"updated_at": now},
         "$setOnInsert": {"game": current(), "stack_key": key, "card_id": i.card_id, "variant": i.variant, "language": i.language,
                          "ownership": i.ownership, "condition": None, "grading": None, "notes": i.notes, "created_at": now}},
        upsert=True)
    stack = await db.deck_cards.find_one(gf(stack_key=key))
    if origins and og.norm(origins, i.quantity):     # Step 23: copies that came from an opening / bundle keep the link
        merged = og.norm(og.merge(stack.get("origins"), og.norm(origins, i.quantity)), stack["quantity"])
        await db.deck_cards.update_one({"_id": stack["_id"]}, {"$set": {"origins": merged}})
        stack = await db.deck_cards.find_one({"_id": stack["_id"]})
    if i.place_id:
        await places.place_copies(db, "deck_cards", stack["_id"], i.place_id, i.quantity)
        stack = await db.deck_cards.find_one({"_id": stack["_id"]})
    return out(stack)


async def bulk_add(db, items: list[DeckCardIn]) -> dict:
    """Add many prints at once ('Add from set'). Same merge as `add` (upsert on card + variant + language, copies
    added). All items are validated first; on any bad item nothing is written. Duplicate items are merged."""
    merged: dict[str, DeckCardIn] = {}
    for i in items:
        k = make_key(i.card_id, i.variant, i.language, i.ownership)
        merged[k] = i.model_copy(update={"quantity": min(merged[k].quantity + i.quantity, 999)}) if k in merged else i
    ids = list({i.card_id for i in merged.values()})
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": ids}}, {"variants": 1})}
    for i in merged.values():
        if i.card_id not in cards:
            raise HTTPException(404, f"card not found: {i.card_id}")
        if i.variant is not None and i.variant not in (cards[i.card_id].get("variants") or []):
            raise HTTPException(422, f"unknown variant '{i.variant}' for {i.card_id}")
    for i in merged.values():
        await add(db, i)
    return {"added_cards": len(merged), "added_copies": sum(i.quantity for i in merged.values()), "stacks": len(merged)}


reserved_map = reservation.reserved_map
_guard_reserved = reservation.guard_reserved


async def counts_for_set(db, set_id: str) -> dict[str, int]:
    """Copies already in Deck cards per card of one set ({card_id: copies})."""
    ids = await db.cards.distinct("_id", {"set.id": set_id})
    return {r["_id"]: r["n"] async for r in db.deck_cards.aggregate([
        {"$match": gf(card_id={"$in": ids})}, {"$group": {"_id": "$card_id", "n": {"$sum": "$quantity"}}}])}


def out(d: dict) -> dict:
    d = dict(d)
    d["id"] = str(d.pop("_id"))
    d.pop("stack_key", None)
    return d


async def valuate(db, ownership: str = "all") -> list[dict]:
    """Deck stacks valued like raw copies (same resolver as the collection, own rows, never cached with it)."""
    return await collection_svc.valuate_items(db, await db.deck_cards.find({**gf(), **own.flt(ownership)}).to_list(None))


def pool_value(rows: list[dict]) -> dict:
    return {"stacks": len(rows), "cards": sum(r["item"]["quantity"] for r in rows),
            "value": sum(r["value"] or 0 for r in rows),
            "unpriced": sum(1 for r in rows if r["value"] is None)}


async def list_items(db, q: cq.Query, supertype: str | None = None, copies_min: int | None = None,
                     reservation: str | None = None, ownership: str = "all") -> dict:
    rows = await valuate(db, ownership)
    held = await reserved_map(db)
    decks = {}
    if held:
        async for d in db.decks.find(gf(), {"name": 1, "cards": 1}):
            for c in d.get("cards") or []:
                decks.setdefault(c["stack_id"], []).append({"id": str(d["_id"]), "name": d["name"], "quantity": c["quantity"]})
    if reservation == "free":
        rows = [r for r in rows if r["item"]["quantity"] - held.get(str(r["item"]["_id"]), 0) > 0]
    elif reservation == "reserved":
        rows = [r for r in rows if held.get(str(r["item"]["_id"]), 0) > 0]
    if supertype:
        rows = [r for r in rows if (r["card"] or {}).get("supertype") == supertype]
    if copies_min:
        rows = [r for r in rows if r["item"]["quantity"] >= copies_min]
    from app.services.collection import places
    await places.prepare(db, q)
    await places.prepare_owned(db, q)
    page = cq.query(rows, q)
    for i in page["items"]:
        n = held.get(i["id"], 0)
        i["reserved"], i["free"], i["decks"] = n, max(i["quantity"] - n, 0), decks.get(i["id"], [])
    return {**page, "pool": pool_value(rows)}


async def facets(db, ownership: str = "all") -> dict:
    rows = await valuate(db, ownership)
    f = cq.facets(rows)
    f["supertypes"] = sorted({(r["card"] or {}).get("supertype") for r in rows if (r["card"] or {}).get("supertype")})
    return f


async def summary(db, ownership: str = "all") -> dict:
    return pool_value(await valuate(db, ownership))


async def patch(db, id_: str, quantity: int | None, notes: str | None) -> dict:
    upd = {k: v for k, v in (("quantity", quantity), ("notes", notes)) if v is not None}
    o_unset: dict = {}
    if not upd:
        raise HTTPException(422, "nothing to change")
    if quantity is not None:
        await _guard_reserved(db, id_, quantity)
        cur = await db.deck_cards.find_one({"_id": oid(id_)}, {"quantity": 1, "placements": 1, "origins": 1})
        if cur and quantity < cur["quantity"]:
            upd["placements"] = placement.trim(cur["quantity"], cur.get("placements"), quantity)
            _, o_set, o_unset = og.after_take(cur, cur["quantity"] - quantity)
            upd.update(o_set)
    upd["updated_at"] = utcnow()
    r = await db.deck_cards.find_one_and_update({"_id": oid(id_)}, {"$set": upd, **({"$unset": o_unset} if o_unset else {})}, return_document=True)
    if not r:
        raise HTTPException(404, "deck card not found")
    return out(r)


async def remove(db, id_: str, quantity: int | None = None) -> dict:
    """Take copies out (all by default). No exit history: deck cards carry no sale or cost."""
    it = await db.deck_cards.find_one({"_id": oid(id_)})
    if not it:
        raise HTTPException(404, "deck card not found")
    qty = min(quantity or it["quantity"], it["quantity"])
    left = it["quantity"] - qty
    await _guard_reserved(db, id_, max(left, 0))
    if left <= 0:
        await db.deck_cards.delete_one({"_id": it["_id"]})
    else:
        _, o_set, o_unset = og.after_take(it, qty)
        await db.deck_cards.update_one({"_id": it["_id"]}, {"$set": {
            "quantity": left, "updated_at": utcnow(), "placements": placement.trim(it["quantity"], it.get("placements"), left),
            **o_set}, **({"$unset": o_unset} if o_unset else {})})
    return {"deleted": left <= 0, "quantity": max(left, 0), "removed": qty}


async def _log_move(db, direction: str, it: dict, qty: int, extra: dict) -> None:
    await db.deck_moves.insert_one({
        "game": current(), "at": utcnow(), "direction": direction, "card_id": it["card_id"], "variant": it.get("variant"),
        "language": it.get("language"), "quantity": qty, **extra})


async def move_to_deck(db, item_id: str, quantity: int) -> dict:
    """Collection stack -> Deck cards. Raw cards only; condition, cost and photos stay in the log / are dropped by the
    user's choice. The log row is written first and the source is decremented last, so a crash duplicates, never loses."""
    if not enabled_games()[current()].get("deck_cards"):
        raise HTTPException(404, "not available for this game")
    it = await db.collection_items.find_one({"_id": collection_svc.oid(item_id)})
    if not it:
        raise HTTPException(404, "item not found")
    if it.get("grading"):
        raise HTTPException(409, "a graded slab cannot move to Deck cards")
    card = await db.cards.find_one({"_id": it["card_id"]}, {"kind": 1})
    if card and card.get("kind") in ("sealed", "other"):
        raise HTTPException(409, "sealed products and other items cannot move to Deck cards")
    if sale.status_of(it) != "none":
        raise HTTPException(409, "this stack is published: remove its listing first")
    qty = min(quantity, it["quantity"])
    await reservation.guard_reserved(db, item_id, it["quantity"] - qty)
    _, taken = placement.take(it["quantity"], it.get("placements"), qty)
    o_taken, o_left = og.take(it.get("origins"), it["quantity"], qty)
    await _log_move(db, "to_deck", it, qty, {"condition": it.get("condition"), "acquired": it.get("acquired"),
                                               "from_stack_id": str(it["_id"]), "placements": taken, "origins": o_taken})
    stack = await add(db, DeckCardIn(card_id=it["card_id"], variant=it.get("variant"), language=it.get("language") or "en",
                                     quantity=qty, ownership=own.of(it)), origins=o_taken)
    from app.services.collection import places
    await places.merge_into(db, "deck_cards", ObjectId(stack["id"]), taken)
    left = it["quantity"] - qty
    try:
        if left <= 0:
            await db.collection_items.delete_one({"_id": it["_id"]})
            await db.photos.delete_many({"stack_id": str(it["_id"])})
        else:
            c_set, c_unset = copies_svc.condition_patch(it, set(range(left + 1, it["quantity"] + 1)))   # deck cards keep no condition
            o_set, o_unset = og.set_fields(o_left, left)
            unset = {**c_unset, **o_unset}
            await db.collection_items.update_one(
                {"_id": it["_id"]}, {"$set": {"quantity": left, "updated_at": utcnow(), **c_set, **o_set,
                                              "placements": placement.trim(it["quantity"], it.get("placements"), left)},
                                     **({"$unset": unset} if unset else {})})
            await copies_svc.drop(db, str(it["_id"]), it["quantity"], set(range(left + 1, it["quantity"] + 1)))   # top copies' photos
    finally:
        valuation_cache.bump()
    return {"moved": qty, "collection_left": max(left, 0), "deck_card": stack}


async def move_to_collection(db, id_: str, quantity: int, condition: str) -> dict:
    """Deck stack -> Collection (raw, given condition, no cost). Collection add first, deck decrement last."""
    it = await db.deck_cards.find_one({"_id": oid(id_)})
    if not it:
        raise HTTPException(404, "deck card not found")
    qty = min(quantity, it["quantity"])
    await _guard_reserved(db, id_, it["quantity"] - qty)
    _, taken = placement.take(it["quantity"], it.get("placements"), qty)
    o_taken, _ = og.take(it.get("origins"), it["quantity"], qty)
    await _log_move(db, "to_collection", it, qty, {"condition": condition, "from_stack_id": str(it["_id"]), "placements": taken,
                                                   "origins": o_taken})
    stack = await collection_svc.add(db, CollectionIn(card_id=it["card_id"], variant=it.get("variant"),
                                                      language=it.get("language") or "en", condition=condition, quantity=qty,
                                                      ownership=own.of(it)), origins=o_taken)
    from app.services.collection import places
    await places.merge_into(db, "collection_items", ObjectId(stack["id"]), taken)
    res = await remove(db, id_, qty)
    return {"moved": qty, "deck_left": res["quantity"], "stack": stack}


async def recent_moves(db, limit: int = 50) -> list[dict]:
    out_ = []
    async for m in db.deck_moves.find(gf()).sort("at", -1).limit(limit):
        m["id"] = str(m.pop("_id"))
        m["at"] = m["at"].isoformat()
        out_.append(m)
    return out_
