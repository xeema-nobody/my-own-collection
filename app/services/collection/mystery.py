"""Mystery products (Step 10E): a booster or box of random Selling items sold as one Vinted listing.

Propose is stateless (nothing stored, nothing moved; a new seed is a reroll). Accept MOVES the picks out of their
stacks into the product (`mystery_products.items`, each with a snapshot of the stack it came from); the copies take
their `placements` along (`placement.take`), so a place never lists them. Dissolve (or removing an item) puts the
copies back unplaced: into the same stack id when it still exists (photos stay attached), else into a twin with the
same `stack_key`, else a recreated stack with the old id. The product shows up in Others as a catalog entry
`other:<game>:mystery-<id>` (`manual_price` = the asking price) with one stack of 1, so Others value, places, sale
and removal work unchanged. Order of writes: add to the target first, shrink the source last (a crash duplicates a
copy, never loses it)."""
import random
from pathlib import Path

from bson import ObjectId
from fastapi import HTTPException

from app.config import TCG_NAMES
from app.core.ids import to_oid
from app.core.time import utcnow
from app.db.models import (
    CollectionIn,
    MysteryCreateIn,
    MysteryPatch,
    MysteryPick,
    MysteryProposeIn,
    MysterySettings,
    OtherIn,
)
from app.game import current, gf, stamp
from app.services.collection import collection as coll
from app.services.collection import copies as copies_svc
from app.services.collection import mystery_pick as mp
from app.services.collection import origins as og
from app.services.collection import others, placement
from app.services.collection import photos as photos_svc
from app.services.decks import deck_cards
from app.services.pricing import valuation_cache
from app.services.trade.listing_pack import with_footer
from app.services.trade.publish_queue import ACTIVE

CONFIG_ID = "mystery"
CATEGORY = "Trading card lots"
ASSETS = Path(__file__).resolve().parents[2] / "assets" / "mystery"
OPEN_STATES = ("active", "listed")           # states in which the contents / price may change
SNAP_DROP = ("sale", "placements", "copy_conditions", "origins")   # a stack comes back unplaced, not for sale, with one condition


def oid(id_: str) -> ObjectId:
    return to_oid(id_, lambda: HTTPException(404, "mystery product not found"))


# ---- settings -------------------------------------------------------------------------------------------------------

async def get_settings(db) -> dict:
    d = await db.app_config.find_one({"_id": CONFIG_ID}) or {}
    return MysterySettings(**{k: v for k, v in d.items() if k != "_id"}).model_dump()


async def put_settings(db, s: MysterySettings) -> dict:
    await db.app_config.update_one({"_id": CONFIG_ID}, {"$set": s.model_dump()}, upsert=True)
    return s.model_dump()


# ---- pool + proposal ------------------------------------------------------------------------------------------------

async def _pool(db, kind: str, include_slabs: bool, extra: bool = False) -> list[dict]:
    blocked = {d["item_id"].split("#")[0] async for d in db.publish_queue.find({"state": {"$in": list(ACTIVE)}}, {"item_id": 1})}
    return mp.eligible(await coll.valuate(db, kind="all", ownership="selling"), await deck_cards.valuate(db, "selling"),
                       kind=kind, include_slabs=include_slabs, blocked=blocked, reserved=await deck_cards.reserved_map(db), extra=extra)


async def propose(db, b: MysteryProposeIn) -> dict:
    cfg = await get_settings(db)
    lo, hi = b.ratio_min or cfg["ratio_min"], b.ratio_max or cfg["ratio_max"]
    if lo > hi:
        raise HTTPException(422, "ratio_min must not exceed ratio_max")
    seed = b.seed if b.seed is not None else random.SystemRandom().randrange(2**31)
    pool = await _pool(db, b.type, b.include_slabs)
    return {**mp.propose(pool, b.price, lo, hi, seed), "pool": len(pool), "pool_copies": sum(s["free"] for s in pool),
            "ratio_min": lo, "ratio_max": hi}


