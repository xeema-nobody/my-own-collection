"""Step 10A: ownership (own | selling) on collection stacks, deck cards and sealed."""
import httpx
import pytest

from app.db.models import CollectionIn, SealedIn
from app.main import app
from app.security import PHONE_ALLOWED
from app.services.collection import collection as coll
from app.services.collection import ownership as own
from app.services.collection import sealed
from tests.collection.test_sealed import BOX, seed_set
from tests.conftest import make_card
from tests.trade.test_deck_sale import ready_deck

CID = "pokemon:a-1"


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def card(db, n="1"):
    if not await db.cards.find_one({"_id": f"pokemon:a-{n}"}):
        await db.cards.insert_one(make_card("a", n))


async def add(client, ownership=None, qty=1, cost=None, condition="NM", n="1", **extra):
    body = {"card_id": f"pokemon:a-{n}", "condition": condition, "quantity": qty, **extra}
    if ownership:
        body["ownership"] = ownership
    if cost is not None:
        body["acquired"] = {"type": "purchased", "price": cost, "currency": "EUR"}
    r = await client.post("/api/collection", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def move(client, ids, to, kind="collection"):
    path = "/api/collection/move-ownership" if kind == "collection" else "/api/deck-cards/move-ownership"
    moves = [{"id": i} if isinstance(i, str) else {"id": i[0], "quantity": i[1]} for i in ids]
    r = await client.post(path, json={"moves": moves, "to": to})
    assert r.status_code == 200, r.text
    return r.json()


# ---- keys and pure helpers -------------------------------------------------

def test_selling_key_is_unchanged_and_own_key_is_suffixed():
    assert own.key("a|b", "selling") == "a|b" and own.key("a|b", None) == "a|b"
    assert own.key("a|b", "own") == "a|b|own"
    assert own.is_own({"ownership": "own"}) and not own.is_own({}) and not own.is_own({"ownership": "selling"})


def test_flt_treats_missing_as_selling():
    assert own.flt("all") == {}
    assert own.flt("own") == {"ownership": "own"}
    assert own.flt("selling") == {"ownership": {"$ne": "own"}}


# ---- add / merge -----------------------------------------------------------

async def test_default_add_is_selling_and_own_is_a_separate_stack(db, client):
    await card(db)
    a = await add(client, qty=2)
    b = await add(client, "own", qty=1)
    c = await add(client, "own", qty=2)                       # merges into the own stack, not the selling one
    assert a["id"] != b["id"] and c["id"] == b["id"] and c["quantity"] == 3
    rows = [d async for d in db.collection_items.find()]
    assert sorted((d["ownership"], d["quantity"]) for d in rows) == [("own", 3), ("selling", 2)]
    assert [d["stack_key"] for d in rows if d["ownership"] == "selling"][0].count("|own") == 0


async def test_same_slab_cert_cannot_be_both_own_and_selling(db, client):
    await card(db)
    g = {"company": "PSA", "grade": 9, "cert_number": "777"}
    r1 = await client.post("/api/collection", json={"card_id": CID, "grading": g, "ownership": "selling"})
    r2 = await client.post("/api/collection", json={"card_id": CID, "grading": g, "ownership": "own"})
    assert r1.status_code == 201 and r2.json().get("duplicate") is True
    assert await db.collection_items.count_documents({}) == 1


async def test_bad_ownership_is_422(db, client):
    await card(db)
    r = await client.post("/api/collection", json={"card_id": CID, "condition": "NM", "ownership": "mine"})
    assert r.status_code == 422


# ---- list, filter, totals --------------------------------------------------

async def test_list_filter_and_missing_counts_as_selling(db, client):
    await card(db, "1")
    await card(db, "2")
    await add(client, "own", n="1")
    await add(client, n="2")
    await db.collection_items.update_one({"card_id": "pokemon:a-2"}, {"$unset": {"ownership": ""}})   # pre-migration row
    both = (await client.get("/api/collection")).json()
    assert both["total"] == 2
    o = (await client.get("/api/collection", params={"ownership": "own"})).json()
    s = (await client.get("/api/collection", params={"ownership": "selling"})).json()
    assert [i["card_id"] for i in o["items"]] == ["pokemon:a-1"] and o["items"][0]["ownership"] == "own"
    assert [i["card_id"] for i in s["items"]] == ["pokemon:a-2"] and s["items"][0]["ownership"] == "selling"
    assert (await client.get("/api/collection", params={"ownership": "x"})).status_code == 422


async def test_summary_headline_is_selling_and_own_is_its_own_block(db, client):
    await card(db)
    await add(client, qty=2, cost=500)
    await add(client, "own", qty=3, cost=700)
    s = (await client.get("/api/collection/summary")).json()
    assert s["cards"] == 2 and s["distinct"] == 1
    assert s["cost"] == 1000                                   # selling cost only: own never enters P&L
    assert s["own"]["cards"] == 3 and s["own"]["stacks"] == 1


# ---- own rows refuse selling actions --------------------------------------

async def test_own_row_refuses_sale_status_but_none_is_fine(db, client):
    await card(db)
    sid = (await add(client, "own"))["id"]
    r = await client.put(f"/api/collection/{sid}/sale", json={"status": "listed", "listings": [{"platform": "vinted", "asking_price": 1500, "currency": "EUR"}]})
    assert r.status_code == 409
    assert (await client.put(f"/api/collection/{sid}/sale", json={"status": "none"})).status_code == 200
    assert "sale" not in await db.collection_items.find_one({})


async def test_own_row_refuses_publish_and_listing_pack(db, client):
    await card(db)
    sid = (await add(client, "own"))["id"]
    r = await client.post("/api/publish/confirm", json={"items": [{
        "item_id": sid, "title": "t", "description": "d", "price": 100, "condition": "Very good", "parcel": "small"}]})
    assert r.status_code == 201 and r.json()["failed"] == 1 and "own" in r.json()["results"][0]["error"].lower()
    assert await db.publish_queue.count_documents({}) == 0
    assert (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "vinted"})).status_code == 409
    assert (await client.get("/api/collection/listing-pack.csv", params={"ids": sid})).status_code == 409


