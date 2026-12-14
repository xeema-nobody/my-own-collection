"""Selling decks (8e): pricing, listings, queue, sale consumption. No network."""
import io

import httpx
import pytest
from bson import ObjectId
from PIL import Image

from app.main import app
from app.providers.catalog.pokemontcg import map_card
from app.services.trade import deck_sale as ds

CFG = {"factor": 1.0, "floor_beginner": 500, "floor_intermediate": 1000, "floor_advanced": 2000}


def jpeg() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (40, 40), (200, 10, 10)).save(b, "JPEG")
    return b.getvalue()


def test_suggest_price_takes_the_higher_of_value_and_floor():
    assert ds.suggest_price(1234, "beginner", CFG)["price"] == 1300           # value x 1.0 rounded up to the euro
    assert ds.suggest_price(1234, "beginner", {**CFG, "factor": 2})["price"] == 2500
    s = ds.suggest_price(120, "intermediate", CFG)
    assert s["price"] == 1000 and s["basis"] == "floor"
    n = ds.suggest_price(None, "advanced", CFG)
    assert n["price"] == 2000 and n["scaled"] is None and n["basis"] == "floor"   # no price known: never 0, floor only


def test_bundle_discount_rounds_up_to_the_euro():
    assert ds.bundle_price([1000, 1000], 10) == 1800
    assert ds.bundle_price([1300, 700, 500], 15) == 2200
    assert ds.bundle_price([1000], 0) == 1000


def test_realised_has_no_cost_basis():
    assert ds.realised(2000, 150, 300) == 1550 and ds.realised(2000, None, None) == 2000


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def ready_deck(db, client, tag: str, level="beginner", copies=4, eligible=False) -> str:
    """A 60-card deck: 4 distinct 4-of Basics (16) + 44 virtual Fire energy is too many; use 4 x4 mons + 12 energy +
    trainer fillers so the rules pass. Cards carry a price so the deck has a value."""
    sids = []
    for n, name in enumerate([f"{tag}A", f"{tag}B", f"{tag}C", f"{tag}D", f"{tag}E", f"{tag}F", f"{tag}G", f"{tag}H", f"{tag}I", f"{tag}J", f"{tag}K", f"{tag}L"]):
        doc = map_card({"id": f"{tag}-{n}", "name": name, "number": str(n), "supertype": "Pokémon", "subtypes": ["Basic"], "types": ["Fire"],
                        "set": {"id": tag, "name": tag, "printedTotal": 99}, "attacks": [{"name": "A", "cost": ["Fire"]}]})
        await db.cards.insert_one(doc)
        await client.post("/api/scan/add-deck", json={"card_id": doc["_id"], "quantity": copies})
        sids.append((await client.get("/api/deck-cards", params={"set": tag})).json()["items"])
    items = (await client.get("/api/deck-cards", params={"set": tag})).json()["items"]
    did = (await client.post("/api/decks", json={"name": f"Deck {tag}", "level": level})).json()["id"]
    cards = [{"stack_id": i["id"], "quantity": 4} for i in items]          # 12 x 4 = 48
    await client.put(f"/api/decks/{did}/cards", json={"cards": cards})
    await client.patch(f"/api/decks/{did}", json={"energy": {"Fire": 12}, "random_eligible": eligible})
    assert (await client.get(f"/api/decks/{did}")).json()["ready"] is True
    return did


async def test_single_listing_draft_edit_and_guards(db, client):
    did = await ready_deck(db, client, "AA")
    r = await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})
    assert r.status_code == 201
    l = r.json()
    assert l["state"] == "draft" and l["category"] == "Card decks" and l["price"] == 500 and "Deck AA" in l["title"] and "60 cards" in l["description"]
    assert (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).status_code == 409   # deck already in a listing
    assert (await client.delete(f"/api/decks/{did}")).status_code == 409                                           # cannot dissolve
    e = await client.patch(f"/api/deck-listings/{l['id']}", json={"price": 1500, "description": "mine", "category": "Card decks"})
    assert e.json()["price"] == 1500 and e.json()["description"] == "mine"
    assert (await client.patch(f"/api/deck-listings/{l['id']}", json={"discount_pct": 5})).status_code == 422
    assert (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": []})).status_code == 422
    assert (await client.post("/api/deck-listings", json={"kind": "bundle", "deck_ids": [did]})).status_code == 422


async def test_settings_change_the_suggestion(db, client):
    did = await ready_deck(db, client, "BB")
    assert (await client.put("/api/deck-listings/settings", json={"factor": 1.0, "floor_beginner": 900, "floor_intermediate": 1000, "floor_advanced": 2000})).status_code == 200
    l = (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).json()
    assert l["price"] == 900


async def test_queue_needs_photo_then_cancel_returns_to_draft(db, client):
    did = await ready_deck(db, client, "CC")
    l = (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).json()
    assert (await client.post(f"/api/deck-listings/{l['id']}/queue")).status_code == 422
    ph = await client.post(f"/api/deck-listings/{l['id']}/photos", content=jpeg())
    assert ph.status_code == 201 and (await client.get(f"/api/deck-listings/{l['id']}/photos")).json()[0]["cover"] is True
    q = await client.post(f"/api/deck-listings/{l['id']}/queue")
    assert q.status_code == 201 and q.json()["mode"] == "create"
    assert (await client.get(f"/api/deck-listings/{l['id']}")).json()["state"] == "queued"
    assert (await client.post(f"/api/deck-listings/{l['id']}/queue")).status_code == 409
    row = (await client.get("/api/publish/queue")).json()[0]
    assert row["payload"]["category"] == "Card decks" and row["item_id"] == f"listing:{l['id']}"
    assert (await client.post(f"/api/publish/queue/{row['id']}/cancel")).status_code == 200
    assert (await client.get(f"/api/deck-listings/{l['id']}")).json()["state"] == "draft"


async def test_published_result_marks_listing_listed(db, client):
    did = await ready_deck(db, client, "DD")
    l = (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).json()
    await client.post(f"/api/deck-listings/{l['id']}/photos", content=jpeg())
    await client.post(f"/api/deck-listings/{l['id']}/queue")
    claimed = (await client.post("/api/publish/queue/next")).json()
    assert claimed["item_id"] == f"listing:{l['id']}" and claimed["files"]
    await client.post(f"/api/publish/queue/{claimed['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/1-x"})
    got = (await client.get(f"/api/deck-listings/{l['id']}")).json()
    assert got["state"] == "listed" and got["url"].endswith("/items/1-x")


