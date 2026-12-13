from datetime import datetime, timezone

from fastapi import Depends, APIRouter, HTTPException, Query, Request
from fastapi.responses import Response

from app.services import valuation_cache
from app.api.deps import get_game, get_db, spawn
from app.config import settings
from app.db.models import (CopyConditionIn, BulkAcquiredIn, BulkRemoveIn, CollectionIn, CollectionPatch, DeckMoveIn, ListingPackIn, OpenIn, OwnershipMoveIn,
                           PresetIn, RemoveIn, StackSaleIn)
from app.services import acquisition, grade_upside
from app.services import ledger as ledger_svc
from app.services import origins as og
from app.services import collection_query as cq
from app.services import copies, listing_pack as listing_svc, photos as photos_svc, presets, sale
from app.services import collection as svc
from app.services import openings as openings_svc
from app.services import others as others_svc, ownership_move, portability
from app.services import places as places_svc
from app.services import reservation
from app.services.price_fetch import price_freshness
from app.services.sealed import summary as sealed_summary
from app.services.valuation import manual_priced
from app.services.refresh import price_new_tracked

KIND_RE = "^(cards|slabs|singles|sealed|other)$"

router = APIRouter(prefix="/api/collection", tags=["collection"], dependencies=[Depends(get_game)])


@router.post("", status_code=201)
async def add_item(body: CollectionIn):
    out = await svc.add(get_db(), body)
    spawn(price_new_tracked(body.card_id))
    return out


MAX_UPLOAD = 5_000_000


@router.get("/export")
async def export(format: str = Query("json", pattern="^(json|csv)$")):
    db = get_db()
    items = await portability.export_items(db)
    body = await portability.to_csv(db, items) if format == "csv" else portability.to_json(items)
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(body, media_type="text/csv" if format == "csv" else "application/json",
                    headers={"Content-Disposition": f'attachment; filename="collection-{day}.{format}"'})


@router.post("/import")
async def import_(request: Request, format: str = Query("json", pattern="^(json|csv)$"),
                  mode: str = Query("set", pattern="^(set|add)$")):
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > MAX_UPLOAD:
        raise HTTPException(413, "file too large")
    raw = bytearray()  # raw file body (no multipart dependency); capped while streaming
    async for chunk in request.stream():
        raw += chunk
        if len(raw) > MAX_UPLOAD:
            raise HTTPException(413, "file too large")
    raw = bytes(raw)
    try:
        rows = portability.parse(raw, format)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return await portability.import_items(get_db(), rows, mode)