async def test_own_row_cannot_be_sold_but_can_be_removed_and_keeps_exit(db, client):
    await card(db)
    sid = (await add(client, "own", qty=2))["id"]
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "price": 100})).status_code == 409
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "gifted", "quantity": 1})).status_code == 200
    [ex] = (await client.get("/api/collection/exits")).json()
    assert ex["reason"] == "gifted" and ex["quantity"] == 1


# ---- move ------------------------------------------------------------------

async def test_move_whole_stack_flips_in_place_and_keeps_id_and_photos(db, client):
    await card(db)
    sid = (await add(client, qty=3, cost=400))["id"]
    r = await move(client, [sid], "own")
    assert r["moved"] == 1 and r["failed"] == 0
    d = await db.collection_items.find_one({})
    assert str(d["_id"]) == sid and d["ownership"] == "own" and d["stack_key"].endswith("|own") and d["quantity"] == 3
    r = await move(client, [sid], "selling")
    d = await db.collection_items.find_one({})
    assert d["ownership"] == "selling" and not d["stack_key"].endswith("|own")


async def test_partial_move_splits_and_merge_averages_cost(db, client):
    await card(db)
    s = (await add(client, qty=4, cost=400))["id"]
    o = (await add(client, "own", qty=2, cost=100))["id"]
    r = await move(client, [(s, 2)], "own")
    assert r["moved"] == 1
    rows = {d["ownership"]: d async for d in db.collection_items.find()}
    assert rows["selling"]["quantity"] == 2 and rows["own"]["quantity"] == 4 and str(rows["own"]["_id"]) == o
    assert rows["own"]["acquired"]["price"] == 250            # (2 x 100 + 2 x 400) / 4 per copy


async def test_move_quantity_clamps_and_whole_move_into_existing_target_merges_and_drops_source(db, client):
    await card(db)
    s = (await add(client, qty=2))["id"]
    await add(client, "own", qty=1)
    await move(client, [(s, 99)], "own")
    rows = [d async for d in db.collection_items.find()]
    assert len(rows) == 1 and rows[0]["ownership"] == "own" and rows[0]["quantity"] == 3


