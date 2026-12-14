"""Step 10E: mystery products. Propose (stateless), accept moves copies (placements follow), dissolve restores them."""
import io
from datetime import datetime, timezone

import httpx
import pytest
from PIL import Image

from app.db.models import SealedIn
from app.main import app
from app.services.collection import sealed
from app.services.pricing.pricing import get_rates, store_card_prices, store_scraped_points
from tests.conftest import make_card
from tests.system.test_alerts import day, pt


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def card(db, n, set_id="a"):
    cid = f"pokemon:{set_id}-{n}"
    if not await db.cards.find_one({"_id": cid}):
        doc = make_card(set_id, n)
        await db.cards.insert_one(doc)
        await store_card_prices(db, doc, await get_rates(db))
    return cid


async def add(client, db, n="1", qty=1, ownership="selling", place_id=None):
    body = {"card_id": await card(db, n), "condition": "NM", "quantity": qty, "ownership": ownership}
    if place_id:
        body["place_id"] = place_id
    r = await client.post("/api/collection", json=body)
    assert r.status_code == 201, r.text
    return r.json()


async def add_deck(client, db, n="1", qty=1, ownership="selling"):
    r = await client.post("/api/scan/add-deck", json={"card_id": await card(db, n), "quantity": qty, "ownership": ownership})
    assert r.status_code == 201, r.text
    return r.json()["stack"]


async def place(client, name):
    r = await client.post("/api/places", json={"name": name, "type": "box"})
    return r.json()["id"]


async def stack_of(client, sid):
    for kind in ("singles", "other"):
        items = (await client.get("/api/collection", params={"page_size": 200, "ownership": "all", "kind": kind})).json()["items"]
        got = next((i for i in items if i["id"] == sid), None)
        if got:
            return got
    return None


async def unit(client, sid) -> int:
    s = await stack_of(client, sid)
    return s["value"] // s["quantity"]


def pick(source, sid, qty):
    return {"source": source, "stack_id": sid, "quantity": qty}


async def accept(client, picks, price=100000, type="booster", **kw):
    r = await client.post("/api/mystery", json={"type": type, "price": price, "picks": picks, **kw})
    return r


async def total_copies(db):
    c = sum([d["quantity"] async for d in db.collection_items.find({"card_id": {"$not": {"$regex": "^other:"}}})])
    k = sum([d["quantity"] async for d in db.deck_cards.find({})])
    return c, k


# ---- settings ---------------------------------------------------------------

async def test_settings_default_and_round_trip(client):
    assert (await client.get("/api/mystery/settings")).json() == {"ratio_min": 70, "ratio_max": 85}
    r = await client.put("/api/mystery/settings", json={"ratio_min": 60, "ratio_max": 90})
    assert r.json() == {"ratio_min": 60, "ratio_max": 90}
    assert (await client.get("/api/mystery/settings")).json()["ratio_min"] == 60
    assert (await client.put("/api/mystery/settings", json={"ratio_min": 90, "ratio_max": 60})).status_code == 422
    assert (await client.put("/api/mystery/settings", json={"ratio_min": 0, "ratio_max": 60})).status_code == 422


# ---- propose ----------------------------------------------------------------

async def test_propose_stores_and_moves_nothing(client, db):
    s = await add(client, db, "1", 6)
    await add_deck(client, db, "2", 4)
    before = await total_copies(db)
    price = (await unit(client, s["id"])) * 4
    r = await client.post("/api/mystery/propose", json={"type": "booster", "price": price, "seed": 5})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["seed"] == 5 and body["picks"] and await total_copies(db) == before
    assert await db.mystery_products.count_documents({}) == 0
    again = (await client.post("/api/mystery/propose", json={"type": "booster", "price": price, "seed": 5})).json()
    assert again == body and body["reached"] and 0.70 <= body["ratio"] <= 0.85


async def test_propose_without_seed_returns_one_to_reroll_with(client, db):
    s = await add(client, db, "1", 6)
    r = (await client.post("/api/mystery/propose", json={"type": "booster", "price": 3 * await unit(client, s["id"])})).json()
    assert isinstance(r["seed"], int)


async def test_propose_never_picks_own_sale_or_unpriced(client, db):
    own = await add(client, db, "1", 3, ownership="own")
    sale = await add(client, db, "2", 3)
    await client.put(f"/api/collection/{sale['id']}/sale", json={"status": "listed", "listings": [{"platform": "vinted", "asking_price": 1500, "currency": "EUR"}]})
    unpriced = await client.post("/api/collection", json={"card_id": await _unpriced(db), "condition": "NM", "quantity": 2})
    ok = await add(client, db, "3", 3)
    price = round(3 * await unit(client, ok["id"]) / 0.78)
    r = (await client.post("/api/mystery/propose", json={"type": "booster", "price": price, "seed": 1})).json()
    got = {p["stack_id"] for p in r["picks"]}
    assert got == {ok["id"]} and own["id"] not in got and sale["id"] not in got and unpriced.json()["id"] not in got


