"""Step 23B / 23C: `origins` are written by the opening / bundle paths and follow the copies through quantity edits,
sales, Own / Selling moves, deck cards, mystery products, scan undo and the JSON export."""
import httpx
import pytest
from bson import ObjectId

from app.main import app
from app.services.pricing import store_scraped_points
from tests.conftest import make_card
from tests.test_alerts import day, pt
from tests.test_bundles_new_items import ncard, new
from tests.test_mystery import accept, add as madd, pick
from tests.test_openings import PULL, box

OP, BU = "opening", "bundle"


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def o(kind, id_, q):
    return {"kind": kind, "id": str(id_), "quantity": q}


async def stack(db, card_id=PULL, **flt):
    return await db.collection_items.find_one({"card_id": card_id, **flt})


async def open_box(db, client, pulls=1, qty=1):
    s = await box(db)
    r = await client.post(f"/api/collection/{s['id']}/open", json={"quantity": qty, "pulled": [{"card_id": PULL, "quantity": pulls}]})
    assert r.status_code == 201, r.text
    return r.json()["opening_id"], r.json()["pulled"][0]["stack_id"]


# ---- 23B: write paths ----------------------------------------------------------------------------------------

async def test_opening_pulls_carry_the_opening_origin(db, client):
    op, sid = await open_box(db, client, pulls=2)
    assert (await stack(db))["origins"] == [o(OP, op, 2)]


async def test_pull_joining_an_untracked_stack_keeps_both_parts(db, client):
    s = await box(db)
    await db.collection_items.insert_one({"stack_key": f"{PULL}||en|NM|||", "card_id": PULL, "variant": None, "language": "en",
                                          "condition": "NM", "grading": None, "quantity": 2, "created_at": None,
                                          "acquired": {"type": "purchased", "price": 300, "currency": "EUR"}})
    j = (await client.post(f"/api/collection/{s['id']}/open", json={"pulled": [{"card_id": PULL}]})).json()
    st = await stack(db)
    assert st["quantity"] == 3 and st["origins"] == [o(OP, j["opening_id"], 1)]       # 2 untracked + 1 pulled


async def test_later_pulls_append_and_a_second_opening_merges(db, client):
    op, sid = await open_box(db, client, pulls=1, qty=1)
    r = await client.post(f"/api/openings/{op}/pulls", json={"pulled": [{"card_id": PULL, "quantity": 2}]})
    assert r.status_code == 201
    j2 = (await client.post(f"/api/collection/{(await db.collection_items.find_one({'card_id': {'$ne': PULL}}))['_id']}/open",
                            json={"pulled": [{"card_id": PULL}]})).json()
    assert (await stack(db))["origins"] == [o(OP, op, 3), o(OP, j2["opening_id"], 1)]


async def test_quantity_patch_down_drops_untracked_first(db, client):
    op, sid = await open_box(db, client, pulls=1)
    await db.collection_items.update_one({"_id": ObjectId(sid)}, {"$inc": {"quantity": 2}})       # 2 untracked + 1 pulled
    r = await client.patch(f"/api/collection/{sid}", json={"quantity": 2})
    assert r.status_code == 200 and (await stack(db))["origins"] == [o(OP, op, 1)]
    await client.patch(f"/api/collection/{sid}", json={"quantity": 1})
    assert (await stack(db))["origins"] == [o(OP, op, 1)]               # the last copy is the pulled one
    await client.patch(f"/api/collection/{sid}", json={"quantity": 3})  # up = untracked
    st = await stack(db)
    assert st["quantity"] == 3 and st["origins"] == [o(OP, op, 1)]


