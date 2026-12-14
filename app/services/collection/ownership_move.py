"""Move copies between Own and Selling (Step 10A): collection stacks (sealed too) and deck cards.

Quantity-aware. A whole stack with no twin on the other side flips in place (same id, photos, reservations). A
partial move, or one that meets a twin, adds to the target first (weighted cost merge) and shrinks the source last, so
a crash duplicates a copy rather than losing it. Moving to Own is refused while the row is on a sale list, in the
publish queue or in an open deck listing. Each row reports its own result; one bad row never blocks the others."""
from datetime import datetime

from fastapi import HTTPException

from app.core.time import utcnow
from app.db.models import OwnershipMove
from app.game import gf
from app.services.collection import acquisition, placement, reservation
from app.services.collection import collection as coll
from app.services.collection import copies as copies_svc
from app.services.collection import origins as og
from app.services.collection import ownership as own
from app.services.decks import deck_cards
from app.services.pricing import valuation_cache
from app.services.trade import sale
from app.services.trade.deck_sale import OPEN as LISTING_OPEN
from app.services.trade.publish_queue import ACTIVE


def _tidy(moves: list[OwnershipMove]) -> list[OwnershipMove]:
    seen: dict[str, OwnershipMove] = {}
    for m in moves:
        seen.setdefault(m.id, m)
    return list(seen.values())


async def _run(moves: list[OwnershipMove], to: str, one) -> dict:
    results = []
    try:
        for m in _tidy(moves):
            try:
                results.append({"id": m.id, "ok": True, **await one(m, to)})
            except HTTPException as e:
                results.append({"id": m.id, "ok": False, "error": e.detail})
    finally:
        valuation_cache.bump()
    return {"to": to, "moved": sum(r["ok"] for r in results), "failed": sum(not r["ok"] for r in results),
            "copies": sum(r.get("moved", 0) for r in results if r["ok"]), "results": results}


def _fresh(it: dict, key: str, qty: int, now: datetime, conds: list | None = None) -> dict:
    """New stack for moved copies. `copy_conditions` is numbered for the SOURCE stack, so it is never copied: the
    new stack gets the overrides of the copies that actually moved (`conds`, in order)."""
    doc = {k: v for k, v in it.items() if k not in ("_id", "sale", "stack_key", "placements", "copy_conditions", "origins")}
    fresh = copies_svc.fresh_conditions(it.get("condition"), conds or [])
    return {**doc, **({"copy_conditions": fresh} if fresh else {}), "stack_key": key, "quantity": qty,
            "created_at": now, "updated_at": now}


# ---- collection stacks -------------------------------------------------------

async def move_collection(db, moves: list[OwnershipMove], to: str) -> dict:
    return await _run(moves, to, lambda m, t: _one_collection(db, m, t))