async def _unpriced(db):
    doc = make_card("u", "9", priced=False)
    await db.cards.insert_one(doc)
    return doc["_id"]


async def test_propose_skips_a_stack_in_the_publish_queue_and_reserved_deck_copies(client, db):
    s = await add(client, db, "1", 3)
    await db.publish_queue.insert_one({"item_id": s["id"], "state": "confirmed", "game": "pokemon"})
    d = await add_deck(client, db, "2", 2)
    await db.decks.insert_one({"game": "pokemon", "name": "x", "cards": [{"stack_id": d["id"], "quantity": 2}]})
    r = (await client.post("/api/mystery/propose", json={"type": "booster", "price": 4000, "seed": 1})).json()
    assert r["picks"] == [] and r["pool"] == 0


async def test_box_includes_sealed_booster_does_not(client, db):
    await db.sets.insert_one({"_id": "pokemon:sv3", "tcg": "pokemon", "external_id": "sv3", "name": "Obsidian Flames", "series": "SV",
                              "release_date": datetime(2023, 8, 11, tzinfo=timezone.utc), "logo_url": "https://x/logo.png", "ptcgo_code": "OBF"})
    s = await sealed.add(db, SealedIn(set_id="sv3", type="booster_box", quantity=2))
    await store_scraped_points(db, s["card_id"], [pt(3000)], day())
    body = {"price": 8000, "seed": 1}
    assert (await client.post("/api/mystery/propose", json={"type": "booster", **body})).json()["pool"] == 0
    assert (await client.post("/api/mystery/propose", json={"type": "box", **body})).json()["pool"] == 1


# ---- accept -----------------------------------------------------------------

async def test_accept_moves_copies_and_placements_follow_them_out(client, db):
    box = await place(client, "Box A")
    s = await add(client, db, "1", 5, place_id=box)
    r = await accept(client, [pick("collection", s["id"], 3)])
    assert r.status_code == 201, r.text
    p = r.json()
    left = await stack_of(client, s["id"])
    assert left["quantity"] == 2 and sum(x["quantity"] for x in left.get("placements") or []) == 2
    cards = (await client.get(f"/api/places/{box}/cards")).json()
    assert sum(c["quantity"] for c in cards["items"]) == 2          # a place never lists copies that sit in the product
    assert p["items"][0]["quantity"] == 3 and p["state"] == "active" and p["price"] == 100000
    assert p["category"] == "Trading card lots" and p["condition"] == "Good" and p["parcel"] == "medium"


async def test_accept_whole_stack_deletes_it_and_dissolve_restores_same_id_unplaced(client, db):
    box = await place(client, "Box A")
    s = await add(client, db, "1", 4, place_id=box)
    p = (await accept(client, [pick("collection", s["id"], 4)])).json()
    assert await stack_of(client, s["id"]) is None
    d = await client.post(f"/api/mystery/{p['id']}/dissolve")
    assert d.status_code == 200, d.text
    back = await stack_of(client, s["id"])
    assert back and back["quantity"] == 4 and not back.get("placements")        # same id, unplaced
    assert await db.mystery_products.count_documents({}) == 0
    assert await db.cards.count_documents({"kind": "other"}) == 0
    assert await db.collection_items.count_documents({"card_id": {"$regex": "^other:"}}) == 0


async def test_dissolve_merges_into_a_new_twin_stack(client, db):
    s = await add(client, db, "1", 2)
    p = (await accept(client, [pick("collection", s["id"], 2)])).json()
    twin = await add(client, db, "1", 3)          # same card re-added while the first stack sits in the product
    await client.post(f"/api/mystery/{p['id']}/dissolve")
    assert (await stack_of(client, twin["id"]))["quantity"] == 5
    assert await stack_of(client, s["id"]) is None


async def test_deck_cards_move_in_and_back(client, db):
    d = await add_deck(client, db, "7", 4)
    p = (await accept(client, [pick("deck", d["id"], 3)])).json()
    assert (await db.deck_cards.find_one({}))["quantity"] == 1
    await client.post(f"/api/mystery/{p['id']}/dissolve")
    assert (await db.deck_cards.find_one({}))["quantity"] == 4


