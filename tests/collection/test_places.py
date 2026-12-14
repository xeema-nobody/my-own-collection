"""Step 10B: places tree, per-copy placements, set rules, where-are-they view."""
import httpx
import pytest

from app.main import app
from app.services.pricing.pricing import get_rates, store_card_prices
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def card(db, n="1", set_id="a", priced=True):
    cid = f"pokemon:{set_id}-{n}"
    if not await db.cards.find_one({"_id": cid}):
        doc = make_card(set_id, n, priced)
        await db.cards.insert_one(doc)
        await store_card_prices(db, doc, await get_rates(db))
    return cid


async def place(client, name, parent=None, type="box"):
    r = await client.post("/api/places", json={"name": name, "type": type, "parent_id": parent})
    assert r.status_code == 201, r.text
    return r.json()


async def add(client, db, n="1", qty=1, ownership="selling", place_id=None, set_id="a"):
    cid = await card(db, n, set_id)
    body = {"card_id": cid, "condition": "NM", "quantity": qty, "ownership": ownership}
    if place_id:
        body["place_id"] = place_id
    r = await client.post("/api/collection", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def add_deck(client, db, n="1", qty=1, ownership="selling", place_id=None):
    cid = await card(db, n)
    body = {"card_id": cid, "quantity": qty, "ownership": ownership}
    if place_id:
        body["place_id"] = place_id
    r = await client.post("/api/scan/add-deck", json=body)
    assert r.status_code == 201, r.text
    return r.json()["stack"]


async def to_place(client, ids, place_id, source="collection", quantity=None, from_place=None):
    moves = [{"id": i, **({"quantity": quantity} if quantity else {}), **({"from_place": from_place} if from_place else {})} for i in ids]
    r = await client.post("/api/places/move", json={"source": source, "moves": moves, "place_id": place_id})
    assert r.status_code == 200, r.text
    return r.json()


async def stack(client, sid):
    r = await client.get("/api/collection", params={"page_size": 200})
    return next(i for i in r.json()["items"] if i["id"] == sid)


# ---- tree ----------------------------------------------------------------------

async def test_tree_crud_paths_and_cycle_check(client):
    box = await place(client, "Big box")
    binder = await place(client, "Binder 1", box["id"], "binder")
    page = await place(client, "Page 3", binder["id"], "folder")
    rows = {p["id"]: p for p in (await client.get("/api/places")).json()}
    assert rows[page["id"]]["path"] == "Big box / Binder 1 / Page 3" and rows[page["id"]]["depth"] == 2
    r = await client.patch(f"/api/places/{box['id']}", json={"parent_id": page["id"]})
    assert r.status_code == 409                                    # inside its own subtree
    r = await client.patch(f"/api/places/{page['id']}", json={"parent_id": None, "name": "Top page", "note": "x"})
    assert r.status_code == 200 and r.json()["parent_id"] is None and r.json()["name"] == "Top page"
    assert (await client.patch(f"/api/places/{box['id']}", json={})).status_code == 422


async def test_sibling_names_are_unique_but_other_parents_may_repeat(client):
    a, b = await place(client, "Box A"), await place(client, "Box B")
    assert (await client.post("/api/places", json={"name": "box a"})).status_code == 409
    await place(client, "Binder", a["id"], "binder")
    await place(client, "Binder", b["id"], "binder")               # same name, other parent: fine
    assert (await client.post("/api/places", json={"name": "Binder", "parent_id": a["id"]})).status_code == 409
    assert (await client.post("/api/places", json={"name": "x", "parent_id": "nope"})).status_code == 404
    c = await place(client, "Box C")
    assert (await client.patch(f"/api/places/{c['id']}", json={"name": "BOX A"})).status_code == 409


async def test_delete_is_refused_with_children_or_copies_unless_cleared(client, db):
    box = await place(client, "Box")
    kid = await place(client, "Kid", box["id"])
    assert (await client.delete(f"/api/places/{box['id']}")).status_code == 409   # holds a place
    sid = (await add(client, db, qty=3, place_id=kid["id"]))["id"]
    assert (await client.delete(f"/api/places/{kid['id']}")).status_code == 409   # holds 3 copies
    r = await client.delete(f"/api/places/{kid['id']}", params={"clear": True})
    assert r.status_code == 200 and r.json()["unplaced"] == 3
    s = await stack(client, sid)
    assert s["placements"] == [] and s["unplaced"] == 3
    assert (await client.delete(f"/api/places/{box['id']}")).status_code == 200


# ---- placing -----------------------------------------------------------------------

async def test_add_with_place_and_readd_merges_into_the_same_row(client, db):
    box = await place(client, "Box")
    a = await add(client, db, qty=2, place_id=box["id"])
    b = await add(client, db, qty=1, place_id=box["id"])           # same stack, same place
    assert a["id"] == b["id"]
    s = await stack(client, a["id"])
    assert s["quantity"] == 3 and s["placements"] == [{"place_id": box["id"], "quantity": 3}]
    assert s["places"][0]["path"] == "Box" and s["unplaced"] == 0
    c = await add(client, db, qty=1)                               # no place: copy stays unplaced
    assert c["id"] == a["id"]
    s = await stack(client, a["id"])
    assert s["quantity"] == 4 and s["unplaced"] == 1
    r = await client.post("/api/collection", json={"card_id": await card(db), "condition": "NM", "place_id": "000000000000000000000000"})
    assert r.status_code == 404                                    # unknown place: nothing written
    assert (await stack(client, a["id"]))["quantity"] == 4


async def test_move_to_place_splits_unplaced_first_then_other_places(client, db):
    a, b = await place(client, "A"), await place(client, "B")
    sid = (await add(client, db, qty=5, place_id=a["id"]))["id"]       # 5 in A
    await client.post("/api/collection", json={"card_id": await card(db), "condition": "NM", "quantity": 2})  # +2 unplaced
    r = await to_place(client, [sid], b["id"], quantity=3)             # 2 unplaced + 1 from A
    assert r["copies"] == 3
    s = await stack(client, sid)
    assert {p["place_id"]: p["quantity"] for p in s["placements"]} == {a["id"]: 4, b["id"]: 3} and s["unplaced"] == 0
    r = await to_place(client, [sid], None, from_place=b["id"], quantity=2)   # back to no place
    s = await stack(client, sid)
    assert {p["place_id"]: p["quantity"] for p in s["placements"]} == {a["id"]: 4, b["id"]: 1} and s["unplaced"] == 2
    again = await to_place(client, [sid], a["id"], quantity=1, from_place=a["id"])
    assert again["failed"] == 1 and again["results"][0]["ok"] is False   # already there


async def test_move_to_place_reports_each_row_and_works_for_deck_cards_and_sealed(client, db):
    box = await place(client, "Box")
    sid = (await add(client, db, qty=2))["id"]
    did = (await add_deck(client, db, n="2", qty=3))["id"]
    r = await to_place(client, [sid, "000000000000000000000000", "bad"], box["id"])
    assert (r["moved"], r["failed"]) == (1, 2)
    r = await to_place(client, [did], box["id"], source="deck", quantity=2)
    assert r["copies"] == 2
    d = (await client.get("/api/deck-cards")).json()["items"][0]
    assert d["placements"] == [{"place_id": box["id"], "quantity": 2}] and d["unplaced"] == 1
    assert (await client.post("/api/places/move", json={"moves": [{"id": sid}], "place_id": "zzz"})).status_code == 404


# ---- where are they ----------------------------------------------------------------

async def test_where_counts_and_values_per_place_with_subtree_totals(client, db):
    box = await place(client, "Box")
    binder = await place(client, "Binder", box["id"], "binder")
    s1 = (await add(client, db, "1", qty=2, place_id=binder["id"]))["id"]
    await add(client, db, "2", qty=3, place_id=box["id"])
    await add(client, db, "4", qty=4)                                 # no place
    await add_deck(client, db, "5", qty=2, place_id=binder["id"], ownership="own")
    w = (await client.get("/api/places/where")).json()
    p = {x["id"]: x for x in w["places"]}
    unit = (await stack(client, s1))["value"] // 2
    assert p[binder["id"]]["direct"]["copies"] == 4 and p[box["id"]]["direct"]["copies"] == 3
    assert p[box["id"]]["total"]["copies"] == 7 and p[box["id"]]["total"]["value"] == p[box["id"]]["direct"]["value"] + p[binder["id"]]["total"]["value"]
    assert p[binder["id"]]["direct"]["value"] >= 2 * unit
    assert w["no_place"]["copies"] == 4 and w["totals"]["copies"] == 11
    own = (await client.get("/api/places/where", params={"ownership": "own"})).json()
    assert own["totals"]["copies"] == 2 and own["no_place"]["copies"] == 0


async def test_where_counts_unpriced_copies_without_valuing_them(client, db):
    box = await place(client, "Box")
    cid = "pokemon:u-1"
    await db.cards.insert_one(make_card("u", "1", priced=False))
    r = await client.post("/api/collection", json={"card_id": cid, "condition": "NM", "quantity": 2, "place_id": box["id"]})
    assert r.status_code == 201
    p = next(x for x in (await client.get("/api/places/where")).json()["places"] if x["id"] == box["id"])
    assert p["direct"]["unpriced"] == 2 and p["direct"]["value"] == 0 and p["direct"]["copies"] == 2


async def test_cards_per_place_recursive_and_none(client, db):
    box = await place(client, "Box")
    binder = await place(client, "Binder", box["id"])
    await add(client, db, "1", qty=2, place_id=binder["id"])
    await add(client, db, "2", qty=1, place_id=box["id"])
    await add(client, db, "3", qty=1)
    deep = (await client.get(f"/api/places/{box['id']}/cards")).json()
    assert deep["copies"] == 3 and deep["total"] == 2
    flat = (await client.get(f"/api/places/{box['id']}/cards", params={"recursive": False})).json()
    assert flat["copies"] == 1
    none = (await client.get("/api/places/none/cards")).json()
    assert none["copies"] == 1 and none["items"][0]["source"] == "collection"
    assert (await client.get("/api/places/000000000000000000000000/cards")).status_code == 404


async def test_list_filter_sort_and_row_places(client, db):
    a, b = await place(client, "A box"), await place(client, "B box")
    i1 = (await add(client, db, "1", qty=2, place_id=b["id"]))["id"]
    i2 = (await add(client, db, "2", qty=1, place_id=a["id"]))["id"]
    i3 = (await add(client, db, "3", qty=1))["id"]
    r = (await client.get("/api/collection", params={"place": a["id"]})).json()
    assert [i["id"] for i in r["items"]] == [i2]
    r = (await client.get("/api/collection", params={"place": "none"})).json()
    assert [i["id"] for i in r["items"]] == [i3]
    r = (await client.get("/api/collection", params={"sort": "place", "order": "asc"})).json()
    assert [i["id"] for i in r["items"]] == [i2, i1, i3]          # unplaced last
    r = (await client.get("/api/deck-cards", params={"sort": "place"}))
    assert r.status_code == 200


# ---- set rules ------------------------------------------------------------------------

async def test_set_rule_proposes_only_unplaced_copies_and_apply_is_idempotent(client, db):
    box, other = await place(client, "Set box"), await place(client, "Elsewhere")
    s1 = (await add(client, db, "1", qty=3, set_id="a"))["id"]
    await to_place(client, [s1], other["id"], quantity=1)               # 1 placed, 2 unplaced
    await add(client, db, "2", qty=1, set_id="b")                       # another set: no rule
    d = (await add_deck(client, db, "3", qty=2))["id"]                  # set a, deck card
    assert (await client.put("/api/places/rules", json={"set_id": "a", "place_id": "000000000000000000000000"})).status_code == 404
    assert (await client.put("/api/places/rules", json={"set_id": "a", "place_id": box["id"]})).status_code == 200
    prop = (await client.get("/api/places/proposals")).json()
    assert prop["total"] == 2 and prop["copies"] == 4
    assert {i["source"] for i in prop["items"]} == {"collection", "deck"}
    assert all(i["path"] == "Set box" for i in prop["items"])
    done = (await client.post("/api/places/proposals/apply", json={"keys": [f"deck:{d}"]})).json()
    assert done["copies"] == 2
    done = (await client.post("/api/places/proposals/apply", json={})).json()
    assert done["copies"] == 2
    s = await stack(client, s1)
    assert {p["place_id"]: p["quantity"] for p in s["placements"]} == {other["id"]: 1, box["id"]: 2} and s["unplaced"] == 0
    assert (await client.get("/api/places/proposals")).json()["total"] == 0
    assert (await client.post("/api/places/proposals/apply", json={})).json()["copies"] == 0
    rules = (await client.get("/api/places/rules")).json()
    assert rules[0]["set_id"] == "a" and rules[0]["path"] == "Set box"
    assert (await client.delete("/api/places/rules/a")).status_code == 200
    assert (await client.delete("/api/places/rules/a")).status_code == 404


async def test_deleting_a_place_drops_its_rules(client, db):
    box = await place(client, "Box")
    await client.put("/api/places/rules", json={"set_id": "a", "place_id": box["id"]})
    assert (await client.delete(f"/api/places/{box['id']}")).status_code == 200
    assert (await client.get("/api/places/rules")).json() == []


async def test_dashboard_summary(client, db):
    box = await place(client, "Box")
    await add(client, db, "1", qty=2, place_id=box["id"])
    await add(client, db, "2", qty=1)
    s = (await client.get("/api/dashboard/places")).json()
    assert s["places"] == 1 and s["no_place"]["copies"] == 1 and s["top"][0]["path"] == "Box" and s["top"][0]["copies"] == 2