def _merge_picks(picks: list[MysteryPick]) -> list[MysteryPick]:
    acc: dict[tuple[str, str], int] = {}
    for p in picks:
        acc[(p.source, p.stack_id)] = acc.get((p.source, p.stack_id), 0) + p.quantity
    return [MysteryPick(source=s, stack_id=i, quantity=q) for (s, i), q in acc.items()]


def _check(picks: list[MysteryPick], pool: list[dict]) -> list[MysteryPick]:
    by = {(s["source"], s["stack_id"]): s for s in pool}
    merged = _merge_picks(picks)
    for p in merged:
        s = by.get((p.source, p.stack_id))
        if s is None:
            raise HTTPException(409, "a picked stack is no longer available (own, on a sale list, queued, reserved, unpriced or gone): propose again")
        if p.quantity > s["free"]:
            raise HTTPException(409, f"only {s['free']} cop{'y is' if s['free'] == 1 else 'ies are'} free of {s['name']}: propose again")
    return merged


# ---- moving copies --------------------------------------------------------------------------------------------------

def _col(db, source: str):
    return db.collection_items if source == "collection" else db.deck_cards


def _kind_of(source: str, doc: dict, card: dict | None) -> str:
    if source == "deck":
        return "deck"
    return coll.row_kind({"card": card, "item": doc})


async def _take(db, source: str, stack_id: str, qty: int, unit_value: int | None) -> dict:
    """Move `qty` copies out of a stack; returns the product item. The target (the item) is written by the caller
    BEFORE the source shrinks, see `_move_in`."""
    col = _col(db, source)
    it = await col.find_one({"_id": coll.oid(stack_id)} if source == "collection" else gf(_id=deck_cards.oid(stack_id)))
    if not it or it["quantity"] < qty:
        raise HTTPException(409, "a picked stack changed: propose again")
    card = await db.cards.find_one({"_id": it["card_id"]}, {"name": 1, "kind": 1, "mystery_id": 1})
    _, taken = placement.take(it["quantity"], it.get("placements"), qty)
    o_taken, _ = og.take(it.get("origins"), it["quantity"], qty)   # Step 23: the item keeps the origins of its copies
    return {"source": source, "stack_id": stack_id, "card_id": it["card_id"], "name": (card or {}).get("name") or it["card_id"],
            "kind": _kind_of(source, it, card), "quantity": qty, "unit_value": unit_value, "taken": taken, "origins": o_taken,
            "stack": {k: x for k, x in it.items() if k not in SNAP_DROP and k != "quantity"}}


async def _shrink(db, source: str, it_id: str, qty: int) -> None:
    col, now = _col(db, source), utcnow()
    q = {"_id": coll.oid(it_id)} if source == "collection" else {"_id": deck_cards.oid(it_id)}
    it = await col.find_one(q)
    if not it:
        return
    left = it["quantity"] - qty
    if left <= 0:
        await col.delete_one({"_id": it["_id"]})
    else:
        c_set, c_unset = (copies_svc.condition_patch(it, set(range(left + 1, it["quantity"] + 1)))
                          if source == "collection" else ({}, {}))
        _, o_set, o_unset = og.after_take(it, qty)
        unset = {**c_unset, **o_unset}
        await col.update_one({"_id": it["_id"]}, {"$set": {"quantity": left, "updated_at": now, **c_set, **o_set,
                                                           "placements": placement.take(it["quantity"], it.get("placements"), qty)[0]},
                                                  **({"$unset": unset} if unset else {})})


async def _move_in(db, product_id: ObjectId, picks: list[MysteryPick], pool: list[dict]) -> None:
    """Item first (target), source last. `pool` supplies each stack's unit value."""
    unit = {(x["source"], x["stack_id"]): x["unit_value"] for x in pool}
    for p in picks:
        item = await _take(db, p.source, p.stack_id, p.quantity, unit[(p.source, p.stack_id)])
        d = await db.mystery_products.find_one({"_id": product_id}, {"items": 1})
        cur = next((i for i in d["items"] if i["source"] == p.source and i["stack_id"] == p.stack_id), None)
        if cur is None:
            await db.mystery_products.update_one({"_id": product_id}, {"$push": {"items": item}, "$set": {"updated_at": utcnow()}})
        else:
            await db.mystery_products.update_one(
                {"_id": product_id, "items": {"$elemMatch": {"source": p.source, "stack_id": p.stack_id}}},
                {"$inc": {"items.$.quantity": p.quantity},
                 "$set": {"items.$.unit_value": item["unit_value"], "updated_at": utcnow(),
                          "items.$.origins": og.norm(og.merge(cur.get("origins"), item["origins"]), cur["quantity"] + p.quantity)}})
        await _shrink(db, p.source, p.stack_id, p.quantity)
    valuation_cache.bump()