@router.get("")
async def list_items(q: str | None = None, tcg: str | None = None, set: str | None = None,
                     rarity: str | None = None, type: str | None = None,
                     graded: bool | None = None, grader: str | None = None, grade: str | None = None,
                     language: str | None = None, condition: str | None = None, card_id: str | None = None,
                     needs_price: bool | None = None, stale: bool | None = None, cost_missing: bool | None = None,
                     acquisition_type: str | None = Query(None, alias="acquisition", pattern="^(purchased|pulled|traded|gift|other|unset)$"),
                     price_min: int | None = Query(None, ge=0), price_max: int | None = Query(None, ge=0),
                     pl: str | None = Query(None, pattern="^(positive|negative)$"),
                     sale_status: str | None = Query(None, alias="sale", pattern="^(none|listed)$", description="listed = published, none = not published"),
                     platform: str | None = Query(None, pattern="^(vinted|cardmarket|ebay|marktplaats|other)$"),
                     has_photos: bool | None = None,
                     place: str | None = Query(None, max_length=40, description="`none` or a place id (with everything below)"),
                     in_own: str | None = Query(None, pattern="^(yes|no)$", description="card is / is not in the own collection"),
                     grade_company: str | None = Query(None, pattern="^(PSA|BGS|CGC)$", description="Singles: project grading upside at this grader"),
                     grading_fee: int | None = Query(None, ge=0, description="cents per card, default GRADING_FEE_CENTS"),
                     worth_grading: bool | None = Query(None, description="Singles: net at grade 9 >= GRADING_MIN_NET_CENTS"),
                     kind: str = Query("cards", pattern=KIND_RE),
                     ownership: str = Query("all", pattern="^(all|own|selling)$"),
                     sort: str = Query("added", pattern=f"^({'|'.join(cq.SORTS)})$"),
                     order: str | None = Query(None, pattern="^(asc|desc)$"),
                     page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    """Filtered, sorted page of valuated stacks + `totals` for the whole filtered set."""
    query = cq.Query(q=q, tcg=tcg, set=set, rarity=rarity, type=type, graded=graded, grader=grader, grade=grade,
                     language=language, condition=condition, card_id=card_id, needs_price=needs_price, stale=stale,
                     cost_missing=cost_missing, acquisition=acquisition_type, price_min=price_min,
                     price_max=price_max, pl=pl, sale=sale_status, platform=platform, has_photos=has_photos, ownership=ownership, place=place,
                     in_own=None if in_own is None or kind not in ("cards", "slabs", "singles") else in_own == "yes",
                     grade_company=grade_company, grading_fee=grading_fee, worth_grading=worth_grading, sort=sort, order=order, page=page, page_size=page_size)
    db = get_db()
    await places_svc.prepare(db, query)
    if kind in ("cards", "slabs", "singles"):
        await places_svc.prepare_owned(db, query)
    if has_photos is not None:
        query.extra["photo_ids"] = {x for x in await db.photos.distinct("stack_id")}  # `set` is a query param here
    rows = await svc.valuate(db, kind=kind)
    grading = None
    if kind == "singles" and cq.wants_upside(query):   # Step 11: other kinds ignore the params
        grading = {"company": grade_company or settings.grading_default_company,
                   "fee": settings.grading_fee_cents if grading_fee is None else grading_fee,
                   "min_net": settings.grading_min_net_cents}
        query.extra["upside"] = await grade_upside.annotate(db, cq.upside_rows(rows, query), grading["company"],
                                                            grading["fee"], grading["min_net"])
    elif query.sort == "upside" or worth_grading is not None:   # not singles: neutral, no projection
        query.sort, query.worth_grading = ("added" if query.sort == "upside" else query.sort), None
    out = cq.query(rows, query)
    if grading:
        out["grading"] = grading
    pc = await photos_svc.counts(db, [i["id"] for i in out["items"]])  # one aggregate for this page only
    for i in out["items"]:
        i["photo_count"] = (pc.get(i["id"]) or {}).get("count", 0)
        i["cover_photo"] = (pc.get(i["id"]) or {}).get("cover")
    await ledger_svc.with_labels(db, out["items"])     # origins -> "from <opening / bundle>" labels
    return out


@router.get("/exits")
async def exits(limit: int = Query(100, ge=1, le=500), card_id: str | None = Query(None, max_length=100)):
    """Sold / gifted / removed history, newest first; `card_id` = one card's history."""
    return await svc.exits(get_db(), limit, card_id)


@router.get("/sales/report")
async def sales_report():
    """Ready / listed (by platform) now plus sold totals (revenue, fees, realised profit, days to sell)."""
    return await sale.report(get_db())


@router.post("/listing-pack")
async def listing_pack(body: ListingPackIn):
    """Title / description / suggested price / photo ids per stack for one platform (nothing is saved)."""
    return await listing_svc.build_pack(get_db(), body.ids, body.platform, body.strategy, body.pct)


@router.get("/listing-pack.csv")
async def listing_pack_csv(ids: str = Query(min_length=1), strategy: str = Query("market", pattern="^(market|under|floor)$"),
                           pct: int = Query(5, ge=0, le=90)):
    """Cardmarket stock sheet of the raw stacks in `ids` (comma separated)."""
    id_list = [i for i in ids.split(",") if i][:200]
    body = await listing_svc.cardmarket_sheet(get_db(), id_list, strategy, pct)
    day = datetime.now(timezone.utc).strftime("%Y%m%d")
    return Response(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="cardmarket-{day}.csv"'})


@router.get("/{item_id}/photos.zip")
async def photos_zip(item_id: str, copy: int | None = Query(None, ge=1)):
    svc.oid(item_id)
    data = await listing_svc.photos_zip(get_db(), item_id, copy)
    if data is None:
        raise HTTPException(404, "no photos")
    return Response(data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="photos-{item_id}.zip"'})


@router.put("/{item_id}/sale")
async def put_sale(item_id: str, body: StackSaleIn):
    return await sale.set_sale(get_db(), item_id, body)


@router.get("/facets")
async def facets(kind: str = Query("cards", pattern=KIND_RE),
                 ownership: str = Query("all", pattern="^(all|own|selling)$")):
    """Distinct sets / rarities / types / languages / conditions / graders / grades with stack counts."""
    return cq.facets(await svc.valuate(get_db(), kind=kind, ownership=ownership))


@router.post("/move-ownership")
async def move_ownership(body: OwnershipMoveIn):
    """Move copies (or whole stacks) between Own and Selling, sealed products included. Per-row results."""
    return await ownership_move.move_collection(get_db(), body.moves, body.to)


@router.get("/presets")
async def list_presets(scope: str = Query("collection", pattern="^(collection|wishlist)$")):
    return await presets.list_(get_db(), scope)


@router.post("/presets", status_code=201)
async def save_preset(body: PresetIn):
    return await presets.create(get_db(), body)


@router.delete("/presets/{preset_id}", status_code=204)
async def delete_preset(preset_id: str):
    await presets.remove(get_db(), preset_id)


async def kind_summaries(ownership: str) -> dict:
    """Slabs, singles and others: stacks / units / value / cost / P/L (like the headline) per kind (sealed has its own summary)."""
    out = {}
    for k in ("slabs", "singles", "other"):
        rows = await svc.valuate(get_db(), kind=k, ownership=ownership)
        out[k] = {**acquisition.cost_stats(rows), "stacks": len(rows), "units": sum(r["item"]["quantity"] for r in rows),
                  "value": sum(r["value"] or 0 for r in rows), "unpriced": sum(1 for r in rows if r["value"] is None),
                  "needs_price": sum(1 for r in rows if r["needs_price"]), "estimated": sum(1 for r in rows if r["estimated"]),
                  "ref_raw_value": sum(r["ref_raw_value"] or 0 for r in rows),
                  "listed_stacks": sum(1 for r in rows if sale.listed_units(r["item"])),
                  "listed_units": sum(sale.listed_units(r["item"]) for r in rows),
                  "listed_market": sum(sale.listed_market(r) for r in rows),
                  "listed_asking": sum(sale.listed_base(r["item"]) for r in rows)}
    return out


@router.get("/summary")
async def summary():
    """Headline numbers = the Selling stock (value, cost, P/L, listed); `own` = the own collection beside it."""
    rows = await svc.valuate(get_db(), ownership="selling")
    own_rows = await svc.valuate(get_db(), ownership="own")
    value = {s: sum(r["values"][s] or 0 for r in rows) if any(r["values"][s] is not None for r in rows)
             else None for s in svc.source_ids()}
    costs = acquisition.cost_stats(rows)
    cost = costs["cost"]
    best = sum(r["value"] or 0 for r in rows)
    by_source = {}
    for sid in svc.source_ids():
        have = [r for r in rows if r["values"][sid] is not None and r["value"] is not None
                and r["sources"][sid]["match"] == r["match"]]  # like-for-like only
        mine, head = sum(r["values"][sid] for r in have), sum(r["value"] for r in have)
        pct = round((mine - head) / head * 100) if head else None
        by_source[sid] = {"value": value[sid], "items": sum(1 for r in rows if r["values"][sid] is not None),
                          "vs_headline_pct": pct,  # same items only: this source vs the headline value
                          "far": pct is not None and abs(pct) > settings.outlier_pct}
    return {"by_source": by_source, "distinct": len(rows), "cards": sum(r["item"]["quantity"] for r in rows),
            "value_by_source": value, "value": best, **costs,
            "listed_value": sum(sale.listed_base(r["item"]) for r in rows),
            "listed_stacks": sum(1 for r in rows if sale.status_of(r["item"]) == "listed"),
            "value_by_kind": {k: sum(r["value"] for r in rows if r["price_kind"] == k)
                              for k in {r["price_kind"] for r in rows if r["value"] is not None}},
            "unpriced": sum(1 for r in rows if r["value"] is None),
            "needs_price": sum(1 for r in rows if r["needs_price"]),
            "no_data": sum(1 for r in rows if r["value"] is None and not r["needs_price"]),
            "ref_raw_value": sum(r["ref_raw_value"] or 0 for r in rows),
            "estimated": sum(1 for r in rows if r["estimated"]),
            "prices": await price_freshness(get_db()),
            "sealed": await sealed_summary(get_db(), "selling"), **await kind_summaries("selling"),
            "own": {"stacks": len(own_rows), "cards": sum(r["item"]["quantity"] for r in own_rows),
                    "value": sum(r["value"] or 0 for r in own_rows), "unpriced": sum(1 for r in own_rows if r["value"] is None),
                    "sealed": await sealed_summary(get_db(), "own"), **await kind_summaries("own")}}


@router.post("/bulk-acquired")
async def bulk_acquired(body: BulkAcquiredIn):
    return await acquisition.bulk_apply(get_db(), body.ids, body.acquired.model_dump(mode="json", exclude_unset=True))


@router.patch("/{item_id}")
async def patch_item(item_id: str, body: CollectionPatch):
    db = get_db()
    oid = svc.oid(item_id)
    fields = body.model_dump(mode="json", exclude_unset=True)
    if "acquired" in fields and fields["acquired"] is None:
        raise HTTPException(422, "acquired cannot be null; send null fields to clear them")
    acq = fields.pop("acquired", None)
    unit_price = fields.pop("unit_price", None)
    if unit_price is not None:
        it = await _get(db, oid)
        card = await db.cards.find_one({"_id": it["card_id"]}, {"kind": 1, "tcg": 1})
        if not manual_priced(card):
            raise HTTPException(422, "unit_price is only for Others and non-Pokémon sealed products (Pokémon sealed is priced by the scraped sources)")
        await others_svc.set_price(db, it["card_id"], unit_price)
    before = None
    if fields.get("quantity") is not None:
        await reservation.guard_reserved(db, item_id, fields["quantity"])
        before = await db.collection_items.find_one({"_id": oid})
    if fields:
        fields["updated_at"] = datetime.now(timezone.utc)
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
    return svc._out(await _get(db, oid))


async def _get(db, oid):
    it = await db.collection_items.find_one({"_id": oid})
    if not it:
        raise HTTPException(404, "item not found")
    return it


@router.get("/{item_id}/history")
async def item_history(item_id: str):
    db = get_db()
    await _get(db, svc.oid(item_id))
    return await acquisition.history(db, item_id)


@router.put("/{item_id}/copies/{copy}/condition")
async def put_copy_condition(item_id: str, copy: int, body: CopyConditionIn):
    out = await svc.set_copy_condition(get_db(), item_id, copy, body.condition)
    valuation_cache.bump()
    return out


@router.post("/{item_id}/history/{edit_id}/restore")
async def restore_edit(item_id: str, edit_id: str):
    it = await acquisition.restore(get_db(), svc.oid(item_id), edit_id)
    if it is None:
        raise HTTPException(404, "item or edit not found")
    return svc._out(it)


@router.post("/bulk-remove")
async def bulk_remove(body: BulkRemoveIn):
    return await svc.remove_many(get_db(), body.ids, body.reason, body.note)


@router.post("/{item_id}/remove")
async def remove(item_id: str, body: RemoveIn):
    args = body.model_dump()
    args["copy"] = args.pop("copy_no")
    return await svc.remove(get_db(), item_id, **args)


@router.post("/{item_id}/move-to-deck")
async def move_to_deck(item_id: str, body: DeckMoveIn):
    """Move raw copies to the Deck cards inventory (out of collection value, P/L and sell flows)."""
    from app.services import deck_cards
    return await deck_cards.move_to_deck(get_db(), item_id, body.quantity)


@router.post("/{item_id}/open", status_code=201)
async def open_product(item_id: str, body: OpenIn):
    """Open units of a sealed stack; optional pulled cards are added as 'pulled' and linked to the opening."""
    out = await openings_svc.open_product(get_db(), item_id, body)
    for cid in {p["card_id"] for p in out["pulled"]}:
        spawn(price_new_tracked(cid))
    return out


@router.delete("/{item_id}", status_code=204)
async def delete_item(item_id: str):
    db = get_db()
    it = await db.collection_items.find_one({"_id": svc.oid(item_id)}, {"quantity": 1})
    if not it:
        raise HTTPException(404, "item not found")
    await svc.remove(db, item_id, quantity=it["quantity"])  # logged as 'removed', never silent