async def _one_collection(db, m: OwnershipMove, to: str) -> dict:
    it = await db.collection_items.find_one({"_id": coll.oid(m.id)})
    if not it:
        raise HTTPException(404, "item not found")
    if own.of(it) == to:
        raise HTTPException(409, f"already {to}")
    if to == own.OWN:
        from app.services.collection import mystery
        await mystery.guard_not_product(db, it, "moved to Own")
        if sale.status_of(it) != "none":
            raise HTTPException(409, "this stack is on a sale list: clear it first")
        if await db.publish_queue.find_one({**copies_svc.stack_filter(m.id), "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
            raise HTTPException(409, "this stack is in the publish queue: cancel it first")
    qty = min(m.quantity or it["quantity"], it["quantity"])
    now = utcnow()
    key = own.key(own.base_key(it["stack_key"]), to)
    twin = await db.collection_items.find_one({"stack_key": key})
    whole = qty == it["quantity"]
    if not (whole and twin is None):            # the stack keeps its id only when the whole stack just changes side
        await reservation.guard_reserved(db, m.id, it["quantity"] - qty)
    left_pl, taken = placement.take(it["quantity"], it.get("placements"), qty)
    if whole and twin is None:
        await db.collection_items.update_one({"_id": it["_id"]}, {"$set": {"ownership": to, "stack_key": key, "updated_at": now}})
        return {"moved": qty, "stack_id": m.id}
    moved = list(range(it["quantity"] - qty + 1, it["quantity"] + 1))      # the top copies leave
    conds = copies_svc.conditions_of_copies(it, moved)
    o_taken, o_left = og.take(it.get("origins"), it["quantity"], qty)     # origins follow the copies (untracked leave first)
    if twin is None:
        target = (await db.collection_items.insert_one(
            _fresh(it, key, qty, now, conds) | {"ownership": to, "placements": taken} | ({"origins": o_taken} if o_taken else {}))).inserted_id
    else:
        merged, _ = acquisition.weighted_merge(twin.get("acquired"), it.get("acquired"), twin["quantity"], qty)
        c_set, c_unset = copies_svc.appended_patch(twin, conds)         # they become the twin's copies after its own
        upd = {"$inc": {"quantity": qty}, "$set": {"acquired": merged, "updated_at": now, **c_set,
                                                    "placements": placement.norm(placement.merge(twin.get("placements"), taken), twin["quantity"] + qty)}}
        if o_taken:
            upd["$set"]["origins"] = og.norm(og.merge(twin.get("origins"), o_taken), twin["quantity"] + qty)
        if c_unset:
            upd["$unset"] = c_unset
        await db.collection_items.update_one({"_id": twin["_id"]}, upd)
        before = acquisition.norm(twin.get("acquired"))
        if merged != before:
            await acquisition.log_edit(db, twin, "merge", before, merged)
        target = twin["_id"]
    if whole:                                   # source is gone: its photos follow the stack
        if twin is not None:                    # they become the copies after the twin's own
            await db.photos.update_many({"stack_id": m.id, "copy": None}, {"$set": {"copy": 1}})
            await db.photos.update_many({"stack_id": m.id}, {"$inc": {"copy": twin["quantity"]}})
        await db.photos.update_many({"stack_id": m.id}, {"$set": {"stack_id": str(target)}})
        await db.collection_items.delete_one({"_id": it["_id"]})
    else:
        c_set, c_unset = copies_svc.condition_patch(it, set(moved))
        o_set, o_unset = og.set_fields(o_left, it["quantity"] - qty)
        unset = {**c_unset, **o_unset}
        await db.collection_items.update_one({"_id": it["_id"]}, {"$set": {
            "quantity": it["quantity"] - qty, "updated_at": now, "placements": left_pl, **c_set, **o_set},
            **({"$unset": unset} if unset else {})})
        await copies_svc.drop(db, m.id, it["quantity"], set(moved))   # top copies' photos
    return {"moved": qty, "stack_id": str(target)}


# ---- deck cards -----------------------------------------------------------------

async def move_deck(db, moves: list[OwnershipMove], to: str) -> dict:
    return await _run(moves, to, lambda m, t: _one_deck(db, m, t))


async def _in_open_listing(db, stack_id: str) -> bool:
    decks = [d["_id"] async for d in db.decks.find(gf(**{"cards.stack_id": stack_id}), {"_id": 1})]
    if not decks:
        return False
    ids = [str(d) for d in decks]
    return bool(await db.deck_listings.find_one(gf(deck_ids={"$in": ids}, state={"$in": list(LISTING_OPEN)}), {"_id": 1}))


async def _one_deck(db, m: OwnershipMove, to: str) -> dict:
    it = await db.deck_cards.find_one(gf(_id=deck_cards.oid(m.id)))
    if not it:
        raise HTTPException(404, "deck card not found")
    if own.of(it) == to:
        raise HTTPException(409, f"already {to}")
    if to == own.OWN and await _in_open_listing(db, m.id):
        raise HTTPException(409, "a deck using this card is in an open listing: take it out of the listing first")
    qty = min(m.quantity or it["quantity"], it["quantity"])
    now = utcnow()
    key = own.key(own.base_key(it["stack_key"]), to)
    twin = await db.deck_cards.find_one(gf(stack_key=key))
    whole = qty == it["quantity"]
    left_pl, taken = placement.take(it["quantity"], it.get("placements"), qty)
    if whole and twin is None:      # same stack id: decks keep their reservation
        await db.deck_cards.update_one({"_id": it["_id"]}, {"$set": {"ownership": to, "stack_key": key, "updated_at": now}})
        return {"moved": qty, "stack_id": m.id}
    free = it["quantity"] - (await deck_cards.reserved_map(db)).get(m.id, 0)
    if qty > free:                  # a new stack id would drop the reservation: only free copies may leave
        held = it["quantity"] - free
        raise HTTPException(409, f"{held} cop{'y is' if held == 1 else 'ies are'} reserved by decks: only {free} can move")
    o_taken, o_left = og.take(it.get("origins"), it["quantity"], qty)
    if twin is None:
        target = (await db.deck_cards.insert_one(_fresh(it, key, qty, now) | {"ownership": to, "placements": taken}
                                                 | ({"origins": o_taken} if o_taken else {}))).inserted_id
    else:
        await db.deck_cards.update_one({"_id": twin["_id"]}, {"$inc": {"quantity": qty}, "$set": {
            "updated_at": now, "placements": placement.norm(placement.merge(twin.get("placements"), taken), twin["quantity"] + qty),
            **({"origins": og.norm(og.merge(twin.get("origins"), o_taken), twin["quantity"] + qty)} if o_taken else {})}})
        target = twin["_id"]
    if whole:
        await db.deck_cards.delete_one({"_id": it["_id"]})
    else:
        o_set, o_unset = og.set_fields(o_left, it["quantity"] - qty)
        await db.deck_cards.update_one({"_id": it["_id"]}, {"$set": {
            "quantity": it["quantity"] - qty, "updated_at": now, "placements": left_pl, **o_set},
            **({"$unset": o_unset} if o_unset else {})})
    return {"moved": qty, "stack_id": str(target)}
