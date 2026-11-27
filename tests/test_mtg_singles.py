"""MTG Commander decks with Singles in the pool: the toggle, the shared reservation and the guards on reserved collection stacks."""
from datetime import datetime, timezone

import httpx
import pytest
from bson import ObjectId

from app.config import settings
from app.main import app
from tests.mtg_fx import card

M = {"X-Moc-Game": "mtg"}
JACE = "Jace, Vryn's Prodigy"


@pytest.fixture
async def client(db, monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=M) as c:
        yield c


async def _card(db, name):
    c = card(name)
    await db.cards.update_one({"_id": c["_id"]}, {"$set": c}, upsert=True)
    return c


async def deck_stack(db, name, qty=1, ownership="selling"):
    c = await _card(db, name)
    now = datetime.now(timezone.utc)
    r = await db.deck_cards.insert_one({"game": "mtg", "stack_key": f"{c['_id']}||en|{ownership}", "card_id": c["_id"], "variant": None, "language": "en", "quantity": qty,
                                        "ownership": ownership, "condition": None, "grading": None, "created_at": now, "updated_at": now})
    return str(r.inserted_id)


async def single(db, name, qty=1, ownership="selling", sale=None, grading=None):
    c = await _card(db, name)
    now = datetime.now(timezone.utc)
    doc = {"stack_key": f"{c['_id']}||en|NM|{ownership}|{grading or ''}", "card_id": c["_id"], "variant": None, "language": "en", "condition": "NM", "quantity": qty,
           "ownership": ownership, "grading": grading, "created_at": now, "updated_at": now}
    if sale:
        doc["sale"] = {"status": sale, "listings": []}
    return str((await db.collection_items.insert_one(doc)).inserted_id)


async def new_deck(client, name="Deck"):
    return (await client.post("/api/mtg-decks", json={"name": name, "power": "mid"})).json()["id"]


async def test_pickers_offer_singles_only_when_asked(db, client):
    await single(db, JACE)
    await deck_stack(db, "Tymna the Weaver")
    assert [c["name"] for c in (await client.get("/api/mtg-decks/commanders")).json()] == ["Tymna the Weaver"]
    got = (await client.get("/api/mtg-decks/commanders?singles=true")).json()
    assert [c["name"] for c in got] == ["Jace, Vryn's Prodigy // Jace, Telepath Unbound", "Tymna the Weaver"]
    assert {c["name"]: c["source"] for c in got}["Tymna the Weaver"] == "deck"
    assert [c["source"] for c in got if c["name"].startswith("Jace")] == ["collection"]


async def test_only_free_raw_singles_are_pooled(db, client):
    await single(db, "Brainstorm", ownership="own")              # Own and Selling both count
    await single(db, "Swords to Plowshares", sale="listed")      # on a sale list: out
    await single(db, "Llanowar Elves", grading={"company": "PSA", "grade": 9})   # slab: out
    jace = await deck_stack(db, JACE)
    did = await new_deck(client)
    await client.put(f"/api/mtg-decks/{did}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}], "commanders": [jace]})
    assert (await client.get(f"/api/mtg-decks/{did}/pool")).json()["items"] == []
    names = [i["name"] for i in (await client.get(f"/api/mtg-decks/{did}/pool?singles=true")).json()["items"]]
    assert names == ["Brainstorm"]


async def test_reservation_is_shared_with_deck_cards_and_other_decks(db, client):
    bs = await single(db, "Brainstorm", qty=1)
    jace, tym = await deck_stack(db, JACE), await deck_stack(db, "Tymna the Weaver")
    d1, d2 = await new_deck(client, "A"), await new_deck(client, "B")
    r = await client.put(f"/api/mtg-decks/{d1}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": bs, "quantity": 1}], "commanders": [jace]})
    assert r.status_code == 200
    bad = await client.put(f"/api/mtg-decks/{d2}/cards", json={"cards": [{"stack_id": tym, "quantity": 1}, {"stack_id": bs, "quantity": 1}], "commanders": [tym]})
    assert bad.status_code == 409 and "Brainstorm" in bad.json()["detail"]
    await client.put(f"/api/mtg-decks/{d2}/cards", json={"cards": [{"stack_id": tym, "quantity": 1}], "commanders": [tym]})
    free = (await client.get(f"/api/mtg-decks/{d2}/pool?singles=true")).json()["items"]
    assert "Brainstorm" not in [i["name"] for i in free]                 # the other deck holds the only copy


