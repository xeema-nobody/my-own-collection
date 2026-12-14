from datetime import datetime, timezone

import httpx
import pytest

from app.config import settings
from app.main import app
from app.services.pricing.pricing import get_rates, store_card_prices
from tests.conftest import make_card

CID = "pokemon:a-1"


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def raw_stack(db, qty=3, cost=500, **extra):
    await db.cards.update_one({"_id": CID}, {"$setOnInsert": make_card("a", "1")}, upsert=True)
    r = await db.collection_items.insert_one({
        "stack_key": f"k{qty}{extra}", "card_id": CID, "variant": None, "language": "en", "condition": "LP", "grading": None,
        "quantity": qty, "acquired": {"type": "purchased", "price": cost, "currency": "EUR"},
        "created_at": datetime.now(timezone.utc), **extra})
    return str(r.inserted_id)


async def test_add_merges_same_print_into_one_row(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    for n in (2, 3):
        r = await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": n})
        assert r.status_code == 201
    rows = (await client.get("/api/deck-cards")).json()
    assert rows["total"] == 1 and rows["items"][0]["quantity"] == 5 and rows["items"][0]["condition"] is None
    assert await db.collection_items.count_documents({}) == 0


async def test_unknown_card_404(db, client):
    assert (await client.post("/api/scan/add-deck", json={"card_id": "nope"})).status_code == 404


async def test_pool_value_and_unpriced_is_none_not_zero(db, client):
    doc = make_card("a", "1")
    await db.cards.insert_one(doc)
    await store_card_prices(db, doc, await get_rates(db))
    await db.cards.insert_one(make_card("a", "2", priced=False))
    await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 2})
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:a-2", "quantity": 1})
    s = (await client.get("/api/deck-cards/summary")).json()
    assert s["cards"] == 3 and s["stacks"] == 2 and s["unpriced"] == 1 and s["value"] > 0
    items = (await client.get("/api/deck-cards")).json()["items"]
    assert [i["value"] for i in items if i["card"]["_id"] == "pokemon:a-2"] == [None]


async def test_deck_cards_never_reach_collection(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 4})
    assert (await client.get("/api/collection/summary")).status_code == 200
    assert (await client.get("/api/collection")).json()["total"] == 0
    from app.services.pricing import snapshots
    snap = await snapshots.take_snapshot(db)
    assert not snap.get("value") and not snap.get("cards")


async def test_undo_deck_add_removes_copies_only_from_deck(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    ev = (await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 2})).json()["event"]
    r = await client.post("/api/scan/undo", json={"event_id": ev["id"]})
    assert r.status_code == 200 and r.json()["deleted"] is True
    assert await db.deck_cards.count_documents({}) == 0


async def test_move_to_deck_partial_then_all_and_logs(db, client):
    sid = await raw_stack(db, qty=3)
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 1})
    assert r.status_code == 200 and r.json()["moved"] == 1 and r.json()["collection_left"] == 2
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 99})
    assert r.json()["moved"] == 2 and await db.collection_items.count_documents({}) == 0
    assert (await client.get("/api/deck-cards")).json()["items"][0]["quantity"] == 3
    moves = (await client.get("/api/deck-cards/moves")).json()
    assert [m["direction"] for m in moves] == ["to_deck", "to_deck"] and moves[0]["acquired"]["price"] == 500


async def test_move_to_deck_refuses_slab_sealed_and_listed(db, client):
    slab = await raw_stack(db, grading={"company": "PSA", "grade": 9}, condition=None)
    assert (await client.post(f"/api/collection/{slab}/move-to-deck", json={})).status_code == 409
    listed = await raw_stack(db, qty=7, sale={"status": "listed", "listings": []})
    assert (await client.post(f"/api/collection/{listed}/move-to-deck", json={})).status_code == 409
    await db.cards.insert_one({**make_card("s", "9"), "kind": "sealed"})
    sealed = await db.collection_items.insert_one({
        "stack_key": "sealed", "card_id": "pokemon:s-9", "language": "en", "condition": "NM", "grading": None,
        "quantity": 1, "created_at": datetime.now(timezone.utc)})
    assert (await client.post(f"/api/collection/{sealed.inserted_id}/move-to-deck", json={})).status_code == 409
    assert await db.deck_cards.count_documents({}) == 0


async def test_move_back_to_collection_with_condition(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 3})
    did = (await client.get("/api/deck-cards")).json()["items"][0]["id"]
    r = await client.post(f"/api/deck-cards/{did}/move-to-collection", json={"quantity": 2, "condition": "MP"})
    assert r.status_code == 200 and r.json()["deck_left"] == 1
    c = (await client.get("/api/collection")).json()["items"]
    assert len(c) == 1 and c[0]["condition"] == "MP" and c[0]["quantity"] == 2
    await client.post(f"/api/deck-cards/{did}/move-to-collection", json={"quantity": 5})
    assert await db.deck_cards.count_documents({}) == 0


