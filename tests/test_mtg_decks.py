"""MTG Commander decks over the API: CRUD, reservation shared with other decks, pickers, generator, accept (fixture cards)."""
from datetime import datetime, timezone

import httpx
import pytest
from bson import ObjectId

from app.config import settings
from app.main import app
from app.services import mtg_card as m
from tests.mtg_fx import card, cards

M = {"X-Moc-Game": "mtg"}
JACE = "Jace, Vryn's Prodigy"


@pytest.fixture
async def client(db, monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost", headers=M) as c:
        yield c


async def add(db, name, qty=1, ownership="selling", variant=None, doc=None):
    c = doc or card(name)
    await db.cards.update_one({"_id": c["_id"]}, {"$set": c}, upsert=True)
    r = await db.deck_cards.insert_one({"game": "mtg", "stack_key": f"{c['_id']}|{variant or ''}|en", "card_id": c["_id"], "variant": variant, "language": "en",
                                       "quantity": qty, "ownership": ownership, "condition": None, "grading": None,
                                       "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc)})
    return str(r.inserted_id)


async def new_deck(client, name="Deck", power="mid"):
    return (await client.post("/api/mtg-decks", json={"name": name, "power": power})).json()["id"]


async def test_routes_are_per_deck_kind(client):
    assert (await client.get("/api/mtg-decks")).status_code == 200
    assert (await client.get("/api/decks")).status_code == 404            # the Pokémon builder is not offered for Magic
    assert (await client.get("/api/deck-listings")).status_code == 404
    assert (await client.get("/api/mtg-decks", headers={"X-Moc-Game": "pokemon"})).status_code == 404


async def test_crud_and_basic_fill_validation(db, client):
    did = await new_deck(client)
    d = (await client.get(f"/api/mtg-decks/{did}")).json()
    assert d["total"] == 0 and not d["ready"] and d["report"]["errors"][0]["code"] == "size"
    r = await client.patch(f"/api/mtg-decks/{did}", json={"basic_fill": {"Island": 12}, "power": "strong"})
    assert r.json()["total"] == 12 and r.json()["power"] == "strong"
    assert (await client.patch(f"/api/mtg-decks/{did}", json={"basic_fill": {"Plasma": 3}})).status_code == 422
    assert (await client.patch(f"/api/mtg-decks/{did}", json={})).status_code == 422
    assert (await client.get("/api/mtg-decks/nope")).status_code == 404
    assert (await client.delete(f"/api/mtg-decks/{did}")).json() == {"deleted": True}
    assert (await client.get("/api/mtg-decks")).json() == []


async def test_set_cards_reserves_copies_across_decks(db, client):
    jace, bs = await add(db, JACE), await add(db, "Brainstorm", 2)
    d1, d2 = await new_deck(client, "A"), await new_deck(client, "B")
    r = await client.put(f"/api/mtg-decks/{d1}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": bs, "quantity": 2}], "commanders": [jace]})
    assert r.status_code == 200 and r.json()["total"] == 3 and r.json()["commanders"][0]["stack_id"] == jace
    bad = await client.put(f"/api/mtg-decks/{d2}/cards", json={"cards": [{"stack_id": bs, "quantity": 1}], "commanders": []})
    assert bad.status_code == 409 and "Brainstorm" in bad.json()["detail"]
    again = await client.put(f"/api/mtg-decks/{d1}/cards", json={"cards": [{"stack_id": bs, "quantity": 2}], "commanders": []})   # own copies do not block the deck's own edit
    assert again.status_code == 200
    assert (await client.put(f"/api/mtg-decks/{d1}/cards", json={"cards": [], "commanders": [jace]})).status_code == 422
    dc = (await client.get("/api/deck-cards")).json()["items"]
    assert {i["card"]["name"]: i["reserved"] for i in dc}["Brainstorm"] == 2


async def test_report_flags_singleton_identity_and_missing_stack(db, client):
    jace, bs, sw = await add(db, JACE), await add(db, "Brainstorm", 2), await add(db, "Swords to Plowshares")
    did = await new_deck(client)
    await client.put(f"/api/mtg-decks/{did}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": bs, "quantity": 2}, {"stack_id": sw, "quantity": 1}], "commanders": [jace]})
    codes = {e["code"] for e in (await client.get(f"/api/mtg-decks/{did}/report")).json()["errors"]}
    assert {"size", "singleton", "identity"} <= codes
    await db.deck_cards.delete_one({"_id": ObjectId(sw)})                        # a stack that left the inventory
    rep = (await client.get(f"/api/mtg-decks/{did}")).json()["report"]
    assert any(e["code"] == "owned" for e in rep["errors"])


async def test_commander_and_partner_pickers(db, client):
    for n in (JACE, "Elbrus, the Binding Blade", "Llanowar Elves", "Tymna the Weaver", "Thrasios, Triton Hero", "Pir, Imaginative Rascal", "Teferi, Temporal Archmage"):
        await add(db, n)
    names = [c["name"] for c in (await client.get("/api/mtg-decks/commanders")).json()]
    assert names == sorted(["Jace, Vryn's Prodigy // Jace, Telepath Unbound", "Tymna the Weaver", "Thrasios, Triton Hero", "Pir, Imaginative Rascal", "Teferi, Temporal Archmage"])
    first = next(c for c in (await client.get("/api/mtg-decks/commanders")).json() if c["name"] == "Tymna the Weaver")
    assert first["identity"] == ["W", "B"]
    pr = (await client.get(f"/api/mtg-decks/commanders/{first['stack_id']}/partners")).json()
    assert [p["name"] for p in pr] == ["Thrasios, Triton Hero"]                  # never Pir (Partner with) or Jace
    assert [c["name"] for c in (await client.get("/api/mtg-decks/commanders", params={"q": "teferi"})).json()] == ["Teferi, Temporal Archmage"]


