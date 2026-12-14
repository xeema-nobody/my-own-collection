"""Step 22A: per-copy conditions follow the copies in every move path (ownership move, deck move, mystery)."""
import httpx
import pytest
from bson import ObjectId

from app.main import app
from app.services.collection import copies
from tests.collection.test_mystery import accept, add, pick
from tests.collection.test_ownership import card, move
from tests.decks.test_deck_cards import raw_stack

MIXED = {"2": "EX", "4": "LP"}          # stack condition NM: copies 1 NM, 2 EX, 3 NM, 4 LP


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def mixed(db, client, ownership="selling", qty=4, overrides=MIXED):
    await card(db)
    r = await client.post("/api/collection", json={"card_id": "pokemon:a-1", "condition": "NM", "quantity": qty, "ownership": ownership})
    sid = r.json()["id"]
    await db.collection_items.update_one({"_id": ObjectId(sid)}, {"$set": {"copy_conditions": overrides}})
    return sid


async def conds(db, sid):
    return copies.conditions(await db.collection_items.find_one({"_id": ObjectId(sid)}))


# ---- pure helpers ------------------------------------------------------------

def test_pure_helpers():
    it = {"quantity": 4, "condition": "NM", "copy_conditions": MIXED}
    assert copies.conditions_of_copies(it, [3, 4]) == ["NM", "LP"]
    assert copies.fresh_conditions("NM", ["NM", "LP", None]) == {"2": "LP"}
    assert copies.fresh_conditions("NM", ["NM"]) is None
    tgt = {"quantity": 2, "condition": "NM"}
    assert copies.appended_patch(tgt, ["EX", "NM"]) == ({"copy_conditions": {"3": "EX"}}, {})
    assert copies.appended_patch(tgt, ["NM"]) == ({}, {})
    assert copies.appended_patch({**tgt, "copy_conditions": {"1": "LP"}}, ["EX"]) == ({"copy_conditions": {"1": "LP", "3": "EX"}}, {})


# ---- ownership move ------------------------------------------------------------

async def test_partial_move_to_fresh_stack_carries_the_moved_copies_conditions(db, client):
    sid = await mixed(db, client)
    res = await move(client, [(sid, 2)], "own")                      # copies 3 (NM) and 4 (LP) leave
    new = res["results"][0]["stack_id"]
    assert new != sid
    assert await conds(db, new) == {1: "NM", 2: "LP"}                # NOT the source's {2: EX}
    assert await conds(db, sid) == {1: "NM", 2: "EX"}
    assert (await db.collection_items.find_one({"_id": ObjectId(sid)})).get("copy_conditions") == {"2": "EX"}


async def test_partial_move_leaving_only_base_conditions_stores_nothing(db, client):
    sid = await mixed(db, client, overrides={"1": "EX"})
    res = await move(client, [(sid, 2)], "own")
    new = res["results"][0]["stack_id"]
    assert "copy_conditions" not in await db.collection_items.find_one({"_id": ObjectId(new)})
    assert await conds(db, sid) == {1: "EX", 2: "NM"}


async def test_partial_move_into_twin_appends_conditions_after_the_twins_copies(db, client):
    own_id = await mixed(db, client, ownership="own", qty=2, overrides={"1": "HP"})
    sid = await mixed(db, client)
    res = await move(client, [(sid, 2)], "own")
    assert res["results"][0]["stack_id"] == own_id
    assert await conds(db, own_id) == {1: "HP", 2: "NM", 3: "NM", 4: "LP"}
    assert await conds(db, sid) == {1: "NM", 2: "EX"}


async def test_whole_move_into_twin_keeps_all_conditions(db, client):
    own_id = await mixed(db, client, ownership="own", qty=1, overrides={})
    await db.collection_items.update_one({"_id": ObjectId(own_id)}, {"$unset": {"copy_conditions": ""}})
    sid = await mixed(db, client)
    await move(client, [sid], "own")
    assert await db.collection_items.count_documents({}) == 1
    assert await conds(db, own_id) == {1: "NM", 2: "NM", 3: "EX", 4: "NM", 5: "LP"}


async def test_whole_move_without_twin_keeps_the_same_document(db, client):
    sid = await mixed(db, client)
    await move(client, [sid], "own")
    assert await conds(db, sid) == {1: "NM", 2: "EX", 3: "NM", 4: "LP"}


async def test_no_stale_override_comes_back_after_a_later_add(db, client):
    sid = await mixed(db, client)
    await move(client, [(sid, 2)], "own")                            # source keeps copies 1-2; copy 4's LP must be gone
    r = await client.post("/api/collection", json={"card_id": "pokemon:a-1", "condition": "NM", "quantity": 2})
    assert r.json()["id"] == sid
    assert await conds(db, sid) == {1: "NM", 2: "EX", 3: "NM", 4: "NM"}


# ---- deck move -------------------------------------------------------------------

async def test_move_to_deck_prunes_the_source_overrides(db, client):
    sid = await raw_stack(db, qty=4, copy_conditions=MIXED)
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 2})
    assert r.status_code == 200, r.text
    got = await db.collection_items.find_one({"_id": ObjectId(sid)})
    assert got["quantity"] == 2 and got["copy_conditions"] == {"2": "EX"}
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 1})
    got = await db.collection_items.find_one({"_id": ObjectId(sid)})
    assert got["quantity"] == 1 and "copy_conditions" not in got


# ---- mystery ----------------------------------------------------------------------

async def test_mystery_shrink_prunes_and_snapshot_drops_overrides(db, client):
    s = await add(client, db, "1", 4)
    await db.collection_items.update_one({"_id": ObjectId(s["id"])}, {"$set": {"copy_conditions": MIXED}})
    p = (await accept(client, [pick("collection", s["id"], 2)])).json()
    got = await db.collection_items.find_one({"_id": ObjectId(s["id"])})
    assert got["quantity"] == 2 and got["copy_conditions"] == {"2": "EX"}
    prod = await db.mystery_products.find_one({"_id": ObjectId(p["id"])})
    assert "copy_conditions" not in prod["items"][0]["stack"]
    # whole stack in: snapshot has no overrides, dissolve restores plain copies
    s2 = await add(client, db, "2", 3)
    await db.collection_items.update_one({"_id": ObjectId(s2["id"])}, {"$set": {"copy_conditions": {"1": "HP"}}})
    p2 = (await accept(client, [pick("collection", s2["id"], 3)])).json()
    await client.post(f"/api/mystery/{p2['id']}/dissolve")
    back = await db.collection_items.find_one({"_id": ObjectId(s2["id"])})
    assert back["quantity"] == 3 and "copy_conditions" not in back