async def test_sale_takes_untracked_first_and_the_exit_row_snapshots_origins(db, client):
    op, sid = await open_box(db, client, pulls=1)
    await db.collection_items.update_one({"_id": ObjectId(sid)}, {"$inc": {"quantity": 2}})
    r = await client.post(f"/api/collection/{sid}/remove", json={"quantity": 2, "reason": "sold", "price": 1000})
    assert r.status_code == 200
    ex = await db.collection_exits.find_one({"reason": "sold"})
    assert ex["origins"] == [] and (await stack(db))["origins"] == [o(OP, op, 1)]     # sold the 2 untracked ones
    await client.post(f"/api/collection/{sid}/remove", json={"quantity": 1, "reason": "sold", "price": 1000})
    ex = await db.collection_exits.find_one({"reason": "sold", "origins": {"$ne": []}})
    assert ex["origins"] == [o(OP, op, 1)] and await stack(db) is None


async def test_gift_and_remove_also_snapshot_origins(db, client):
    op, sid = await open_box(db, client, pulls=2)
    await client.post(f"/api/collection/{sid}/remove", json={"quantity": 1, "reason": "gifted"})
    ex = await db.collection_exits.find_one({"reason": "gifted"})
    assert ex["origins"] == [o(OP, op, 1)] and (await stack(db))["origins"] == [o(OP, op, 1)]
    ex_api = (await client.get("/api/collection/exits")).json()
    assert any([(x["kind"], x["id"], x["quantity"]) for x in e["origins"]] == [(OP, op, 1)] and e["origins"][0]["label"] for e in ex_api)


async def test_bundle_new_items_link_even_when_they_join_a_stack(db, client):
    a = await ncard(db, "1", 1000)
    b = await ncard(db, "2", 3000)
    body = {"new_items": [new(a, 2), new(b, 1)], "total": 4000, "ownership": "selling"}
    r = await client.post("/api/collection/bundles/purchase", json=body)
    assert r.status_code == 201, r.text
    bid = r.json()["id"]
    assert (await stack(db, a))["origins"] == [o(BU, bid, 2)]
    r2 = await client.post("/api/collection/bundles/purchase", json={"new_items": [new(a, 1)], "total": 500, "ownership": "selling"})
    st = await stack(db, a)
    assert st["quantity"] == 3 and st["origins"] == [o(BU, bid, 2), o(BU, r2.json()["id"], 1)]
    assert st["acquired"].get("bundle_id") == bid                        # the badge rule of `acquired` is untouched


async def test_bundle_pricing_owned_stacks_links_their_untracked_copies(db, client):
    a = await ncard(db, "1", 1000)
    await client.post("/api/collection", json={"card_id": a, "quantity": 3, "condition": "NM", "ownership": "selling"})
    sid = str((await stack(db, a))["_id"])
    r = await client.post("/api/collection/bundles/purchase", json={"items": [{"id": sid}], "total": 2400})
    assert r.status_code == 201, r.text
    bid = r.json()["id"]
    assert (await stack(db, a))["origins"] == [o(BU, bid, 3)]
    await client.post("/api/collection/bundles/purchase", json={"items": [{"id": sid}], "total": 900})   # repriced again
    assert len((await stack(db, a))["origins"]) == 1                      # nothing is untracked any more, no second entry


# ---- 23C: move paths -----------------------------------------------------------------------------------------

async def test_ownership_move_part_whole_and_twin(db, client):
    op, sid = await open_box(db, client, pulls=1)
    await db.collection_items.update_one({"_id": ObjectId(sid)}, {"$inc": {"quantity": 2}})      # 2 untracked + 1 pulled
    r = await client.post("/api/collection/move-ownership", json={"moves": [{"id": sid, "quantity": 2}], "to": "own"})
    assert r.status_code == 200 and r.json()["moved"] == 1
    own_ = await stack(db, ownership="own")
    assert own_.get("origins") is None and (await stack(db, ownership={"$ne": "own"}))["origins"] == [o(OP, op, 1)]
    # move the last (pulled) copy to own: it meets the twin and merges
    await client.post("/api/collection/move-ownership", json={"moves": [{"id": sid}], "to": "own"})
    twin = await stack(db, ownership="own")
    assert twin["quantity"] == 3 and twin["origins"] == [o(OP, op, 1)] and await stack(db, ownership={"$ne": "own"}) is None