async def test_patch_remove_filters_and_facets(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await db.cards.insert_one(make_card("b", "1"))
    await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 1})
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:b-1", "quantity": 4})
    f = (await client.get("/api/deck-cards/facets")).json()
    assert {s["value"] for s in f["sets"]} == {"a", "b"} and f["supertypes"] == ["Pokémon"]
    assert (await client.get("/api/deck-cards", params={"copies_min": 3})).json()["total"] == 1
    assert (await client.get("/api/deck-cards", params={"set": "a"})).json()["total"] == 1
    assert (await client.get("/api/deck-cards", params={"supertype": "Trainer"})).json()["total"] == 0
    did = (await client.get("/api/deck-cards", params={"set": "a"})).json()["items"][0]["id"]
    assert (await client.patch(f"/api/deck-cards/{did}", json={"quantity": 6})).json()["quantity"] == 6
    assert (await client.delete(f"/api/deck-cards/{did}", params={"quantity": 2})).json()["quantity"] == 4
    assert (await client.delete(f"/api/deck-cards/{did}")).json()["deleted"] is True


async def test_phone_may_only_add_deck(db, monkeypatch):
    monkeypatch.setattr(settings, "lan_gate_secret", "s3cret")
    monkeypatch.setattr(settings, "lan_origin", "https://localhost")
    h = {"x-moc-gate": "s3cret"}
    await db.cards.insert_one(make_card("a", "1"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        assert (await c.post("/api/scan/add-deck", json={"card_id": CID}, headers=h)).status_code == 201
        for m, path in (("GET", "/api/deck-cards"), ("GET", "/api/deck-cards/summary"),
                        ("DELETE", "/api/deck-cards/abc"), ("POST", "/api/deck-cards/abc/move-to-collection")):
            assert (await c.request(m, path, headers=h, json={} if m == "POST" else None)).status_code == 403, path
        assert (await c.post("/api/collection/abc/move-to-deck", json={}, headers=h)).status_code == 403


async def test_deck_cards_are_not_tracked_and_priced_only_on_demand(db, client):
    from conftest import FakeCatalog

    from app.services.pricing import price_fetch
    from app.services.pricing.pricing import tracked_card_ids
    from app.services.pricing.refresh import refresh_prices
    await db.cards.insert_one(make_card("a", "1", priced=False))
    await client.post("/api/scan/add-deck", json={"card_id": CID})
    assert CID not in await tracked_card_ids(db) and CID not in await price_fetch.resolve_targets(db, sets=["a"])
    assert (await db.cards.find_one({"_id": CID})).get("latest_price") in (None, {})   # scanning fetched nothing
    prov = FakeCatalog({"a": [make_card("a", "1")]})
    assert (await refresh_prices("tracked", provider=prov))["cards"] == 0 and prov.calls == []   # daily refresh skips deck cards
    stats = await refresh_prices("deck", provider=prov, only_missing=True)
    assert stats["cards"] == 1 and prov.calls == ["a"]
    s = (await client.get("/api/deck-cards/summary")).json()
    assert s["unpriced"] == 0 and s["value"] > 0
    assert (await refresh_prices("deck", provider=prov, only_missing=True))["cards"] == 0   # already priced: kept


async def test_bulk_add_merges_into_existing_stack_and_dups(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await db.cards.insert_one(make_card("a", "2", priced=False))
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:a-2", "quantity": 1})
    r = await client.post("/api/deck-cards/bulk-add", json={"items": [
        {"card_id": CID, "variant": "holofoil", "quantity": 2}, {"card_id": CID, "variant": "holofoil", "quantity": 1},
        {"card_id": "pokemon:a-2", "quantity": 3}]})
    assert r.status_code == 201 and r.json() == {"added_cards": 2, "added_copies": 6, "stacks": 2}
    q = {i["card_id"]: i["quantity"] for i in (await client.get("/api/deck-cards")).json()["items"]}
    assert q == {CID: 3, "pokemon:a-2": 4}
    assert await db.collection_items.count_documents({}) == 0


async def test_bulk_add_validates_whole_batch_first(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    ok = {"card_id": CID, "variant": "holofoil", "quantity": 2}
    r = await client.post("/api/deck-cards/bulk-add", json={"items": [ok, {"card_id": "nope"}]})
    assert r.status_code == 404
    r = await client.post("/api/deck-cards/bulk-add", json={"items": [ok, {"card_id": CID, "variant": "reverse"}]})
    assert r.status_code == 422
    assert await db.deck_cards.count_documents({}) == 0
    assert (await client.post("/api/deck-cards/bulk-add", json={"items": []})).status_code == 422


async def test_set_counts_per_card_of_the_set(db, client):
    await db.cards.insert_one(make_card("a", "1"))
    await db.cards.insert_one(make_card("b", "1"))
    await client.post("/api/scan/add-deck", json={"card_id": CID, "variant": "holofoil", "quantity": 2})
    await client.post("/api/scan/add-deck", json={"card_id": CID, "quantity": 1})
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:b-1", "quantity": 5})
    assert (await client.get("/api/deck-cards/set-counts", params={"set": "a"})).json() == {CID: 3}


def test_bulk_add_is_not_phone_reachable():
    from app.security import PHONE_ALLOWED
    assert not any("deck-cards" in path for _, path in PHONE_ALLOWED)
