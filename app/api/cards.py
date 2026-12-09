from datetime import datetime, timedelta, timezone
from app.services.variants import row_variant_filter
from statistics import mean

from fastapi import Depends, APIRouter, HTTPException, Query

from app.services import valuation_cache
from app.game import current
from app.api.deps import get_game, clean, ensure_idle, get_db, spawn
from app.config import settings
from app.db.models import CardFetchIn, MatchIn, SaleIn
from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.services import matching
from app.services.collection import _out, compare_card
from app.services.price_fetch import fetch_prices, fetch_status
from app.services.refresh import refresh_card_price
from app.services.fx import convert, rates_to_base
from app.services.price_matrix import build_matrix, value_of
from app.services.search import build_query, exclude_sealed, find_page
from app.services.sets import language_filter, sets_with_stats

router = APIRouter(prefix="/api", tags=["cards"], dependencies=[Depends(get_game)])


@router.get("/cards")
async def search_cards(q: str | None = None, tcg: str | None = None, set: str | None = None,
                       type: str | None = None, rarity: str | None = None,
                       supertype: str | None = None, price_min: int | None = None,
                       price_max: int | None = None, has_price: bool | None = None, owned: bool = False, sort: str = "release", language: str | None = None,
                       page: int = Query(1, ge=1), page_size: int = Query(40, ge=1, le=100)):
    db = get_db()
    tcg = tcg or current()
    owned_ids = await db.collection_items.distinct("card_id") if owned else None
    flt = exclude_sealed(build_query(q, tcg, set, type, rarity, supertype, price_min, price_max, has_price, owned_ids, language))
    total = await db.cards.count_documents(flt)
    cards = [clean(c) for c in await find_page(db, flt, sort, (page - 1) * page_size, page_size)]
    qty = {r["_id"]: r["n"] async for r in db.collection_items.aggregate([
        {"$match": {"card_id": {"$in": [c["id"] for c in cards]}}},
        {"$group": {"_id": "$card_id", "n": {"$sum": "$quantity"}}}])}
    wished = {*await db.wishlist.distinct("card_id", {"card_id": {"$in": [c["id"] for c in cards]}})}  # `set` is the filter param
    for c in cards:
        c["owned_qty"] = qty.get(c["id"], 0)
        c["wished"] = c["id"] in wished
    return {"total": total, "page": page, "page_size": page_size, "items": cards}


@router.get("/cards/{card_id}")
async def card_detail(card_id: str, variant: str | None = None):
    """`variant`: the print selected on the card page; `sales` / `sales_stats` are then that print's (base print: no variant)."""
    db = get_db()
    c = await db.cards.find_one({"_id": card_id}, {"raw": 0})
    if not c:
        raise HTTPException(404, "card not found")
    stacks = [_out(i) async for i in db.collection_items.find({"card_id": card_id})]
    shown = clean(c)
    if variant is None and len(shown.get("variants") or []) > 1:
        variant = shown["variants"][0]       # several prints: the sold list is the base print's unless another one is asked for
    vf = row_variant_filter(variant)
    sales = [{**{k: v for k, v in s.items() if k != "_id"}, "id": str(s["_id"])}
             async for s in db.sales.find({"card_id": card_id, **({"variant": vf} if vf else {})}).sort("sold_at", -1).limit(50)]
    return {**shown, "owned": stacks, "sales": sales, "sales_stats": await _sales_stats(card_id, vf=vf)}


async def _sales_stats(card_id: str, last: int = 10, days: int = 90, vf: dict | None = None) -> list[dict]:
    db = get_db()
    since = datetime.now(timezone.utc) - timedelta(days=days)
    groups: dict = {}
    async for s in db.sales.find({"card_id": card_id, "sold_at": {"$gte": since}, **({"variant": vf} if vf else {})}).sort("sold_at", -1):
        groups.setdefault((s["source"], s["grade_key"], s["currency"]), []).append(s["price"])
    return [{"source": k[0], "grade_key": k[1], "currency": k[2], "count": len(v[:last]),
             "min": min(v[:last]), "max": max(v[:last]), "avg": round(mean(v[:last]))}
            for k, v in groups.items()]


@router.get("/cards/{card_id}/prices")
async def price_history(card_id: str, source: list[str] | None = Query(None), kind: str | None = None,
                        grade_key: str = "raw", days: int = Query(365, ge=1, le=3650), variant: str | None = None):
    """Observation log, oldest first; one point per (series, observed_on). `market_base` = EUR-style
    base-currency cents (today's FX) so series in different currencies share one axis."""
    db = get_db()
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    flt: dict = {"card_id": card_id, "grade_key": grade_key, "observed_on": {"$gte": since}}
    if source:
        flt["source"] = {"$in": source}
    if kind:
        flt["kind"] = kind
    if (vf := row_variant_filter(variant)):
        flt["variant"] = vf
    rows = [p async for p in db.prices.find(flt).sort("observed_on", 1)]
    rates = await rates_to_base(db, {p["currency"] for p in rows})
    return [{**{k: v for k, v in p.items() if k != "_id"}, "base_currency": settings.base_currency,
             "market_base": convert(value_of(p), p["currency"], rates)} for p in rows]


@router.get("/cards/{card_id}/price-matrix")
async def price_matrix(card_id: str, variant: str | None = None):
    db = get_db()
    card = await db.cards.find_one({"_id": card_id}, {"variants": 1})
    if not card:
        raise HTTPException(404, "card not found")
    vf = row_variant_filter(variant)
    rows = [p async for p in db.prices.find({"card_id": card_id, **({"variant": vf} if vf else {})})]
    rates = await rates_to_base(db, {p["currency"] for p in rows})
    return {**build_matrix(card, rows, rates), "base_currency": settings.base_currency}