async def test_move_reports_per_row_errors_and_changes_nothing_for_them(db, client):
    await card(db)
    good = (await add(client, n="1"))["id"]
    r = await move(client, [good, "0" * 24, "zz"], "own")
    assert r["moved"] == 1 and r["failed"] == 2
    assert [x["ok"] for x in r["results"]] == [True, False, False]


async def test_move_to_own_refused_while_on_a_sale_list_or_in_the_queue(db, client):
    await card(db)
    sid = (await add(client))["id"]
    await client.put(f"/api/collection/{sid}/sale", json={"status": "listed", "listings": [{"platform": "vinted", "asking_price": 1500, "currency": "EUR"}]})
    r = await move(client, [sid], "own")
    assert r["failed"] == 1 and "sale" in r["results"][0]["error"]
    await client.put(f"/api/collection/{sid}/sale", json={"status": "none"})
    await db.publish_queue.insert_one({"item_id": sid, "state": "confirmed", "game": "pokemon"})
    r = await move(client, [sid], "own")
    assert r["failed"] == 1 and "queue" in r["results"][0]["error"]
    assert (await db.collection_items.find_one({}))["ownership"] == "selling"


async def test_move_to_selling_always_allowed_and_sealed_moves_like_cards(db, client):
    await seed_set(db)
    s = await sealed.add(db, SealedIn(**BOX, quantity=2, ownership="own"))
    assert (await db.collection_items.find_one({}))["ownership"] == "own"
    r = await move(client, [s["id"]], "selling")
    assert r["moved"] == 1 and (await db.collection_items.find_one({}))["ownership"] == "selling"


async def test_sealed_summary_splits_by_ownership(db):
    await seed_set(db)
    await sealed.add(db, SealedIn(**BOX, quantity=1, ownership="own"))
    await sealed.add(db, SealedIn(**{**BOX, "type": "etb"}, quantity=2))
    assert (await sealed.summary(db, "selling"))["units"] == 2
    assert (await sealed.summary(db, "own"))["units"] == 1
    assert (await sealed.summary(db))["units"] == 3


async def test_opening_pulled_cards_inherit_ownership(db, client):
    await seed_set(db)
    await db.cards.insert_one(make_card("sv3", "1"))
    s = await sealed.add(db, SealedIn(**BOX, quantity=1, ownership="own"))
    r = await client.post(f"/api/collection/{s['id']}/open", json={"quantity": 1, "pulled": [
        {"card_id": "pokemon:sv3-1", "condition": "NM", "quantity": 1}]})
    assert r.status_code == 201
    pulled = await db.collection_items.find_one({"card_id": "pokemon:sv3-1"})
    assert pulled["ownership"] == "own"


# ---- deck cards ------------------------------------------------------------

