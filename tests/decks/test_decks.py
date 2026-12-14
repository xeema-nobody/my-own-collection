import httpx
import pytest

from app.config import settings
from app.main import app
from app.providers.catalog.pokemontcg import map_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def inv(db, client, set_id, num, qty, **fields):
    raw = {"id": f"{set_id}-{num}", "name": fields.pop("name", "Pikachu"), "number": num, "supertype": "Pokémon",
           "subtypes": ["Basic"], "types": ["Lightning"], "set": {"id": set_id, "name": set_id, "printedTotal": 10},
           "attacks": [{"name": "Zap", "cost": ["Lightning"]}], **fields}
    doc = map_card(raw)
    await db.cards.insert_one(doc)
    await client.post("/api/scan/add-deck", json={"card_id": doc["_id"], "quantity": qty})
    return (await client.get("/api/deck-cards", params={"set": set_id})).json()["items"][0]["id"]


async def new_deck(client, name="D"):
    return (await client.post("/api/decks", json={"name": name})).json()["id"]


def test_map_card_keeps_deck_rule_fields():
    c = map_card({"id": "x-1", "name": "Charmeleon", "number": "1", "evolvesFrom": "Charmander", "regulationMark": "G",
                  "attacks": [{"name": "Slash", "cost": ["Fire", "Colorless"], "damage": "30"}], "abilities": [{"name": "Blaze", "text": "t"}],
                  "set": {"id": "x", "name": "X"}})
    assert c["evolves_from"] == "Charmander" and c["regulation_mark"] == "G"
    assert c["attacks"] == [{"name": "Slash", "cost": ["Fire", "Colorless"], "damage": "30", "effect": None}]
    assert c["abilities"] == [{"name": "Blaze", "type": None, "effect": "t"}]


async def test_crud_and_energy_validation(db, client):
    did = await new_deck(client)
    assert (await client.get("/api/decks")).json()[0]["name"] == "D"
    r = await client.patch(f"/api/decks/{did}", json={"energy": {"Fire": 12}, "level": "advanced"})
    assert r.json()["energy"] == {"Fire": 12} and r.json()["level"] == "advanced" and r.json()["total"] == 12
    assert (await client.patch(f"/api/decks/{did}", json={"energy": {"Plasma": 3}})).status_code == 422
    assert (await client.patch(f"/api/decks/{did}", json={})).status_code == 422
    assert (await client.get("/api/decks/nope")).status_code == 404
    assert (await client.delete(f"/api/decks/{did}")).json() == {"deleted": True}
    assert (await client.get("/api/decks")).json() == []


async def test_reservation_splits_across_decks_and_blocks_overbooking(db, client):
    sid = await inv(db, client, "a", "1", 4)
    d1, d2 = await new_deck(client, "one"), await new_deck(client, "two")
    assert (await client.put(f"/api/decks/{d1}/cards", json={"cards": [{"stack_id": sid, "quantity": 3}]})).status_code == 200
    over = await client.put(f"/api/decks/{d2}/cards", json={"cards": [{"stack_id": sid, "quantity": 2}]})
    assert over.status_code == 409 and "1 free" in over.json()["detail"]
    assert (await client.put(f"/api/decks/{d2}/cards", json={"cards": [{"stack_id": sid, "quantity": 1}]})).status_code == 200
    assert (await client.put(f"/api/decks/{d1}/cards", json={"cards": [{"stack_id": sid, "quantity": 3}]})).status_code == 200  # own copies excluded
    row = (await client.get("/api/deck-cards")).json()["items"][0]
    assert (row["reserved"], row["free"]) == (4, 0) and {d["name"] for d in row["decks"]} == {"one", "two"}
    assert (await client.put(f"/api/decks/{d1}/cards", json={"cards": [{"stack_id": "deadbeefdeadbeefdeadbeef", "quantity": 1}]})).status_code == 404


