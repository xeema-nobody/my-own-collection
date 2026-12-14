"""Step 9e: MTG sealed products have no scraped or Scryfall price, so the user types one per unit (manual_price on the
catalog entry, like Others). Pokémon sealed keeps its scraped prices."""
from datetime import datetime, timezone

import httpx
import pytest

from app.config import settings
from app.db.models import SealedIn
from app.game import use_game
from app.main import app
from app.services.collection import collection as coll
from app.services.collection import sealed
from tests.collection.test_sealed import BOX, seed_set

MTG = {"X-Moc-Game": "mtg"}
MSET = {"_id": "mtg:woe", "tcg": "mtg", "external_id": "woe", "name": "Wilds of Eldraine", "series": None,
        "release_date": datetime(2023, 9, 8, tzinfo=timezone.utc), "logo_url": None, "ptcgo_code": None}
MBOX = dict(set_id="woe", type="booster_box")


@pytest.fixture(autouse=True)
def mtg_on(monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def mtg_box(db, **kw):
    await db.sets.insert_one(dict(MSET))
    with use_game("mtg"):
        return await sealed.add(db, SealedIn(**MBOX, **kw))


async def test_mtg_sealed_is_unpriced_until_the_user_types_a_price(db, client):
    s = await mtg_box(db, quantity=2)
    assert s["entry"]["_id"] == "sealed:mtg:en:woe:booster_box"
    r = (await client.get("/api/collection?kind=sealed", headers=MTG)).json()["items"]
    assert len(r) == 1 and r[0]["value"] is None
    summ = (await client.get("/api/collection/summary", headers=MTG)).json()["sealed"]
    assert summ["unpriced"] == 1 and summ["value"] == 0


async def test_patch_unit_price_values_every_unit(db, client):
    s = await mtg_box(db, quantity=2)
    r = await client.patch(f"/api/collection/{s['id']}", json={"unit_price": 12000}, headers=MTG)
    assert r.status_code == 200
    [row] = (await client.get("/api/collection?kind=sealed", headers=MTG)).json()["items"]
    assert row["value"] == 24000 and row["source"] == "manual" and row["price_kind"] == "manual"
    summ = (await client.get("/api/collection/summary", headers=MTG)).json()
    assert summ["sealed"]["value"] == 24000 and summ["sealed"]["unpriced"] == 0
    assert summ["value"] == 0 and summ["cards"] == 0           # sealed never enters the card totals


async def test_zero_price_is_a_price_but_none_stays_unpriced(db, client):
    s = await mtg_box(db)
    await client.patch(f"/api/collection/{s['id']}", json={"unit_price": 0}, headers=MTG)
    [row] = (await client.get("/api/collection?kind=sealed", headers=MTG)).json()["items"]
    assert row["value"] == 0                                  # the user said 0.00: not "missing"


async def test_pokemon_sealed_refuses_unit_price(db, client):
    await seed_set(db)
    s = await sealed.add(db, SealedIn(**BOX))
    r = await client.patch(f"/api/collection/{s['id']}", json={"unit_price": 500})
    assert r.status_code == 422


async def test_add_with_unit_price_mtg_only(db, client):
    await db.sets.insert_one(dict(MSET))
    r = await client.post("/api/sealed", json={**MBOX, "unit_price": 9900}, headers=MTG)
    assert r.status_code == 201
    [row] = (await client.get("/api/collection?kind=sealed", headers=MTG)).json()["items"]
    assert row["value"] == 9900
    await seed_set(db)
    assert (await client.post("/api/sealed", json={**BOX, "unit_price": 9900})).status_code == 422
    assert await db.collection_items.count_documents({"card_id": {"$regex": "^sealed:pokemon"}}) == 0   # nothing half-written


async def test_mtg_sealed_stays_out_of_card_totals_and_other_game(db, client):
    s = await mtg_box(db)
    await client.patch(f"/api/collection/{s['id']}", json={"unit_price": 12000}, headers=MTG)
    cards = await coll.valuate(db, kind="cards")
    assert cards == []
    assert (await client.get("/api/collection?kind=sealed")).json()["items"] == []     # pokemon view: not shown


async def test_types_for_mtg(client):
    t = (await client.get("/api/sealed/types", headers=MTG)).json()
    assert {x["value"] for x in t} >= {"booster_box", "commander_deck", "prerelease_kit"}


async def test_open_mtg_box_pulls_cards(db, client):
    from tests.mtg.test_mtg_catalog import mtg_card
    s = await mtg_box(db, quantity=1, acquired={"type": "purchased", "price": 10000})
    c = mtg_card("a1", "1", "woe")
    await db.cards.insert_one(c)
    r = await client.post(f"/api/collection/{s['id']}/open", headers=MTG,
                          json={"quantity": 1, "pulled": [{"card_id": c["_id"], "quantity": 1}]})
    assert r.status_code == 201, r.text
    op = (await client.get(f"/api/openings/{r.json()['opening_id']}", headers=MTG)).json()
    assert len(op["pulls"]) == 1
    pulled = await db.collection_items.find_one({"card_id": c["_id"]})
    assert pulled["acquired"]["type"] == "pulled"
    assert (await client.get("/api/openings", headers=MTG)).json() != []
    assert (await client.get("/api/openings")).json() == []                            # Pokémon view stays empty
