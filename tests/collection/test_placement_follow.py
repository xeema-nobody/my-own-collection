"""Step 10B: placements follow a stack through Own <-> Selling, Collection <-> Deck cards, removal, undo and sealed."""
import httpx
import pytest

from app.main import app
from tests.collection.test_places import add, add_deck, card, place, stack, to_place
from tests.collection.test_sealed import BOX, seed_set


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def by_place(item):
    return {p["place_id"]: p["quantity"] for p in item["placements"]}


async def own_move(client, moves, to, kind="collection"):
    path = "/api/collection/move-ownership" if kind == "collection" else "/api/deck-cards/move-ownership"
    r = await client.post(path, json={"moves": moves, "to": to})
    assert r.status_code == 200, r.text
    return r.json()


async def test_whole_ownership_move_keeps_placements(client, db):
    a = await place(client, "A")
    sid = (await add(client, db, qty=3, place_id=a["id"]))["id"]
    r = await own_move(client, [{"id": sid}], "own")
    assert r["moved"] == 1
    s = await stack(client, r["results"][0]["stack_id"])
    assert s["ownership"] == "own" and by_place(s) == {a["id"]: 3}


async def test_partial_ownership_move_splits_placements_and_unplaced_go_first(client, db):
    a, b = await place(client, "A"), await place(client, "B")
    sid = (await add(client, db, qty=4, place_id=a["id"]))["id"]       # 4 in A
    await client.post("/api/collection", json={"card_id": await card(db), "condition": "NM", "quantity": 2})  # 2 unplaced
    await to_place(client, [sid], b["id"], quantity=1)                  # unplaced first: B 1, A 4, 1 unplaced
    r = await own_move(client, [{"id": sid, "quantity": 3}], "own")     # 1 unplaced + B 1 + A 1
    own_id = r["results"][0]["stack_id"]
    mine, rest = await stack(client, own_id), await stack(client, sid)
    assert mine["quantity"] == 3 and by_place(mine) == {b["id"]: 1, a["id"]: 1} and mine["unplaced"] == 1
    assert rest["quantity"] == 3 and by_place(rest) == {a["id"]: 3} and rest["unplaced"] == 0


async def test_ownership_merge_adds_placements_per_place(client, db):
    a, b = await place(client, "A"), await place(client, "B")
    sel = (await add(client, db, qty=2, place_id=a["id"]))["id"]
    own = (await add(client, db, qty=2, ownership="own", place_id=a["id"]))["id"]
    await to_place(client, [own], b["id"], quantity=1)                  # own: A1 B1
    r = await own_move(client, [{"id": sel}], "own")                    # merges into the own twin
    assert r["results"][0]["stack_id"] == own
    s = await stack(client, own)
    assert s["quantity"] == 4 and by_place(s) == {a["id"]: 3, b["id"]: 1}


async def test_deck_card_ownership_move_splits_placements(client, db):
    a = await place(client, "A")
    did = (await add_deck(client, db, qty=3, place_id=a["id"]))["id"]
    r = await own_move(client, [{"id": did, "quantity": 2}], "own", kind="deck")
    assert r["moved"] == 1
    rows = (await client.get("/api/deck-cards")).json()["items"]
    mine = next(i for i in rows if i["ownership"] == "own")
    rest = next(i for i in rows if i["ownership"] == "selling")
    assert (mine["quantity"], by_place(mine)) == (2, {a["id"]: 2}) and (rest["quantity"], by_place(rest)) == (1, {a["id"]: 1})


async def test_collection_to_deck_and_back_carries_placements(client, db):
    a, b = await place(client, "A"), await place(client, "B")
    sid = (await add(client, db, qty=4, place_id=a["id"]))["id"]
    await to_place(client, [sid], b["id"], quantity=1, from_place=a["id"])   # A3 B1
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 2})
    assert r.status_code == 200, r.text                                       # takes B1 then A1 (no unplaced)
    deck = (await client.get("/api/deck-cards")).json()["items"][0]
    assert deck["quantity"] == 2 and by_place(deck) == {b["id"]: 1, a["id"]: 1}
    left = await stack(client, sid)
    assert left["quantity"] == 2 and by_place(left) == {a["id"]: 2}
    log = await db.deck_moves.find_one({"direction": "to_deck"})
    assert {p["place_id"] for p in log["placements"]} == {a["id"], b["id"]}
    r = await client.post(f"/api/deck-cards/{deck['id']}/move-to-collection", json={"quantity": 2, "condition": "NM"})
    assert r.status_code == 200, r.text
    back = await stack(client, sid)
    assert back["quantity"] == 4 and by_place(back) == {a["id"]: 3, b["id"]: 1}
    assert (await client.get("/api/deck-cards")).json()["items"] == []


async def test_removing_copies_sheds_unplaced_first_then_the_last_place(client, db):
    a = await place(client, "A")
    sid = (await add(client, db, qty=3, place_id=a["id"]))["id"]
    await client.post("/api/collection", json={"card_id": await card(db), "condition": "NM", "quantity": 2})   # 3 in A + 2 free
    assert (await client.post(f"/api/collection/{sid}/remove", json={"quantity": 2, "reason": "removed"})).status_code == 200
    s = await stack(client, sid)
    assert s["quantity"] == 3 and by_place(s) == {a["id"]: 3}
    assert (await client.post(f"/api/collection/{sid}/remove", json={"quantity": 1, "reason": "removed"})).status_code == 200
    s = await stack(client, sid)
    assert s["quantity"] == 2 and by_place(s) == {a["id"]: 2}


async def test_deck_card_patch_and_remove_trim(client, db):
    a = await place(client, "A")
    did = (await add_deck(client, db, qty=4, place_id=a["id"]))["id"]
    assert (await client.patch(f"/api/deck-cards/{did}", json={"quantity": 3})).status_code == 200
    assert (await client.delete(f"/api/deck-cards/{did}", params={"quantity": 1})).status_code == 200
    d = (await client.get("/api/deck-cards")).json()["items"][0]
    assert d["quantity"] == 2 and by_place(d) == {a["id"]: 2}


async def test_scan_undo_takes_the_added_copies_out_of_their_place(client, db):
    a = await place(client, "A")
    sid = (await add(client, db, qty=1))["id"]                          # 1 unplaced already there
    r = await client.post("/api/scan/add", json={"card_id": await card(db), "condition": "NM", "quantity": 2, "place_id": a["id"]})
    assert r.status_code == 201, r.text
    ev = r.json()["event"]["id"]
    s = await stack(client, sid)
    assert s["quantity"] == 3 and by_place(s) == {a["id"]: 2} and s["unplaced"] == 1
    assert (await client.post("/api/scan/undo", json={"event_id": ev})).status_code == 200
    s = await stack(client, sid)
    assert s["quantity"] == 1 and s["placements"] == [] and s["unplaced"] == 1


async def test_sealed_add_with_place_and_where_includes_sealed(client, db):
    await seed_set(db)
    box = await place(client, "Shelf")
    r = await client.post("/api/sealed", json={**BOX, "quantity": 2, "place_id": box["id"]})
    assert r.status_code == 201, r.text
    w = (await client.get("/api/places/where")).json()
    assert next(p for p in w["places"] if p["id"] == box["id"])["direct"]["copies"] == 2
    items = (await client.get("/api/collection", params={"kind": "sealed"})).json()["items"]
    assert by_place(items[0]) == {box["id"]: 2}
