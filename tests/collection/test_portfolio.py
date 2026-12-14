"""Step 23F: portfolio groups (each copy once, reserved deck cards not doubled) and value by origin."""
import httpx
import pytest

from app.main import app
from app.services.pricing.pricing import store_scraped_points
from tests.collection.test_ledger import PIKA, stack_id, worked
from tests.collection.test_openings import PULL
from tests.conftest import make_card
from tests.system.test_alerts import day, pt


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def grp(p, key):
    return next(g for g in p["groups"] if g["key"] == key)


async def test_groups_add_up_and_split_by_side(db, client):
    await worked(db, client)                      # sealed box x1 left, Charizard 60.00 + Pikachu 5.00 selling
    await client.post("/api/collection/move-ownership", json={"moves": [{"id": await stack_id(db, PIKA)}], "to": "own"})
    p = (await client.get("/api/trade/portfolio")).json()
    assert grp(p, "selling")["value"] == 6000 and grp(p, "own")["value"] == 500
    assert grp(p, "sealed")["copies"] == 1
    assert p["total"]["value"] == sum(g["value"] for g in p["groups"]) and p["total"]["copies"] == sum(g["copies"] for g in p["groups"])
    assert p["by_origin"]["opening"] == 6500 and p["by_origin"]["unpriced"]["opening"] == 0


async def test_reserved_deck_card_counts_once_in_decks(db, client):
    await worked(db, client)
    cz = await stack_id(db, PULL)
    await client.post(f"/api/collection/{cz}/move-to-deck", json={"quantity": 1})
    dc = await db.deck_cards.find_one({})
    await db.decks.insert_one({"game": "pokemon", "name": "D", "cards": [{"stack_id": str(dc["_id"]), "quantity": 1}]})   # reserved by a deck
    p = (await client.get("/api/trade/portfolio")).json()
    assert grp(p, "decks")["copies"] == 1 and grp(p, "decks")["value"] == 6000
    assert grp(p, "selling")["value"] == 500 and p["by_origin"]["opening"] == 6500      # the deck copy keeps its origin value


async def test_unpriced_and_missing_cost_are_counted_not_zero(db, client):
    await db.cards.insert_one(make_card("a", "9", priced=False))
    await client.post("/api/collection", json={"card_id": "pokemon:a-9", "quantity": 2, "condition": "NM", "ownership": "own"})
    p = (await client.get("/api/trade/portfolio")).json()
    g = grp(p, "own")
    assert (g["copies"], g["value"], g["unpriced"], g["cost_missing"], g["cost"]) == (2, 0, 2, 2, 0)
    assert p["by_origin"]["unlinked"] == 0 and p["by_origin"]["unpriced"]["unlinked"] == 2


async def test_bought_copies_are_item_value(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await store_scraped_points(db, "pokemon:a-1", [pt(1111)], day())
    await client.post("/api/collection", json={"card_id": "pokemon:a-1", "quantity": 1, "condition": "NM", "ownership": "own",
                                               "acquired": {"type": "purchased", "price": 400, "currency": "EUR"}})
    p = (await client.get("/api/trade/portfolio")).json()
    assert p["by_origin"]["item"] == grp(p, "own")["value"] > 0 and grp(p, "own")["cost"] == 400