async def test_accept_creates_one_other_stack_valued_at_the_price(client, db):
    s = await add(client, db, "1", 2)
    p = (await accept(client, [pick("collection", s["id"], 2)], price=2500)).json()
    stack = await stack_of(client, p["stack_id"])
    assert stack["card"]["kind"] == "other" and stack["quantity"] == 1 and stack["value"] == 2500
    summary = (await client.get("/api/collection/summary")).json()
    assert summary["other"]["value"] == 2500


async def test_accept_refuses_stale_or_ineligible_picks_and_changes_nothing(client, db):
    s = await add(client, db, "1", 2)
    own = await add(client, db, "2", 2, ownership="own")
    for bad in ([pick("collection", s["id"], 3)], [pick("collection", own["id"], 1)],
                [pick("collection", s["id"], 1), pick("collection", "0" * 24, 1)]):
        r = await accept(client, bad)
        assert r.status_code == 409, r.text
    assert (await stack_of(client, s["id"]))["quantity"] == 2 and await db.mystery_products.count_documents({}) == 0


async def test_accept_needs_picks_and_a_price(client):
    assert (await accept(client, [])).status_code == 422
    assert (await accept(client, [pick("collection", "x", 1)], price=0)).status_code == 422


async def test_moved_copies_leave_card_totals_and_a_second_product_cannot_take_them(client, db):
    s = await add(client, db, "1", 2)
    before = (await client.get("/api/collection/summary")).json()["value"]
    p = (await accept(client, [pick("collection", s["id"], 2)])).json()
    assert (await client.get("/api/collection/summary")).json()["value"] < before
    assert (await accept(client, [pick("collection", s["id"], 1)])).status_code == 409
    assert p["id"]


# ---- edit after accept ----------------------------------------------------------

async def test_add_and_remove_items_after_accept(client, db):
    a = await add(client, db, "1", 2)
    b = await add(client, db, "2", 3)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    r = await client.post(f"/api/mystery/{p['id']}/items", json={"picks": [pick("collection", b["id"], 2), pick("collection", a["id"], 1)]})
    assert r.status_code == 200, r.text
    items = {i["stack_id"]: i["quantity"] for i in r.json()["items"]}
    assert items == {a["id"]: 2, b["id"]: 2} and (await stack_of(client, b["id"]))["quantity"] == 1
    r = await client.post(f"/api/mystery/{p['id']}/items/remove", json={"picks": [pick("collection", a["id"], 1)]})
    assert {i["stack_id"]: i["quantity"] for i in r.json()["items"]} == {a["id"]: 1, b["id"]: 2}
    assert (await stack_of(client, a["id"]))["quantity"] == 1


async def test_sleeves_can_be_added_after_accept(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    o = (await client.post("/api/others", json={"name": "Penny sleeves", "unit_price": 5, "quantity": 20})).json()
    r = await client.post(f"/api/mystery/{p['id']}/items", json={"picks": [pick("collection", o["id"], 10)]})
    assert r.status_code == 200, r.text
    assert (await stack_of(client, o["id"]))["quantity"] == 10


async def test_a_mystery_product_cannot_be_put_into_another(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    b = await add(client, db, "2", 1)
    q = (await accept(client, [pick("collection", b["id"], 1)])).json()
    r = await client.post(f"/api/mystery/{q['id']}/items", json={"picks": [pick("collection", p["stack_id"], 1)]})
    assert r.status_code == 409


async def test_price_change_updates_the_others_value_and_title_edit(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)], price=2000)).json()
    r = await client.patch(f"/api/mystery/{p['id']}", json={"price": 3200, "title": "Mystery booster, 5 cards"})
    assert r.json()["price"] == 3200 and r.json()["title"] == "Mystery booster, 5 cards"
    assert (await stack_of(client, p["stack_id"]))["value"] == 3200
    assert (await client.patch(f"/api/mystery/{p['id']}", json={"price": 0})).status_code == 422


async def test_list_and_get_show_contents_value_and_ratio(client, db):
    a = await add(client, db, "1", 2)
    p = (await accept(client, [pick("collection", a["id"], 2)], price=1000)).json()
    row = (await client.get("/api/mystery")).json()[0]
    assert row["id"] == p["id"] and row["contents_value"] and row["ratio"] == pytest.approx(row["contents_value"] / 1000, abs=0.01)
    got = (await client.get(f"/api/mystery/{p['id']}")).json()
    assert got["items"][0]["name"] and got["items"][0]["unit_value"] is not None


# ---- guards ---------------------------------------------------------------------