async def test_pool_stays_inside_identity_and_excludes_other_decks(db, client):
    jace = await add(db, JACE)
    bs = await add(db, "Brainstorm")
    await add(db, "Swords to Plowshares")
    await add(db, "Command Tower")
    other = await add(db, "Counterspell")
    d1, d2 = await new_deck(client, "A"), await new_deck(client, "B")
    await client.put(f"/api/mtg-decks/{d1}/cards", json={"cards": [{"stack_id": jace, "quantity": 1}, {"stack_id": bs, "quantity": 1}], "commanders": [jace]})
    await client.put(f"/api/mtg-decks/{d2}/cards", json={"cards": [{"stack_id": other, "quantity": 1}], "commanders": []})
    p = (await client.get(f"/api/mtg-decks/{d1}/pool")).json()
    got = {i["name"]: i for i in p["items"]}
    assert set(got) == {"Brainstorm", "Command Tower"} and p["identity"] == ["U"]   # no white card, Counterspell is in deck B
    assert got["Brainstorm"]["in_deck"] is True and got["Command Tower"]["role"] == "land"
    assert (await client.get(f"/api/mtg-decks/{d1}/pool", params={"role": "land"})).json()["items"][0]["name"] == "Command Tower"


async def test_propose_and_accept_end_to_end(db, client):
    jace = await add(db, JACE)
    for n in ("Brainstorm", "Counterspell", "Rhystic Study", "Cyclonic Rift", "Sol Ring", "Command Tower", "Reliquary Tower"):
        await add(db, n)
    c = card("Llanowar Elves")
    for i in range(70):
        await add(db, "x", doc={**c, "_id": f"mtg:fx-{i}", "name": f"Blue Guy {i}", "color_identity": ["U"], "colors": ["U"]})
    body = {"commanders": [jace], "power": "mid", "count": 2, "seed": 0}
    out = (await client.post("/api/mtg-decks/proposals", json=body)).json()
    cand = out["candidates"][0]
    assert cand["total"] == 100 and cand["ready"] and cand["name"] == "Jace, Vryn's Prodigy"
    assert sum(cand["basic_fill"].values()) > 0 and set(cand["basic_fill"]) == {"Island"}
    assert (await client.post("/api/mtg-decks/proposals", json=body)).json()["candidates"][0]["cards"] == cand["cards"]   # same seed, same deck
    assert (await client.get("/api/mtg-decks")).json() == []                  # read only
    accept = {"name": cand["name"], "power": "mid", "theme": cand["theme"], "commanders": cand["commanders"], "basic_fill": cand["basic_fill"],
              "cards": [{"stack_id": e["stack_id"], "quantity": e["quantity"]} for e in cand["cards"] if e.get("stack_id")]}
    r = await client.post("/api/mtg-decks/proposals/accept", json=accept)
    assert r.status_code == 201 and r.json()["total"] == 100 and r.json()["ready"]
    again = await client.post("/api/mtg-decks/proposals/accept", json=accept)
    assert again.status_code == 409                                             # the copies are reserved now
    assert (await client.post("/api/mtg-decks/proposals", json=body)).status_code == 409   # the commander itself is reserved now
    assert (await client.post("/api/mtg-decks/proposals", json={**body, "commanders": ["nope"]})).status_code == 404
    elves = await add(db, "Llanowar Elves")
    assert (await client.post("/api/mtg-decks/proposals", json={**body, "commanders": [elves]})).status_code == 422   # not a commander


async def test_hints_name_catalog_cards_that_fill_the_weakest_role(db, client):
    jace = await add(db, JACE)
    for n in ("Cyclonic Rift",):
        await add(db, n)
    for n in ("Cultivate", "Sol Ring"):                                          # in the catalog, not owned (Cultivate is green: outside)
        c = card(n)
        await db.cards.update_one({"_id": c["_id"]}, {"$set": c}, upsert=True)
    out = (await client.post("/api/mtg-decks/proposals", json={"commanders": [jace], "power": "mid", "count": 1})).json()
    hints = out["candidates"][0]["hints"]
    assert any(h["name"] == "Sol Ring" and h["role"] == "ramp" for h in hints)
    assert not any(h["name"] == "Cultivate" for h in hints)
    assert all(h["card_id"] for h in hints)


async def test_one_commander_pair_checked_on_save_and_accept(db, client):
    tymna, pir = await add(db, "Tymna the Weaver"), await add(db, "Pir, Imaginative Rascal")
    body = {"name": "x", "power": "mid", "commanders": [tymna, pir], "cards": [{"stack_id": tymna, "quantity": 1}, {"stack_id": pir, "quantity": 1}], "basic_fill": {}}
    assert (await client.post("/api/mtg-decks/proposals/accept", json=body)).status_code == 422
    assert (await client.post("/api/mtg-decks/proposals", json={"commanders": [tymna, pir]})).status_code == 422