async def _restore(db, item: dict, qty: int) -> None:
    """Put `qty` copies of an item back, unplaced."""
    col, now = _col(db, item["source"]), utcnow()
    snap = item["stack"]
    sid = coll.oid(item["stack_id"]) if item["source"] == "collection" else deck_cards.oid(item["stack_id"])
    back, _ = og.take(item.get("origins"), item["quantity"], qty)    # the leaving copies take their origins back
    same = await col.find_one({"_id": sid}, {"quantity": 1, "origins": 1})
    if same:
        await col.update_one({"_id": sid}, {"$inc": {"quantity": qty}, "$set": {
            "updated_at": now, **_origins_set(same, back, qty)}})
        return
    twin = await col.find_one({"stack_key": snap["stack_key"], **({} if item["source"] == "collection" else gf())})
    if twin:
        await col.update_one({"_id": twin["_id"]}, {"$inc": {"quantity": qty}, "$set": {
            "updated_at": now, **_origins_set(twin, back, qty)}})
        return
    await col.insert_one({**snap, "_id": sid, "quantity": qty, "updated_at": now, **({"origins": back} if back else {})})


def _origins_set(stack: dict, back: list[dict], qty: int) -> dict:
    return {"origins": og.norm(og.merge(stack.get("origins"), back), stack["quantity"] + qty)} if back else {}


# ---- product --------------------------------------------------------------------------------------------------------

def _counts(items: list[dict]) -> dict:
    out = {"cards": 0, "sealed": 0, "other": 0}
    for i in items:
        out["sealed" if i.get("kind") == "sealed" else "other" if i.get("kind") == "other" else "cards"] += i["quantity"]
    return out


def draft_text(kind: str, items: list[dict]) -> tuple[str, str]:
    """Title + description of a mystery listing. Says what the buyer gets, never what is inside or how much it is worth."""
    c = _counts(items)
    tcg = TCG_NAMES.get(current(), TCG_NAMES["pokemon"])
    parts = [f"{c['cards']} {tcg} card{'s' if c['cards'] != 1 else ''}"] if c["cards"] else []
    if c["sealed"]:
        parts.append(f"{c['sealed']} sealed product{'s' if c['sealed'] != 1 else ''}")
    if c["other"]:
        parts.append(f"{c['other']} extra{'s' if c['other'] != 1 else ''} (sleeves or accessories)")
    what = ", ".join(parts) or f"{tcg} items"
    title = (f"Mystery booster - {c['cards']} cards" if kind == "booster" else f"Mystery box - {tcg}")[:100]
    desc = (f"🎁 Mystery {kind}: {what}, picked at random from my collection.\n\n"
            "What is inside is a surprise: the contents are not revealed and cannot be chosen or swapped. "
            "A specific card or a hit is not guaranteed.\n\n"
            "Shipped well packed. Message me with any question, I am happy to combine several items.")
    return title, with_footer(desc, 2000, min_order=False)


def _view(d: dict, photos: int = 0) -> dict:
    items = [{k: i.get(k) for k in ("source", "stack_id", "card_id", "name", "kind", "quantity", "unit_value")} for i in d["items"]]
    known = [i for i in items if i["unit_value"] is not None]
    contents = sum(i["quantity"] * i["unit_value"] for i in known)
    out = {"id": str(d["_id"]), **{k: d.get(k) for k in ("type", "price", "currency", "state", "include_slabs", "stack_id", "title",
                                                          "description", "category", "condition", "parcel", "url", "card_id")},
           "items": items, "copies": sum(i["quantity"] for i in items), "contents_value": contents,
           "unpriced_items": len(items) - len(known), "ratio": round(contents / d["price"], 4) if d.get("price") else None,
           "photos": photos, "created_at": d["created_at"].isoformat(), "updated_at": d["updated_at"].isoformat()}
    return out


