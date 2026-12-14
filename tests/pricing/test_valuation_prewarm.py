"""Prewarm the valuation cache (Step 17H): after a restart and after a price / catalog job, never fatal."""
from datetime import datetime

import pytest

from app.config import settings
from app.services.collection import collection as coll
from app.services.pricing import valuation_cache
from app.services.pricing.pricing import get_rates, store_card_prices
from app.services.system import jobs
from tests.conftest import make_card


@pytest.fixture
async def cached(db, monkeypatch):
    monkeypatch.setattr(settings, "valuation_cache_ttl", 60)
    valuation_cache.bump()
    card = make_card("a", "1")
    await db.cards.insert_one(card)
    await store_card_prices(db, card, await get_rates(db))
    await db.collection_items.insert_one({"card_id": card["_id"], "game": "pokemon", "language": "en", "condition": "NM", "quantity": 1,
                                          "created_at": datetime.now(), "updated_at": datetime.now()})
    yield db
    valuation_cache.bump()


async def test_prewarm_makes_the_first_read_a_cache_hit(cached):
    assert await valuation_cache.prewarm(cached) is True
    await cached.collection_items.delete_many({})          # bypasses the hooks: only a cached read still sees the stack
    assert len(await coll.valuate(cached)) == 1


async def test_fresh_prewarm_drops_rows_first(cached):
    await coll.valuate(cached)
    await cached.collection_items.delete_many({})
    await valuation_cache.prewarm(cached, fresh=True)
    assert await coll.valuate(cached) == []


async def test_failing_prewarm_is_swallowed(cached, monkeypatch):
    async def boom(db):
        raise RuntimeError("mongo down")
    monkeypatch.setattr(coll, "_valuate_all", boom)
    assert await valuation_cache.prewarm(cached) is False   # no exception
    task = valuation_cache.prewarm_soon(cached)
    assert task is not None and await task is False


async def test_prewarm_is_off_with_the_cache(db):
    assert settings.valuation_cache_ttl == 0
    assert await valuation_cache.prewarm(db) is False
    assert valuation_cache.prewarm_soon(db) is None


@pytest.mark.parametrize("type_,status,expected", [("price_fetch", "ok", 1), ("price_refresh", "partial", 1), ("daily_update", "ok", 1),
                                                    ("price_fetch", "error", 0), ("pop_fetch", "ok", 0)])
async def test_job_end_prewarms_for_value_jobs_only(cached, monkeypatch, type_, status, expected):
    calls = []
    monkeypatch.setattr(valuation_cache, "prewarm_soon", lambda db, fresh=False: calls.append(fresh))
    job = await jobs.start(cached, type_)
    await jobs.finish(cached, job, status)
    assert calls == ([True] * expected)
