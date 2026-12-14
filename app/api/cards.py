from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import ensure_idle, get_db, get_game, spawn
from app.db.models import CardFetchIn, MatchIn, SaleIn
from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.services.catalog import catalog_query as cq
from app.services.catalog import matching
from app.services.collection.collection import compare_card
from app.services.pricing.price_fetch import fetch_prices, fetch_status
from app.services.pricing.refresh import refresh_card_price

router = APIRouter(prefix="/api", tags=["cards"], dependencies=[Depends(get_game)])


@router.get("/cards")
async def search_cards(q: str | None = None, tcg: str | None = None, set: str | None = None,
                       type: str | None = None, rarity: str | None = None,
                       supertype: str | None = None, price_min: int | None = None,
                       price_max: int | None = None, has_price: bool | None = None, owned: bool = False, sort: str = "release", language: str | None = None,
                       page: int = Query(1, ge=1), page_size: int = Query(40, ge=1, le=100)):
    return await cq.search(get_db(), q=q, tcg=tcg, set=set, type=type, rarity=rarity, supertype=supertype, price_min=price_min,
                           price_max=price_max, has_price=has_price, owned=owned, sort=sort, language=language, page=page,
                           page_size=page_size)


@router.get("/cards/{card_id}")
async def card_detail(card_id: str, variant: str | None = None):
    out = await cq.detail(get_db(), card_id, variant)
    if out is None:
        raise HTTPException(404, "card not found")
    return out


@router.get("/cards/{card_id}/prices")
async def price_history(card_id: str, source: list[str] | None = Query(None), kind: str | None = None,
                        grade_key: str = "raw", days: int = Query(365, ge=1, le=3650), variant: str | None = None):
    return await cq.price_history(get_db(), card_id, source, kind, grade_key, days, variant)


@router.get("/cards/{card_id}/price-matrix")
async def price_matrix(card_id: str, variant: str | None = None):
    out = await cq.price_matrix(get_db(), card_id, variant)
    if out is None:
        raise HTTPException(404, "card not found")
    return out


@router.post("/cards/{card_id}/sales", status_code=201)
async def add_sale(card_id: str, s: SaleIn):
    if not await cq.add_manual_sale(get_db(), card_id, s):
        raise HTTPException(404, "card not found")
    return {"ok": True}


async def _require_card(card_id: str) -> dict:
    card = await cq.get_card(get_db(), card_id)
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
    from app.core.variants import BASE_PRINT, canonical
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
    return {"variants": await cq.variants_of(get_db(), card_id), "found": found}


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
    return await cq.list_sets(get_db(), tcg, with_stats, language)


@router.get("/filters")
async def filters(tcg: str | None = None):
    return await cq.filter_options(get_db(), tcg)
