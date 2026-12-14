"""Step 10C: "in own collection" check on selling rows and deck cards (any copy, any grader / grade, own deck cards too)."""
import httpx
import pytest

from app.main import app
from app.services.collection import owned
from app.services.pricing.pricing import get_rates, store_card_prices
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def card(db, n="1", set_id="a"):
    cid = f"pokemon:{set_id}-{n}"
    if not await db.cards.find_one({"_id": cid}):
        doc = make_card(set_id, n)
        await db.cards.insert_one(doc)
        await store_card_prices(db, doc, await get_rates(db))
    return cid


async def add(client, db, n="1", qty=1, ownership="selling", place_id=None, grading=None, condition="NM"):
    body = {"card_id": await card(db, n), "quantity": qty, "ownership": ownership, **({} if grading else {"condition": condition})}
    if place_id:
        body["place_id"] = place_id
    if grading:
        body["grading"] = grading
    r = await client.post("/api/collection", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def add_deck(client, db, n="1", qty=1, ownership="selling", place_id=None):
    body = {"card_id": await card(db, n), "quantity": qty, "ownership": ownership}
    if place_id:
        body["place_id"] = place_id
    r = await client.post("/api/scan/add-deck", json=body)
    assert r.status_code == 201, r.text
    return r.json()["stack"]


async def place(client, name):
    r = await client.post("/api/places", json={"name": name, "type": "box"})
    return r.json()


def test_where_pure():
    idx = {"copies": 3, "rows": [
        {"source": "collection", "id": "1", "quantity": 2, "grader": "PSA", "grade": "10", "placements": [{"place_id": "p", "quantity": 1}]},
        {"source": "deck", "id": "2", "quantity": 1, "grader": None, "grade": None, "placements": []}]}
    w = owned.where(idx, {"p": "Box A"})
    assert w[0]["places"] == [{"place_id": "p", "path": "Box A", "quantity": 1}] and w[0]["unplaced"] == 1 and w[0]["grader"] == "PSA"
    assert w[1]["source"] == "deck" and w[1]["unplaced"] == 1 and w[1]["places"] == []


async def test_index_counts_own_only_and_any_grade(client, db):
    await add(client, db, "1", ownership="selling")
    await add(client, db, "2", ownership="own", qty=2)
    await add(client, db, "3", ownership="own", grading={"company": "PSA", "grade": "9", "cert_number": "123"})
    await add_deck(client, db, "4", ownership="own")
    await add_deck(client, db, "5", ownership="selling")
    idx = await owned.own_index(db)
    assert set(idx) == {"pokemon:a-2", "pokemon:a-3", "pokemon:a-4"}
    assert idx["pokemon:a-2"]["copies"] == 2
    assert idx["pokemon:a-3"]["rows"][0]["grader"] == "PSA" and idx["pokemon:a-3"]["rows"][0]["grade"] == "9"
    assert idx["pokemon:a-4"]["rows"][0]["source"] == "deck"


async def test_list_rows_carry_own_and_where(client, db):
    box = await place(client, "Binder 1")
    await add(client, db, "1", ownership="own", qty=2, place_id=box["id"])
    await add(client, db, "1", ownership="selling", condition="LP")
    await add(client, db, "2", ownership="selling")
    r = await client.get("/api/collection", params={"ownership": "selling"})
    by = {i["card_id"]: i for i in r.json()["items"]}
    o = by["pokemon:a-1"]["own"]
    assert o["copies"] == 2 and o["where"][0]["places"][0]["path"] == "Binder 1"
    assert by["pokemon:a-2"]["own"] is None


async def test_in_own_filter_collection(client, db):
    await add(client, db, "1", ownership="own")
    await add(client, db, "1", ownership="selling", condition="LP")
    await add(client, db, "2", ownership="selling")
    yes = (await client.get("/api/collection", params={"ownership": "selling", "in_own": "yes"})).json()
    no = (await client.get("/api/collection", params={"ownership": "selling", "in_own": "no"})).json()
    assert [i["card_id"] for i in yes["items"]] == ["pokemon:a-1"]
    assert [i["card_id"] for i in no["items"]] == ["pokemon:a-2"]
    both = (await client.get("/api/collection", params={"ownership": "all", "in_own": "yes"})).json()
    assert {i["ownership"] for i in both["items"]} == {"own", "selling"}   # own rows count as in own


async def test_deck_cards_in_own(client, db):
    box = await place(client, "Deck box")
    await add(client, db, "1", ownership="own", place_id=box["id"])
    await add_deck(client, db, "1", ownership="selling")
    await add_deck(client, db, "2", ownership="selling")
    await add_deck(client, db, "3", ownership="own")
    rows = (await client.get("/api/deck-cards", params={"ownership": "selling"})).json()["items"]
    by = {i["card_id"]: i for i in rows}
    assert by["pokemon:a-1"]["own"]["where"][0]["places"][0]["path"] == "Deck box"
    assert by["pokemon:a-2"]["own"] is None
    no = (await client.get("/api/deck-cards", params={"ownership": "selling", "in_own": "no"})).json()
    assert [i["card_id"] for i in no["items"]] == ["pokemon:a-2"]
    yes = (await client.get("/api/deck-cards", params={"ownership": "selling", "in_own": "yes"})).json()
    assert [i["card_id"] for i in yes["items"]] == ["pokemon:a-1"]


async def test_in_own_rejects_bad_value(client, db):
    assert (await client.get("/api/collection", params={"in_own": "maybe"})).status_code == 422
