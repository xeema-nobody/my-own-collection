"""Step 23G: Trade > Overview numbers with the ledger: linked / unlinked received, opened box is not 'unrecovered' (F2)."""
import httpx
import pytest

from app.main import app
from tests.collection.test_ledger import PIKA, sell, stack_id, worked
from tests.collection.test_openings import PULL


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def report(client, **p):
    return (await client.get("/api/trade/report", params=p)).json()


async def test_worked_example_overview_numbers(db, client):
    await worked(db, client)
    await sell(client, await stack_id(db, PULL), 7000, fees=700, shipping=300)
    await sell(client, await stack_id(db, PIKA), 800)
    r = await report(client)
    assert (r["spent"], r["received"], r["net_cash"]) == (17600, 6800, -10800)
    assert r["received_linked"] == 6800 and r["received_unlinked"] == 0
    assert r["unrecovered"] == 0                       # F2: the opened box is no longer lost money
    assert r["opened_cost"] == 8800 and r["owned_at_cost"] == 8800


async def test_sale_without_any_record_is_unlinked(db, client):
    await worked(db, client)
    await sell(client, await stack_id(db, PULL), 7000, fees=700, shipping=300)
    await db.cards.insert_one({**(await db.cards.find_one({"_id": PULL})), "_id": "pokemon:x-1"})
    r = await client.post("/api/collection", json={"card_id": "pokemon:x-1", "quantity": 1, "condition": "NM", "ownership": "selling"})
    await sell(client, r.json()["id"], 1000)
    rep = await report(client)
    assert (rep["received"], rep["received_linked"], rep["received_unlinked"]) == (7000, 6000, 1000)


async def test_bought_then_sold_item_is_linked_by_its_cost(db, client):
    await db.cards.insert_one({**make_c(), "_id": "pokemon:x-2"})
    r = await client.post("/api/collection", json={"card_id": "pokemon:x-2", "quantity": 1, "condition": "NM", "ownership": "selling",
                                                   "acquired": {"type": "purchased", "price": 300, "currency": "EUR"}})
    await sell(client, r.json()["id"], 900)
    rep = await report(client)
    assert (rep["received_linked"], rep["received_unlinked"], rep["spent"]) == (900, 0, 300)


async def test_pulls_given_away_make_the_box_unrecovered(db, client):
    await worked(db, client)
    for c in (PULL, PIKA):
        await client.post(f"/api/collection/{await stack_id(db, c)}/remove", json={"quantity": 1, "reason": "gifted"})
    rep = await report(client)
    assert rep["unrecovered"] == 8800


async def test_a_gifted_bought_card_is_unrecovered(db, client):
    await db.cards.insert_one({**make_c(), "_id": "pokemon:x-3"})
    r = await client.post("/api/collection", json={"card_id": "pokemon:x-3", "quantity": 1, "condition": "NM", "ownership": "selling",
                                                   "acquired": {"type": "purchased", "price": 300, "currency": "EUR"}})
    await client.post(f"/api/collection/{r.json()['id']}/remove", json={"quantity": 1, "reason": "gifted"})
    assert (await report(client))["unrecovered"] == 300


def make_c():
    from tests.conftest import make_card
    return make_card("x", "1")