async def _get(db, id_: str) -> dict:
    d = await db.mystery_products.find_one(gf(_id=oid(id_)))
    if not d:
        raise HTTPException(404, "mystery product not found")
    return d


async def get(db, id_: str) -> dict:
    d = await _get(db, id_)
    return _view(d, await db.photos.count_documents({"stack_id": f"mystery:{id_}"}))


async def list_all(db, states: list[str] | None = None) -> list[dict]:
    q = gf(**({"state": {"$in": states}} if states else {}))
    docs = [d async for d in db.mystery_products.find(q).sort("created_at", -1)]
    counts = await photos_svc.counts(db, [f"mystery:{d['_id']}" for d in docs])
    return [_view(d, counts.get(f"mystery:{d['_id']}", {}).get("count", 0)) for d in docs]


async def create(db, b: MysteryCreateIn) -> dict:
    pool = await _pool(db, b.type, b.include_slabs)
    picks = _check(b.picks, pool)
    pid, now = ObjectId(), utcnow()
    entry = await others.ensure_entry(db, OtherIn(name=f"Mystery {b.type} {str(pid)[-6:]}", unit_price=b.price))
    await db.cards.update_one({"_id": entry["_id"]}, {"$set": {"mystery_id": str(pid)}})
    stack = await coll.add(db, CollectionIn(card_id=entry["_id"], condition=others.CONDITION, quantity=1))
    title, desc = draft_text(b.type, [])
    doc = stamp({"_id": pid, "type": b.type, "price": b.price, "currency": "EUR", "include_slabs": b.include_slabs, "state": "active",
                 "items": [], "stack_id": stack["id"], "card_id": entry["_id"], "title": title, "description": desc,
                 "category": CATEGORY, "condition": "Good", "parcel": "medium", "url": None, "created_at": now, "updated_at": now})
    await db.mystery_products.insert_one(doc)
    try:
        await _move_in(db, pid, picks, pool)
    except Exception:
        await dissolve(db, str(pid))      # put back whatever already moved, leave nothing half-made
        raise
    await _redraft_doc(db, pid)
    await add_generic_photos(db, str(pid), b.type)
    return await get(db, str(pid))


async def _redraft_doc(db, pid: ObjectId) -> None:
    d = await db.mystery_products.find_one({"_id": pid})
    title, desc = draft_text(d["type"], d["items"])
    await db.mystery_products.update_one({"_id": pid}, {"$set": {"title": title, "description": desc}})


async def redraft(db, id_: str) -> dict:
    """Fresh title / description from the current contents (the user's edits are replaced)."""
    d = await _get(db, id_)
    if d["state"] not in OPEN_STATES:
        raise HTTPException(409, f"product is {d['state']}")
    await _redraft_doc(db, d["_id"])
    return await get(db, id_)


async def add_generic_photos(db, product_id: str, kind: str) -> int:
    n = 0
    for k in (1, 2, 3):
        f = ASSETS / f"{kind}_{k}.jpg"
        if f.is_file():
            await photos_svc.add(db, f"mystery:{product_id}", f.read_bytes(), "other")
            n += 1
    return n