async def test_product_stack_cannot_move_to_own_and_can_only_be_removed_as_sold(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    mv = (await client.post("/api/collection/move-ownership", json={"moves": [{"id": p["stack_id"]}], "to": "own"})).json()
    assert mv["failed"] == 1
    assert (await client.post(f"/api/collection/{p['stack_id']}/remove", json={"quantity": 1, "reason": "removed"})).status_code == 409
    assert (await client.delete(f"/api/collection/{p['stack_id']}")).status_code == 409


async def test_selling_the_product_marks_it_sold_and_keeps_contents_as_history(client, db):
    a = await add(client, db, "1", 2)
    p = (await accept(client, [pick("collection", a["id"], 2)], price=2000)).json()
    r = await client.post(f"/api/collection/{p['stack_id']}/remove", json={"quantity": 1, "reason": "sold", "price": 2000})
    assert r.status_code == 200, r.text
    got = (await client.get(f"/api/mystery/{p['id']}")).json()
    assert got["state"] == "sold" and got["items"]
    assert (await client.post(f"/api/mystery/{p['id']}/dissolve")).status_code == 409


async def test_dissolve_is_refused_while_queued(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    await db.publish_queue.insert_one({"item_id": f"mystery:{p['id']}", "state": "confirmed", "game": "pokemon"})
    assert (await client.post(f"/api/mystery/{p['id']}/dissolve")).status_code == 409
    assert (await client.patch(f"/api/mystery/{p['id']}", json={"price": 999})).status_code == 409


# ---- photos ---------------------------------------------------------------------

def jpeg():
    b = io.BytesIO()
    Image.new("RGB", (40, 40), (20, 20, 200)).save(b, "JPEG")
    return b.getvalue()


async def test_accept_copies_generic_images_and_own_photos_can_be_added(client, db):
    a = await add(client, db, "1", 1)
    p = (await accept(client, [pick("collection", a["id"], 1)], type="box")).json()
    ps = (await client.get(f"/api/mystery/{p['id']}/photos")).json()
    assert len(ps) == 3 and sum(x["cover"] for x in ps) == 1
    r = await client.post(f"/api/mystery/{p['id']}/photos", content=jpeg(), headers={"content-type": "image/jpeg"})
    assert r.status_code == 201
    assert len((await client.get(f"/api/mystery/{p['id']}/photos")).json()) == 4
    await client.post(f"/api/mystery/{p['id']}/dissolve")
    assert await db.photos.count_documents({"stack_id": f"mystery:{p['id']}"}) == 0


async def test_where_view_drops_moved_copies_and_dissolve_does_not_put_them_back_in_the_place(client, db):
    box = await place(client, "Box A")
    s = await add(client, db, "1", 5, place_id=box)

    async def in_box():
        w = (await client.get("/api/places/where")).json()
        return next(r for r in w["places"] if r["id"] == box)["direct"]["copies"]

    assert await in_box() == 5
    p = (await accept(client, [pick("collection", s["id"], 3)])).json()
    assert await in_box() == 2
    await client.post(f"/api/mystery/{p['id']}/dissolve")
    assert await in_box() == 2                                   # back unplaced, as agreed
    assert (await stack_of(client, s["id"]))["quantity"] == 5


async def test_redraft_follows_the_contents(client, db):
    a = await add(client, db, "1", 3)
    p = (await accept(client, [pick("collection", a["id"], 1)])).json()
    assert "1 cards" in p["title"]
    await client.post(f"/api/mystery/{p['id']}/items", json={"picks": [pick("collection", a["id"], 2)]})
    await client.patch(f"/api/mystery/{p['id']}", json={"title": "mine"})
    r = (await client.post(f"/api/mystery/{p['id']}/redraft")).json()
    assert r["title"] == "Mystery booster - 3 cards" and "3 Pokémon TCG cards" in r["description"]
    assert "worth" not in r["description"] and "value" not in r["description"]


async def test_candidates_list_what_can_still_be_added_filtered_by_name(client, db):
    a = await add(client, db, "1", 2)
    b = await add(client, db, "2", 2)
    own = await add(client, db, "3", 2, ownership="own")
    o = (await client.post("/api/others", json={"name": "Penny sleeves", "unit_price": 5, "quantity": 20})).json()
    p = (await accept(client, [pick("collection", a["id"], 2)])).json()
    got = (await client.get(f"/api/mystery/{p['id']}/candidates")).json()
    ids = {c["stack_id"] for c in got}
    assert ids == {b["id"], o["id"]} and own["id"] not in ids and p["stack_id"] not in ids
    sl = (await client.get(f"/api/mystery/{p['id']}/candidates", params={"q": "sleeves"})).json()
    assert [c["stack_id"] for c in sl] == [o["id"]] and sl[0]["free"] == 20 and sl[0]["unit_value"] == 5
