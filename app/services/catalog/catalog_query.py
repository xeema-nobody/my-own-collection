"""Card catalog queries behind `/api/cards`, `/api/sets`, `/api/filters` (Step 24F: moved out of the router).
Functions return plain dicts / None; the router maps "not found" to HTTP 404."""
from datetime import datetime, timedelta, timezone
from statistics import mean

from app.config import settings
from app.core.time import utcnow
from app.core.variants import effective_variants, row_variant_filter
from app.game import current
from app.services.catalog.search import build_query, exclude_sealed, find_page
from app.services.catalog.sets import language_filter, sets_with_stats
from app.services.collection.collection import _out
from app.services.pricing import valuation_cache
from app.services.pricing.fx import convert, rates_to_base
from app.services.pricing.price_matrix import build_matrix, value_of

HIDDEN_CARD_FIELDS = ("search_text", "name_norm", "number_sort")


def clean(d: dict | None) -> dict | None:
    """Card / set doc for the API: internal search fields dropped, `_id` -> `id`, variants resolved."""
    if d is None:
        return None
    d = {k: v for k, v in d.items() if k not in HIDDEN_CARD_FIELDS}
    d["id"] = d.pop("_id")
    v = effective_variants(d)        # catalog + found at price sources + static set patterns (core/variants.py)
    if v is not None or "variants" in d:
        d["variants"] = v or []
    return d


async def get_card(db, card_id: str, projection: dict | None = None) -> dict | None:
    return await db.cards.find_one({"_id": card_id}, projection)


async def search(db, *, q, tcg, set, type, rarity, supertype, price_min, price_max, has_price, owned, sort, language,
                 page, page_size) -> dict:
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


async def detail(db, card_id: str, variant: str | None) -> dict | None:
    """`variant`: the print selected on the card page; `sales` / `sales_stats` are then that print's (base print: no variant)."""
    c = await get_card(db, card_id, {"raw": 0})
    if not c:
        return None
    stacks = [_out(i) async for i in db.collection_items.find({"card_id": card_id})]
    shown = clean(c)
    if variant is None and len(shown.get("variants") or []) > 1:
        variant = shown["variants"][0]       # several prints: the sold list is the base print's unless another one is asked for
    vf = row_variant_filter(variant)
    sales = [{**{k: v for k, v in s.items() if k != "_id"}, "id": str(s["_id"])}
             async for s in db.sales.find({"card_id": card_id, **({"variant": vf} if vf else {})}).sort("sold_at", -1).limit(50)]
    return {**shown, "owned": stacks, "sales": sales, "sales_stats": await sales_stats(db, card_id, vf=vf)}


async def sales_stats(db, card_id: str, last: int = 10, days: int = 90, vf: dict | None = None) -> list[dict]:
    since = utcnow() - timedelta(days=days)
    groups: dict = {}
    async for s in db.sales.find({"card_id": card_id, "sold_at": {"$gte": since}, **({"variant": vf} if vf else {})}).sort("sold_at", -1):
        groups.setdefault((s["source"], s["grade_key"], s["currency"]), []).append(s["price"])
    return [{"source": k[0], "grade_key": k[1], "currency": k[2], "count": len(v[:last]),
             "min": min(v[:last]), "max": max(v[:last]), "avg": round(mean(v[:last]))}
            for k, v in groups.items()]


async def price_history(db, card_id: str, source: list[str] | None, kind: str | None, grade_key: str, days: int,
                        variant: str | None) -> list[dict]:
    """Observation log, oldest first; one point per (series, observed_on). `market_base` = EUR-style
    base-currency cents (today's FX) so series in different currencies share one axis."""
    since = (utcnow() - timedelta(days=days)).strftime("%Y-%m-%d")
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


async def price_matrix(db, card_id: str, variant: str | None) -> dict | None:
    card = await get_card(db, card_id, {"variants": 1})
    if not card:
        return None
    vf = row_variant_filter(variant)
    rows = [p async for p in db.prices.find({"card_id": card_id, **({"variant": vf} if vf else {})})]
    rates = await rates_to_base(db, {p["currency"] for p in rows})
    return {**build_matrix(card, rows, rates), "base_currency": settings.base_currency}


async def add_manual_sale(db, card_id: str, sale) -> bool:
    """False when the card does not exist."""
    if not await get_card(db, card_id, {"_id": 1}):
        return False
    doc = sale.model_dump()
    doc["sold_at"] = datetime.combine(sale.sold_at, datetime.min.time(), tzinfo=timezone.utc)
    await db.sales.insert_one({**doc, "card_id": card_id, "kind": "sold", "created_by": "manual"})
    valuation_cache.bump()
    return True


async def variants_of(db, card_id: str) -> list:
    return clean(await get_card(db, card_id))["variants"]


async def list_sets(db, tcg: str | None, with_stats: bool, language: str | None) -> list[dict]:
    """English sets by default; `language=ja` Japanese only, `language=all` both (Search set filter)."""
    tcg = tcg or current()
    if with_stats:
        return [clean(s) for s in await sets_with_stats(db, tcg, language)]
    flt = {**language_filter(language), **({"tcg": tcg} if tcg else {})}
    return [clean(s) async for s in db.sets.find(flt).sort("release_date", -1)]


async def filter_options(db, tcg: str | None) -> dict:
    tcg = tcg or current()
    f = {"tcg": tcg}
    return {
        "types": sorted(await db.cards.distinct("types", f)),
        "rarities": sorted(r for r in await db.cards.distinct("rarity", f) if r),
        "supertypes": sorted(s for s in await db.cards.distinct("supertype", f) if s),
        "tcgs": sorted(await db.cards.distinct("tcg")),
        "languages": sorted(await db.cards.distinct("language", f)),
    }


async def cards_per_set(db, tcg: str) -> dict:
    """Imported card count per catalog set id (`set.id`) of a game."""
    return {r["_id"]: r["n"] async for r in db.cards.aggregate(
        [{"$match": {"tcg": tcg}}, {"$group": {"_id": "$set.id", "n": {"$sum": 1}}}])}