async def _editable(db, d: dict) -> None:
    if d["state"] not in OPEN_STATES:
        raise HTTPException(409, f"product is {d['state']}")
    if await db.publish_queue.find_one({"item_id": f"mystery:{d['_id']}", "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
        raise HTTPException(409, "cancel the Vinted queue entry first")


async def patch(db, id_: str, p: MysteryPatch) -> dict:
    d = await _get(db, id_)
    upd = p.model_dump(exclude_unset=True)
    if not upd:
        raise HTTPException(422, "nothing to change")
    if d["state"] == "sold":
        raise HTTPException(409, "product is sold")
    if set(upd) - {"url"}:
        await _editable(db, d)
    upd["updated_at"] = utcnow()
    await db.mystery_products.update_one({"_id": d["_id"]}, {"$set": upd})
    if "price" in upd:
        await others.set_price(db, d["card_id"], upd["price"])
    return await get(db, id_)


async def candidates(db, id_: str, q: str | None = None, limit: int = 50) -> list[dict]:
    """Stacks that may still be added to this product (same rules as a proposal, plus Others items), by name."""
    d = await _get(db, id_)
    toks = (q or "").lower().split()
    pool = [s for s in await _pool(db, d["type"], d["include_slabs"], extra=True) if all(t in s["name"].lower() for t in toks)]
    return sorted(pool, key=lambda s: (s["name"].lower(), s["stack_id"]))[:limit]


async def add_items(db, id_: str, picks: list[MysteryPick]) -> dict:
    d = await _get(db, id_)
    await _editable(db, d)
    pool = await _pool(db, d["type"], d["include_slabs"], extra=True)
    await _move_in(db, d["_id"], _check(picks, pool), pool)
    return await get(db, id_)


async def remove_items(db, id_: str, picks: list[MysteryPick]) -> dict:
    d = await _get(db, id_)
    await _editable(db, d)
    for p in _merge_picks(picks):
        item = next((i for i in d["items"] if i["source"] == p.source and i["stack_id"] == p.stack_id), None)
        if item is None or p.quantity > item["quantity"]:
            raise HTTPException(409, "that item is not in the product (or fewer copies are)")
    for p in _merge_picks(picks):
        item = next(i for i in d["items"] if i["source"] == p.source and i["stack_id"] == p.stack_id)
        await _restore(db, item, p.quantity)
        if p.quantity >= item["quantity"]:
            await db.mystery_products.update_one({"_id": d["_id"]}, {"$pull": {"items": {"source": p.source, "stack_id": p.stack_id}}})
        else:
            _, o_left = og.take(item.get("origins"), item["quantity"], p.quantity)
            await db.mystery_products.update_one(
                {"_id": d["_id"], "items": {"$elemMatch": {"source": p.source, "stack_id": p.stack_id}}},
                {"$inc": {"items.$.quantity": -p.quantity}, "$set": {"items.$.origins": o_left}})
    valuation_cache.bump()
    return await get(db, id_)


async def dissolve(db, id_: str) -> dict:
    d = await _get(db, id_)
    await _editable(db, d)
    for item in d["items"]:
        await _restore(db, item, item["quantity"])
    await db.collection_items.delete_one({"_id": ObjectId(d["stack_id"])})
    await db.photos.delete_many({"stack_id": d["stack_id"]})
    await db.cards.delete_one({"_id": d["card_id"], "kind": "other"})
    await photos_svc.delete_for_stack(db, f"mystery:{id_}")
    await db.mystery_products.delete_one({"_id": d["_id"]})
    valuation_cache.bump()
    return {"dissolved": True, "copies": sum(i["quantity"] for i in d["items"])}


# ---- hooks from collection.remove -------------------------------------------------------------------------------------

async def _by_stack(db, item: dict) -> dict | None:
    if not str(item.get("card_id", "")).startswith("other:"):
        return None
    return await db.mystery_products.find_one({"stack_id": str(item["_id"])})


async def guard_remove(db, item: dict, reason: str) -> None:
    """The product's stack leaves only as a sale: anything else would lose the contents (use Dissolve)."""
    if reason != "sold" and await _by_stack(db, item):
        raise HTTPException(409, "this is a mystery product: Dissolve it to get its items back, or sell it")


async def on_removed(db, item: dict, reason: str) -> None:
    p = await _by_stack(db, item)
    if p and reason == "sold":
        await db.mystery_products.update_one({"_id": p["_id"]}, {"$set": {"state": "sold", "updated_at": utcnow()}})
        await db.publish_queue.update_many({"item_id": f"mystery:{p['_id']}", "state": {"$in": list(ACTIVE)}},
                                           {"$set": {"state": "cancelled", "updated_at": utcnow()}})


async def guard_not_product(db, item: dict, action: str) -> None:
    if await _by_stack(db, item):
        raise HTTPException(409, f"a mystery product cannot be {action}")
