import uuid
from datetime import datetime, timezone

import pytest
from motor.motor_asyncio import AsyncIOMotorClient

from app.config import settings
from app.db import mongo
from app.providers.catalog.pokemontcg import map_card

CARD = {"id": "base1-4", "name": "Charizard", "number": "4", "supertype": "Pokémon",
        "types": ["Fire"], "rarity": "Rare Holo", "set": {"id": "base1", "name": "Base", "printedTotal": 102},
        "tcgplayer": {"updatedAt": "2026/10/27", "prices": {"holofoil": {"low": 100.5, "mid": 200, "high": 400, "market": 250.1}}},
        "cardmarket": {"updatedAt": "2026/10/27", "prices": {"trendPrice": 180.0}}}


def make_card(set_id: str, num: str, priced: bool = True) -> dict:
    raw = {**CARD, "id": f"{set_id}-{num}", "number": num, "set": {"id": set_id, "name": set_id, "printedTotal": 10}}
    if not priced:
        raw = {**raw, "tcgplayer": {}, "cardmarket": {}}
    return map_card(raw)


# Heavy files (minutes, or a known hang): skipped by default (pytest.ini `-m "not slow"`), run with `scripts/test.sh full`.
SLOW_FILES = {"test_scan_accuracy.py", "test_ocr_tesseract.py"}


def pytest_collection_modifyitems(items):
    for it in items:
        if it.path.name in SLOW_FILES:
            it.add_marker(pytest.mark.slow)


class FakeCatalog:
    """Canned CatalogProvider; sets in `fail` raise like the flaky upstream."""

    def __init__(self, cards_by_set: dict[str, list[dict]], fail: set[str] = frozenset(),
                 totals: dict[str, int] | None = None):
        self.cards_by_set, self.fail, self.calls, self.totals = cards_by_set, set(fail), [], totals or {}

    async def list_sets(self):
        return [{"_id": f"pokemon:{s}", "tcg": "pokemon", "external_id": s, "name": s,
                 "release_date": None, "total": self.totals.get(s)} for s in self.cards_by_set]

    async def iter_cards(self, set_id=None, only=None):
        self.calls.append(set_id)
        if set_id in self.fail:
            raise RuntimeError("upstream 500")
        for c in self.cards_by_set[set_id]:
            yield c


@pytest.fixture(autouse=True)
def no_price_on_add(monkeypatch):
    """Adding to the collection / wishlist would fetch a price in the background: never in tests."""
    monkeypatch.setattr(settings, "price_on_add", False)


@pytest.fixture(autouse=True)
def mtg_off_unless_asked(monkeypatch):
    """The dev `.env` may set MTG_ENABLED=true; tests run with Pokémon only and turn Magic on themselves."""
    monkeypatch.setattr(settings, "mtg_enabled", False)


@pytest.fixture(autouse=True)
def no_valuation_cache(monkeypatch):
    """Tests write straight to mongo, so the in-memory valuation cache is off unless a test turns it on."""
    from app.services import valuation_cache
    monkeypatch.setattr(settings, "valuation_cache_ttl", 0)
    valuation_cache.bump()


@pytest.fixture(autouse=True)
def no_card_images(monkeypatch):
    """The scan art match downloads catalog images: never in tests (a test that wants images passes its own client)."""
    import httpx
    from app.services import artmatch

    def boom(request):
        raise httpx.ConnectError("no network in tests")
    monkeypatch.setattr(artmatch, "new_client", lambda: httpx.AsyncClient(transport=httpx.MockTransport(boom)))


@pytest.fixture
async def db():
    """Throwaway database on the compose mongo; global accessors point at it for the test."""
    client = AsyncIOMotorClient(settings.mongo_url, tz_aware=True, serverSelectionTimeoutMS=3000)
    old = mongo._client, mongo._db
    mongo._client, mongo._db = client, client[f"moc_test_{uuid.uuid4().hex[:8]}"]
    await mongo.init_indexes()
    # Today's FX cached up front so services never reach the network.
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    await mongo._db.fx_rates.insert_one({"date": today, "base": "USD", "quote": "EUR", "rate": 0.9})
    yield mongo._db
    await client.drop_database(mongo._db.name)
    client.close()
    mongo._client, mongo._db = old