async def test_ownership_move_whole_stack_flips_in_place(db, client):
    op, sid = await open_box(db, client, pulls=2)
    await client.post("/api/collection/move-ownership", json={"moves": [{"id": sid}], "to": "own"})
    st = await db.collection_items.find_one({"_id": ObjectId(sid)})
    assert st["ownership"] == "own" and st["origins"] == [o(OP, op, 2)]


async def test_deck_cards_round_trip_keeps_origins(db, client):
    op, sid = await open_box(db, client, pulls=2)
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 1})
    assert r.status_code == 200, r.text
    dc = await db.deck_cards.find_one({})
    assert dc["origins"] == [o(OP, op, 1)] and (await stack(db))["origins"] == [o(OP, op, 1)]
    r = await client.post(f"/api/deck-cards/{dc['_id']}/move-to-collection", json={"quantity": 1, "condition": "NM"})
    assert r.status_code == 200, r.text
    assert await db.deck_cards.count_documents({}) == 0 and (await stack(db))["origins"] == [o(OP, op, 2)]


async def test_deck_card_ownership_move_and_quantity_patch(db, client):
    op, sid = await open_box(db, client, pulls=2)
    await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 2})
    dc = await db.deck_cards.find_one({})
    assert dc["origins"] == [o(OP, op, 2)]
    r = await client.post("/api/deck-cards/move-ownership", json={"moves": [{"id": str(dc["_id"]), "quantity": 1}], "to": "own"})
    assert r.status_code == 200
    assert (await db.deck_cards.find_one({"ownership": "own"}))["origins"] == [o(OP, op, 1)]
    left = await db.deck_cards.find_one({"ownership": {"$ne": "own"}})
    await client.patch(f"/api/deck-cards/{left['_id']}", json={"quantity": 1})        # still 1 pulled copy: kept
    assert (await db.deck_cards.find_one({"_id": left["_id"]}))["origins"] == [o(OP, op, 1)]
    await client.delete(f"/api/deck-cards/{left['_id']}")
    assert await db.deck_cards.count_documents({"ownership": {"$ne": "own"}}) == 0


async def test_mystery_box_keeps_origins_and_dissolve_restores_them(db, client):
    op, sid = await open_box(db, client, pulls=2)
    await store_scraped_points(db, PULL, [pt(1500)], day())
    r = await accept(client, [pick("collection", sid, 1)], price=100)
    assert r.status_code == 201, r.text
    prod = await db.mystery_products.find_one({})
    assert prod["items"][0]["origins"] == [o(OP, op, 1)] and (await stack(db))["origins"] == [o(OP, op, 1)]
    assert (await client.post(f"/api/mystery/{prod['_id']}/dissolve")).status_code == 200
    assert (await stack(db))["origins"] == [o(OP, op, 2)] and await db.mystery_products.count_documents({}) == 0


async def test_scan_undo_removes_untracked_copies_first(db, client):
    op, sid = await open_box(db, client, pulls=1)
    r = await client.post("/api/scan/add", json={"card_id": PULL, "quantity": 1, "condition": "NM", "ownership": "selling",
                                                 "acquired": {"type": "pulled", "price": None, "currency": "EUR"}})
    assert r.status_code == 201, r.text
    assert (await stack(db))["quantity"] == 2
    ev = r.json()["event"]["id"]
    assert (await client.post("/api/scan/undo", json={"event_id": ev})).status_code == 200
    st = await stack(db)
    assert st["quantity"] == 1 and st["origins"] == [o(OP, op, 1)]


async def test_json_export_carries_origins(db, client):
    op, sid = await open_box(db, client, pulls=1)
    items = (await client.get("/api/collection/export", params={"format": "json"})).json()["items"]
    assert [i["origins"] for i in items if i["card_id"] == PULL] == [[o(OP, op, 1)]]