async def test_sell_consumes_cards_and_writes_exit_once(db, client):
    did = await ready_deck(db, client, "EE", copies=5)
    l = (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).json()
    r = await client.post(f"/api/deck-listings/{l['id']}/sell", json={"price": 2000, "fees": 100, "shipping_paid": 300})
    assert r.status_code == 200 and r.json()["realised"] == 1600 and r.json()["cards_consumed"] == 48
    assert await db.decks.count_documents({}) == 0
    left = (await client.get("/api/deck-cards", params={"set": "EE"})).json()["items"]
    assert sorted(i["quantity"] for i in left) == [1] * 12                   # 5 owned - 4 used
    ex = (await client.get("/api/deck-listings/exits")).json()
    assert len(ex) == 1 and ex[0]["realised"] == 1600 and ex[0]["decks"][0]["name"] == "Deck EE" and sum(c["quantity"] for c in ex[0]["decks"][0]["cards"]) == 48
    assert await db.collection_exits.count_documents({}) == 0                # collection history untouched
    assert (await client.post(f"/api/deck-listings/{l['id']}/sell", json={"price": 2000})).status_code == 409
    assert (await client.get(f"/api/deck-listings/{l['id']}")).json()["state"] == "sold"


async def test_bundle_sells_both_decks_with_one_exit(db, client):
    a, b = await ready_deck(db, client, "FA"), await ready_deck(db, client, "FB")
    l = (await client.post("/api/deck-listings", json={"kind": "bundle", "deck_ids": [a, b], "discount_pct": 20})).json()
    assert l["price"] == 800                                                  # 2 x 500 floor, 20% off
    r = await client.post(f"/api/deck-listings/{l['id']}/sell", json={"price": 800})
    assert r.status_code == 200 and sorted(r.json()["decks"]) == ["Deck FA", "Deck FB"]
    assert await db.decks.count_documents({}) == 0 and await db.deck_exits.count_documents({}) == 1


async def test_mystery_draws_only_eligible_deck_of_the_level(db, client):
    ok = await ready_deck(db, client, "GA", eligible=True)
    await ready_deck(db, client, "GB", eligible=False)
    await ready_deck(db, client, "GC", level="advanced", eligible=True)
    l = (await client.post("/api/deck-listings", json={"kind": "mystery", "level": "beginner"})).json()
    assert l["deck_ids"] == [] and "mystery" in l["title"].lower()
    assert (await client.post("/api/deck-listings", json={"kind": "mystery"})).status_code == 422
    bad = await client.post(f"/api/deck-listings/{l['id']}/sell", json={"price": 900, "deck_id": "0" * 24})
    assert bad.status_code == 422
    r = await client.post(f"/api/deck-listings/{l['id']}/sell", json={"price": 900})
    assert r.status_code == 200 and r.json()["decks"] == ["Deck GA"]
    left = [d["name"] async for d in db.decks.find()]
    assert sorted(left) == ["Deck GB", "Deck GC"] and ok
    again = (await client.post("/api/deck-listings", json={"kind": "mystery", "level": "beginner"})).json()
    assert (await client.post(f"/api/deck-listings/{again['id']}/sell", json={"price": 900})).status_code == 409   # none left


async def test_republish_listing_flag_and_deleted(db, client):
    did = await ready_deck(db, client, "RP")
    l = (await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})).json()
    await client.post(f"/api/deck-listings/{l['id']}/photos", content=jpeg())
    assert (await client.post(f"/api/deck-listings/{l['id']}/queue?republish=true")).json()["mode"] == "create"    # no link: ignored
    row = (await client.get("/api/publish/queue")).json()[0]
    await client.post(f"/api/publish/queue/{row['id']}/cancel")
    await db.deck_listings.update_one({"_id": ObjectId(l["id"])}, {"$set": {"url": "https://www.vinted.nl/items/5-deck"}})
    assert (await client.post(f"/api/deck-listings/{l['id']}/queue?republish=true")).json()["mode"] == "republish"
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["open_url"] == "https://www.vinted.nl/items/5-deck"
    assert (await client.post(f"/api/publish/queue/{item['id']}/deleted")).json()["mode"] == "create"
    assert (await client.get(f"/api/deck-listings/{l['id']}")).json().get("url") is None
