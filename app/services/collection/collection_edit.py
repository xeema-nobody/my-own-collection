"""Editing a stack (`PATCH /api/collection/{id}`) and small item lookups (Step 24F: moved out of the router)."""
from fastapi import HTTPException

from app.core.time import utcnow
from app.db.models import CollectionPatch
from app.services.collection import acquisition, copies, reservation
from app.services.collection import collection as svc
from app.services.collection import origins as og
from app.services.collection import others as others_svc
from app.services.pricing import valuation_cache
from app.services.pricing.valuation import manual_priced


async def get_item(db, oid) -> dict:
    it = await db.collection_items.find_one({"_id": oid})
    if not it:
        raise HTTPException(404, "item not found")
    return it


async def photo_stack_ids(db) -> set:
    """Stacks that have at least one photo."""
    return {x for x in await db.photos.distinct("stack_id")}


async def quantity_of(db, item_id: str) -> int:
    it = await db.collection_items.find_one({"_id": svc.oid(item_id)}, {"quantity": 1})
    if not it:
        raise HTTPException(404, "item not found")
    return it["quantity"]


async def patch_item(db, item_id: str, body: CollectionPatch) -> dict:
    oid = svc.oid(item_id)
    fields = body.model_dump(mode="json", exclude_unset=True)
    if "acquired" in fields and fields["acquired"] is None:
        raise HTTPException(422, "acquired cannot be null; send null fields to clear them")
    acq = fields.pop("acquired", None)
    unit_price = fields.pop("unit_price", None)
    if unit_price is not None:
        it = await get_item(db, oid)
        card = await db.cards.find_one({"_id": it["card_id"]}, {"kind": 1, "tcg": 1})
        if not manual_priced(card):
            raise HTTPException(422, "unit_price is only for Others and non-Pokémon sealed products (Pokémon sealed is priced by the scraped sources)")
        await others_svc.set_price(db, it["card_id"], unit_price)
    before = None
    if fields.get("quantity") is not None:
        await reservation.guard_reserved(db, item_id, fields["quantity"])
        before = await db.collection_items.find_one({"_id": oid})
    if fields:
        fields["updated_at"] = utcnow()
        upd: dict = {"$set": fields}
        gone: set[int] = set()
        if before and fields["quantity"] < before["quantity"]:      # fewer copies: the top ones leave with their state
            gone = set(range(fields["quantity"] + 1, before["quantity"] + 1))
            _, o_set, o_unset = og.after_take(before, len(gone))     # origins: untracked copies leave first
            fields.update(o_set)
            if o_unset:
                upd.setdefault("$unset", {}).update(o_unset)
            if before.get("sale"):
                sale_doc = copies.sale_after(before, gone)
                if sale_doc:
                    fields["sale"] = sale_doc
                else:
                    upd.setdefault("$unset", {})["sale"] = ""
            cc_set, cc_unset = copies.condition_patch(before, gone)
            fields.update(cc_set)
            if cc_unset:
                upd.setdefault("$unset", {}).update(cc_unset)
        if not (await db.collection_items.update_one({"_id": oid}, upd)).matched_count:
            raise HTTPException(404, "item not found")
        if gone:
            await copies.drop(db, item_id, before["quantity"], gone)
        valuation_cache.bump()
    if acq:
        if await acquisition.apply_patch(db, oid, acq) is None:
            raise HTTPException(404, "item not found")
    return svc._out(await get_item(db, oid))

