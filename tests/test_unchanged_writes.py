"""Step 24D: re-running a scrape / refresh with identical data writes nothing (no `fetched_at` churn), changed data still updates."""
import asyncio
from datetime import date

from app.providers.price.base import Sale
from app.services.pricing.pricing import store_scraped_points
from app.services.pricing.sales import store_sales

CID = "x-1"


def sale(price=1500, lid="L1"):
    return Sale(source="ebay", listing_id=lid, grade_key="raw", price=price, currency="USD", sold_on=date(2026, 12, 1), title="t")


def pt(market=1000):
    return {"source": "pricecharting", "kind": "market", "grade_key": "raw", "variant": None, "currency": "USD", "as_of": None,
            "market": market, "low": None, "avg": None, "median": None, "high": None, "sample_size": None, "url": None}


async def test_same_sales_twice_does_not_touch_the_rows(db):
    assert await store_sales(db, CID, [sale()]) == 1
    first = await db.sales.find_one({"card_id": CID})
    await asyncio.sleep(0.01)
    assert await store_sales(db, CID, [sale()]) == 0
    second = await db.sales.find_one({"card_id": CID})
    assert second == first and await db.sales.count_documents({}) == 1


async def test_changed_sale_is_updated(db):
    await store_sales(db, CID, [sale(1500)])
    await store_sales(db, CID, [sale(1700)])
    assert (await db.sales.find_one({"card_id": CID}))["price"] == 1700


async def test_same_price_point_twice_does_not_touch_the_row(db):
    await db.cards.insert_one({"_id": CID})
    await store_scraped_points(db, CID, [pt()], "2026-12-01")
    first = await db.prices.find_one({"card_id": CID})
    await asyncio.sleep(0.01)
    await store_scraped_points(db, CID, [pt()], "2026-12-01")
    assert await db.prices.find_one({"card_id": CID}) == first
    await store_scraped_points(db, CID, [pt(1200)], "2026-12-01")
    assert (await db.prices.find_one({"card_id": CID}))["market"] == 1200