async def test_saved_single_still_resolves_with_toggle_off(db, client):
    bs, jace = await single(db, "Brainstorm"), await deck_stack(db, JACE)
    did = await new_deck(client)
    await client.put(f"/api/mtg-decks/{did}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": bs, "quantity": 1}], "commanders": [jace]})
    d = (await client.get(f"/api/mtg-decks/{did}")).json()
    assert d["total"] == 2 and not any(e["code"] == "owned" for e in d["report"]["errors"])
    assert {c["name"]: c["source"] for c in d["cards"]}["Brainstorm"] == "collection"
    assert any(x["id"] == did and x["total"] == 2 for x in (await client.get("/api/mtg-decks")).json())
    await db.collection_items.delete_one({"_id": ObjectId(bs)})            # the stack left behind the deck's back
    assert any(e["code"] == "owned" for e in (await client.get(f"/api/mtg-decks/{did}")).json()["report"]["errors"])


async def test_propose_with_singles_uses_them_and_same_seed_same_deck(db, client):
    jace = await deck_stack(db, JACE)
    for n in ("Brainstorm", "Counterspell", "Sol Ring"):
        await single(db, n)
    body = {"commanders": [jace], "power": "mid", "count": 1, "seed": 3}
    off = (await client.post("/api/mtg-decks/proposals", json=body)).json()["candidates"][0]
    on1 = (await client.post("/api/mtg-decks/proposals", json={**body, "singles": True})).json()["candidates"][0]
    on2 = (await client.post("/api/mtg-decks/proposals", json={**body, "singles": True})).json()["candidates"][0]
    names = lambda c: [x["name"] for x in c["cards"]]
    assert "Brainstorm" not in names(off) and "Brainstorm" in names(on1)
    assert names(on1) == names(on2)
    acc = {"name": "X", "power": "mid", "commanders": [jace], "cards": [{"stack_id": x["stack_id"], "quantity": x["quantity"]} for x in on1["cards"] if x["stack_id"]], "basic_fill": on1["basic_fill"]}
    assert (await client.post("/api/mtg-decks/proposals/accept", json=acc)).status_code == 201


async def _reserve(db, client, stack, qty=1):
    jace = await deck_stack(db, JACE)
    did = await new_deck(client)
    r = await client.put(f"/api/mtg-decks/{did}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": stack, "quantity": qty}], "commanders": [jace]})
    assert r.status_code == 200


async def test_guards_on_a_reserved_single(db, client):
    bs = await single(db, "Brainstorm", qty=2)
    await _reserve(db, client, bs, 2)
    nm = {"X-Moc-Game": "mtg"}
    assert (await client.post(f"/api/collection/{bs}/remove", json={"quantity": 1})).status_code == 409
    assert (await client.delete(f"/api/collection/{bs}")).status_code == 409
    assert (await client.patch(f"/api/collection/{bs}", json={"quantity": 1})).status_code == 409
    assert (await client.put(f"/api/collection/{bs}/sale", json={"status": "ready", "listings": []})).status_code == 409
    assert (await client.post("/api/collection/bulk-sale", json={"ids": [bs], "status": "ready"})).json()["failed"] == 1
    assert (await client.post(f"/api/collection/{bs}/move-to-deck", json={"quantity": 1})).status_code == 409
    assert (await client.post("/api/collection/move-ownership", json={"moves": [{"id": bs, "quantity": 1}], "to": "own"})).json()["failed"] == 1
    assert (await db.collection_items.find_one({"_id": ObjectId(bs)}))["quantity"] == 2


async def test_unreserved_copies_and_other_stacks_still_move(db, client):
    bs = await single(db, "Brainstorm", qty=3)
    await _reserve(db, client, bs, 2)
    assert (await client.post(f"/api/collection/{bs}/remove", json={"quantity": 1})).status_code == 200      # 1 free copy left over
    assert (await client.post(f"/api/collection/{bs}/remove", json={"quantity": 1})).status_code == 409
    free = await single(db, "Counterspell")
    assert (await client.post(f"/api/collection/{free}/remove", json={"quantity": 1})).status_code == 200