async def test_reservation_filter_and_dissolve_frees(db, client):
    a, b = await inv(db, client, "a", "1", 2), await inv(db, client, "b", "1", 1, name="Raichu")
    did = await new_deck(client)
    await client.put(f"/api/decks/{did}/cards", json={"cards": [{"stack_id": a, "quantity": 2}]})
    ids = lambda r: {i["id"] for i in r.json()["items"]}  # noqa: E731
    assert ids(await client.get("/api/deck-cards", params={"reservation": "reserved"})) == {a}
    assert ids(await client.get("/api/deck-cards", params={"reservation": "free"})) == {b}
    await client.delete(f"/api/decks/{did}")
    assert ids(await client.get("/api/deck-cards", params={"reservation": "free"})) == {a, b}
    assert (await client.get("/api/deck-cards", params={"reservation": "x"})).status_code == 422


async def test_inventory_cannot_drop_below_reserved(db, client):
    sid = await inv(db, client, "a", "1", 3)
    did = await new_deck(client)
    await client.put(f"/api/decks/{did}/cards", json={"cards": [{"stack_id": sid, "quantity": 2}]})
    assert (await client.patch(f"/api/deck-cards/{sid}", json={"quantity": 1})).status_code == 409
    assert (await client.delete(f"/api/deck-cards/{sid}")).status_code == 409
    assert (await client.post(f"/api/deck-cards/{sid}/move-to-collection", json={"quantity": 2})).status_code == 409
    assert (await client.patch(f"/api/deck-cards/{sid}", json={"quantity": 2})).status_code == 200
    assert (await client.delete(f"/api/deck-cards/{sid}", params={"quantity": 2})).status_code == 409   # would leave 0 < 2 reserved
    await client.delete(f"/api/decks/{did}")
    assert (await client.delete(f"/api/deck-cards/{sid}")).json()["deleted"] is True


async def test_report_and_estimate_unpriced_is_none(db, client):
    sid = await inv(db, client, "a", "1", 2)
    did = await new_deck(client)
    await client.put(f"/api/decks/{did}/cards", json={"cards": [{"stack_id": sid, "quantity": 2}]})
    rep = (await client.get(f"/api/decks/{did}/report")).json()
    assert rep["ready"] is False and rep["estimate"]["value"] is None and rep["estimate"]["unpriced"] == 1
    assert (await client.get(f"/api/decks/{did}")).json()["cards"][0]["max"] == 2


async def test_price_runs_only_for_the_decks_cards(db, client, monkeypatch):
    sid = await inv(db, client, "a", "1", 1)
    await inv(db, client, "b", "1", 1, name="Raichu")
    did = await new_deck(client)
    await client.put(f"/api/decks/{did}/cards", json={"cards": [{"stack_id": sid, "quantity": 1}]})
    seen = []

    async def fake(scope, only_missing=False, card_ids=None, **kw):
        seen.append((scope, only_missing, card_ids))
        return {}
    import app.services.decks.decks as svc
    monkeypatch.setattr(svc, "refresh_prices", fake)
    r = await client.post(f"/api/decks/{did}/prices")
    assert r.status_code == 202 and r.json()["cards"] == 1
    import asyncio
    await asyncio.sleep(0.05)
    assert seen == [("deck", True, ["pokemon:a-1"])]
    empty = await new_deck(client, "e")
    assert (await client.post(f"/api/decks/{empty}/prices")).json()["started"] is False


async def test_decks_are_laptop_only(db, monkeypatch):
    monkeypatch.setattr(settings, "lan_gate_secret", "s3cret")
    monkeypatch.setattr(settings, "lan_origin", "https://localhost")
    h = {"x-moc-gate": "s3cret"}
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        for m, path in (("GET", "/api/decks"), ("POST", "/api/decks"), ("GET", "/api/decks/x/report")):
            assert (await c.request(m, path, headers=h, json={"name": "x"} if m == "POST" else None)).status_code == 403, path


async def test_collection_summary_still_ok(db, client):
    await inv(db, client, "a", "1", 1)
    assert (await client.get("/api/collection/summary")).status_code == 200
