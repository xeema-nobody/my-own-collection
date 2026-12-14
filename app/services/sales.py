"""Scraped sold listings + chart history seed.

`sales` rows are individual completed sales, deduped on (card_id, source, listing_id); manual
sales have no listing_id and are exempt from the unique index (partial). Chart seed rows are
`prices` observations flagged `seed: True` so they never shadow or overwrite a real observation.
"""
from datetime import date, datetime, timezone

from pymongo import UpdateOne

from app.services import valuation_cache
from app.providers.price.base import Sale


def _utc(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


async def store_sales(db, card_id: str, sales: list[Sale]) -> int:
    """Upsert scraped sales; returns the number of new rows."""
    if not sales:
        return 0
    now = datetime.now(timezone.utc)
    ops = [UpdateOne(
        {"card_id": card_id, "source": s.source, "listing_id": s.listing_id},
        {"$set": {"variant": s.variant, "grade_key": s.grade_key, "price": s.price, "currency": s.currency,
                  "title": s.title, "sold_at": _utc(s.sold_on), "kind": "sold", "created_by": "scraper"},
         # Step 24D: no timestamp in $set, so a re-scrape of an unchanged sale is a no-op write (nothing reads fetched_at back)
         "$setOnInsert": {"first_seen": now, "fetched_at": now}}, upsert=True) for s in sales]
    res = await db.sales.bulk_write(ops, ordered=False)
    valuation_cache.bump()
    return res.upserted_count


async def store_chart_seed(db, card_id: str, source: str, chart: list[tuple[date, int]],
                           currency: str = "USD") -> int:
    """Seed raw market history from a site chart; returns the number of new observations.

    `$setOnInsert` only: a day that already has an observation (real or seed) is left alone.
    Does not touch `latest_price` / `price_base`."""
    if not chart:
        return 0
    now = datetime.now(timezone.utc)
    ops = [UpdateOne(
        {"card_id": card_id, "variant": None, "source": source, "kind": "market", "grade_key": "raw",
         "observed_on": d.isoformat()},
        {"$setOnInsert": {"market": cents, "currency": currency, "as_of": _utc(d), "seed": True,
                          "fetched_at": now}}, upsert=True) for d, cents in chart]
    res = await db.prices.bulk_write(ops, ordered=False)
    return res.upserted_count  # history only: latest_price is untouched, no cache bump needed


OFFICIAL_SOURCES_NOT = ("pricecharting",)   # every other source id is a grader's own report


async def store_grade_pop(db, card_id: str, pop: dict[str, dict[str, int]], source: str = "pricecharting",
                          at: datetime | None = None, url: str | None = None,
                          top: dict[str, dict] | None = None) -> bool:
    """Population per grader onto the card: counts in `grade_pop.<COMPANY>` (plain 10 only), provenance in
    `grade_pop_meta.<COMPANY> = {source, at, url?, top?}` (Step 15B). Merged per grader. A grader whose stored source is
    official (anything but pricecharting) is never overwritten by pricecharting data; an official report replaces anything.
    Idempotent; empty `pop` or nothing writable = no write. `top` = `{company: {pristine, perfect, black}}` for tooltips."""
    if not pop:
        return False
    at = at or datetime.now(timezone.utc)
    if source in OFFICIAL_SOURCES_NOT:
        card = await db.cards.find_one({"_id": card_id}, {"grade_pop_meta": 1}) or {}
        locked = {c for c, m in (card.get("grade_pop_meta") or {}).items() if m.get("source") not in OFFICIAL_SOURCES_NOT}
        pop = {c: n for c, n in pop.items() if c not in locked}
        if not pop:
            return False
    sets: dict = {}
    for company, counts in pop.items():
        sets[f"grade_pop.{company}"] = counts
        meta = {"source": source, "at": at}
        if url:
            meta["url"] = url
        if top and top.get(company):
            meta["top"] = top[company]
        sets[f"grade_pop_meta.{company}"] = meta
    res = await db.cards.update_one({"_id": card_id}, {"$set": sets})
    if res.matched_count:
        valuation_cache.bump()   # the cache holds card docs; the grading projection reads grade_pop from them
    return bool(res.matched_count)