async def add_deck(client, ownership=None, qty=1, n="1"):
    body = {"card_id": f"pokemon:a-{n}", "quantity": qty}
    if ownership:
        body["ownership"] = ownership
    r = await client.post("/api/scan/add-deck", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def test_deck_cards_own_and_selling_are_separate_stacks_and_bulk_add_respects_it(db, client):
    await card(db)
    await add_deck(client, qty=2)
    await add_deck(client, "own", qty=1)
    r = await client.post("/api/deck-cards/bulk-add", json={"items": [
        {"card_id": CID, "quantity": 2, "ownership": "own"}, {"card_id": CID, "quantity": 1}]})
    assert r.status_code == 201
    rows = {d["ownership"]: d["quantity"] async for d in db.deck_cards.find()}
    assert rows == {"own": 3, "selling": 3}
    own_only = (await client.get("/api/deck-cards", params={"ownership": "own"})).json()
    assert own_only["total"] == 1 and own_only["items"][0]["quantity"] == 3
    assert (await client.get("/api/deck-cards/summary", params={"ownership": "selling"})).json()["cards"] == 3


async def test_deck_card_move_flips_in_place_and_keeps_reservation(db, client):
    did = await ready_deck(db, client, "OA")
    sid = (await client.get("/api/deck-cards", params={"set": "OA"})).json()["items"][0]["id"]
    r = await move(client, [sid], "own", kind="deck")
    assert r["moved"] == 1
    d = await db.decks.find_one({"_id": __import__("bson").ObjectId(did)})
    assert sid in {c["stack_id"] for c in d["cards"]}                      # still reserved by the deck, same stack id
    assert (await client.get(f"/api/decks/{did}")).json()["ready"] is True  # own cards can still make a deck


async def test_deck_card_partial_move_only_takes_free_copies(db, client):
    await ready_deck(db, client, "OB")                                      # every stack: 4 copies, 4 reserved
    sid = (await client.get("/api/deck-cards", params={"set": "OB"})).json()["items"][0]["id"]
    await client.post("/api/scan/add-deck", json={"card_id": (await db.deck_cards.find_one({"_id": __import__("bson").ObjectId(sid)}))["card_id"], "quantity": 2})
    r = await move(client, [(sid, 5)], "own", kind="deck")                  # 6 copies, 4 reserved: only 2 free may split off
    assert r["failed"] == 1 and "reserved" in r["results"][0]["error"]
    r = await move(client, [(sid, 2)], "own", kind="deck")
    assert r["moved"] == 1
    held = {d["ownership"]: d["quantity"] async for d in db.deck_cards.find({"card_id": (await db.deck_cards.find_one({"_id": __import__("bson").ObjectId(sid)}))["card_id"]})}
    assert held == {"selling": 4, "own": 2}


async def test_deck_with_an_own_card_cannot_be_listed(db, client):
    did = await ready_deck(db, client, "OC")
    sid = (await client.get("/api/deck-cards", params={"set": "OC"})).json()["items"][0]["id"]
    await move(client, [sid], "own", kind="deck")
    r = await client.post("/api/deck-listings", json={"kind": "single", "deck_ids": [did]})
    assert r.status_code == 409 and "own" in r.json()["detail"].lower()


async def test_move_to_deck_and_back_carries_ownership(db, client):
    await card(db)
    sid = (await add(client, "own", qty=2))["id"]
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 2})
    assert r.status_code == 200
    assert (await db.deck_cards.find_one({}))["ownership"] == "own"
    did = str((await db.deck_cards.find_one({}))["_id"])
    r = await client.post(f"/api/deck-cards/{did}/move-to-collection", json={"quantity": 2, "condition": "NM"})
    assert r.status_code == 200
    assert (await db.collection_items.find_one({}))["ownership"] == "own"


# ---- snapshots, export, security ------------------------------------------

async def test_snapshot_headline_is_selling_and_own_value_is_separate(db):
    from app.services.pricing.snapshots import take_snapshot
    await card(db)
    await coll.add(db, CollectionIn(card_id=CID, condition="NM", quantity=2))
    await coll.add(db, CollectionIn(card_id=CID, condition="NM", quantity=5, ownership="own"))
    snap = await take_snapshot(db)
    assert snap["card_count"] == 2 and snap["item_count"] == 1
    assert snap["own_cards"] == 5 and "own_value" in snap and "own_sealed_value" in snap


async def test_export_import_round_trips_ownership(db):
    from app.services.system import portability as pf
    await card(db)
    await coll.add(db, CollectionIn(card_id=CID, condition="NM", quantity=2, ownership="own"))
    await coll.add(db, CollectionIn(card_id=CID, condition="NM", quantity=1))
    items = await pf.export_items(db)
    raw = pf.to_json(items).encode()
    await db.collection_items.delete_many({})
    res = await pf.import_items(db, pf.parse(raw, "json"))
    assert res["errors"] == [] and res["created"] == 2
    assert sorted([(d["ownership"], d["quantity"]) async for d in db.collection_items.find()]) == [("own", 2), ("selling", 1)]


def test_move_endpoints_are_laptop_only():
    assert not any("move-ownership" in p for _, p in PHONE_ALLOWED)


async def test_dashboard_breakdown_scopes_by_ownership(db, client):
    from app.services.pricing.pricing import get_rates, store_card_prices
    doc = make_card("a", "1")
    await db.cards.insert_one(doc)
    await store_card_prices(db, doc, await get_rates(db))
    await add(client, qty=1)
    await add(client, "own", qty=1)
    sel = (await client.get("/api/dashboard/breakdown")).json()
    both = (await client.get("/api/dashboard/breakdown", params={"ownership": "all"})).json()
    assert sum(r["value"] for r in both) == 2 * sum(r["value"] for r in sel) > 0