@router.post("/cards/{card_id}/sales", status_code=201)
async def add_sale(card_id: str, s: SaleIn):
    db = get_db()
    if not await db.cards.find_one({"_id": card_id}, {"_id": 1}):
        raise HTTPException(404, "card not found")
    doc = s.model_dump()
    doc["sold_at"] = datetime.combine(s.sold_at, datetime.min.time(), tzinfo=timezone.utc)
    await db.sales.insert_one({**doc, "card_id": card_id, "kind": "sold", "created_by": "manual"})
    valuation_cache.bump()
    return {"ok": True}


async def _require_card(card_id: str) -> dict:
    card = await get_db().cards.find_one({"_id": card_id})
    if not card:
        raise HTTPException(404, "card not found")
    return card


@router.post("/cards/{card_id}/refresh-price")
async def refresh_one_card_price(card_id: str):
    """"Fetch price" for one card (tracked or not): a single catalog-API fetch, a user action.
    Prices of untracked cards are otherwise never stored (price scope)."""
    try:
        return await refresh_card_price(get_db(), card_id)
    except LookupError:
        raise HTTPException(404, "card not found") from None
    except Exception as e:  # noqa: BLE001 - upstream catalog API down
        raise HTTPException(502, f"catalog price fetch failed: {e}") from None


@router.post("/cards/{card_id}/fetch-prices", status_code=202)
async def fetch_card_prices(card_id: str, body: CardFetchIn | None = None):
    """Scraped price fetch for one card (same `price_fetch` job as the admin endpoint)."""
    body = body or CardFetchIn()
    await _require_card(card_id)
    await ensure_idle("price_fetch")
    try:
        await FetcherClient().status()
    except FetcherUnavailable as e:
        raise HTTPException(503, str(e)) from None
    from app.services.variants import BASE_PRINT, canonical
    var = canonical(body.variant)
    var = var if var and var not in BASE_PRINT else None
    # a picked print is fetched even when the base print is fresh (the cache is per card + source)
    spawn(fetch_prices([card_id], body.sources, body.force or bool(var), all_variants=var is None, variant=var))
    return {"started": True, "cards": 1}


@router.post("/cards/{card_id}/find-variants")
async def find_variants(card_id: str):
    """One PriceCharting search page: which Reverse / Poké Ball / Master Ball prints exist for this card (Step 16B)."""
    from app.providers.price.pricecharting import discover_variants
    card = await _require_card(card_id)
    try:
        found = await discover_variants(card, FetcherClient())
    except FetcherUnavailable as e:
        raise HTTPException(503, str(e)) from None
    if found is None:
        raise HTTPException(502, "PriceCharting search page could not be read")
    await matching.record_variants(get_db(), card_id, "pricecharting", found)
    return {"variants": clean(await get_db().cards.find_one({"_id": card_id}))["variants"], "found": found}


@router.get("/cards/{card_id}/fetch-status")
async def card_fetch_status(card_id: str, variant: str | None = None):
    """Last scraped-fetch outcome per scraped source (null = never fetched); `variant` = the outcome of fetching that print."""
    await _require_card(card_id)
    return await fetch_status(get_db(), card_id, variant)


@router.get("/cards/{card_id}/compare")
async def card_compare(card_id: str, company: str | None = None, grade: float | None = None,
                       variant: str | None = None):
    """Every source's price for one copy (raw, or `company`+`grade`), owned or not."""
    await _require_card(card_id)
    grading = {"company": company, "grade": grade} if company and grade is not None else None
    return await compare_card(get_db(), card_id, grading, variant)


@router.get("/cards/{card_id}/match")
async def card_matches(card_id: str):
    """Confirmed product URL and pending candidates per matchable source."""
    await _require_card(card_id)
    return await matching.get_matches(get_db(), card_id)


@router.post("/cards/{card_id}/match/{source}")
async def confirm_match(card_id: str, source: str, body: MatchIn):
    await _require_card(card_id)
    try:
        return await matching.confirm(get_db(), card_id, source, body.url)
    except matching.InvalidMatch as e:
        raise HTTPException(422, str(e)) from None


@router.delete("/cards/{card_id}/match/{source}", status_code=204)
async def clear_match(card_id: str, source: str):
    await _require_card(card_id)
    try:
        await matching.clear(get_db(), card_id, source)
    except matching.InvalidMatch as e:
        raise HTTPException(422, str(e)) from None


@router.get("/sets")
async def sets(tcg: str | None = None, with_stats: bool = False, language: str | None = None):
    """English sets by default; `language=ja` Japanese only, `language=all` both (Search set filter)."""
    tcg = tcg or current()
    if with_stats:
        return [clean(s) for s in await sets_with_stats(get_db(), tcg, language)]
    flt = {**language_filter(language), **({"tcg": tcg} if tcg else {})}
    return [clean(s) async for s in get_db().sets.find(flt).sort("release_date", -1)]


@router.get("/filters")
async def filters(tcg: str | None = None):
    db = get_db()
    tcg = tcg or current()
    f = {"tcg": tcg}
    return {
        "types": sorted(await db.cards.distinct("types", f)),
        "rarities": sorted(r for r in await db.cards.distinct("rarity", f) if r),
        "supertypes": sorted(s for s in await db.cards.distinct("supertype", f) if s),
        "tcgs": sorted(await db.cards.distinct("tcg")),
        "languages": sorted(await db.cards.distinct("language", f)),
    }
