"""Step 18I: a bundle sale takes the published copies by default and lets the caller name the copies
(docs/bundles.md sections 13.3 E1-E5, 13.6)."""
import httpx
import pytest
from bson import ObjectId

from app.main import app
from app.services.collection import copies as copies_svc
from tests.trade.test_bundles_sale import body, stack


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def decorate(db, sid, copies=(), queue=()):
    """One photo (order = copy number, so it is recognisable after renumbering) per copy and a queue entry per copy."""
    for c in copies:
        await db.photos.insert_one({"stack_id": sid, "order": c, "cover": c == 1, "kind": "front", "data": b"x", "thumb": b"x", "copy": c})
    for c in queue:
        await db.publish_queue.insert_one({"item_id": f"{sid}#{c}", "state": "confirmed", "game": "pokemon", "copy": c,
                                           "payload": {"item_id": f"{sid}#{c}"}})


async def photo_orders(db, sid):
    return sorted([(p["copy"], p["order"]) async for p in db.photos.find({"stack_id": sid})])


async def queue_rows(db, sid):
    """[(copy suffix of item_id, state)] of every queue entry of the stack."""
    return sorted([(q["item_id"].split("#")[1], q["state"]) async for q in db.publish_queue.find({"item_id": {"$regex": f"^{sid}"}})])


def pv(client, items, total=1000, **kw):
    return client.post("/api/collection/bundles/sale/preview", json=body(items, total, **kw))


def sell(client, items, total=1000, **kw):
    return client.post("/api/collection/bundles/sale", json=body(items, total, **kw))


# ---- pure helper ---------------------------------------------------------------------------------------------

def test_default_copies_order():
    def it(q, listings):
        return {"quantity": q, "sale": {"status": "listed", "copies": {str(l["copy"]): "listed" for l in listings}, "listings": listings}}

    def L(c, p):
        return {"copy": c, "platform": p, "asking_base": 100}

    item = it(5, [L(1, "ebay"), L(3, "vinted"), L(4, "vinted")])
    assert copies_svc.default_copies(item, 1, "vinted") == [3]
    assert copies_svc.default_copies(item, 2, "vinted") == [3, 4]
    assert copies_svc.default_copies(item, 3, "vinted") == [1, 3, 4]          # then published elsewhere
    assert copies_svc.default_copies(item, 4, "vinted") == [1, 3, 4, 5]       # then unpublished from the top
    assert copies_svc.default_copies(item, 5, "vinted") == [1, 2, 3, 4, 5]
    assert copies_svc.default_copies(it(3, []), 2, "vinted") == [2, 3]       # nothing published: top copies as before
    assert copies_svc.default_copies(item, 2, None) == [1, 3]                 # no platform: all published alike
    assert copies_svc.default_copies(it(2, []), 9, "vinted") == [1, 2]


# ---- Cleffa: 2 copies, copy 1 published ------------------------------------------------------------------------

async def test_cleffa_default_sells_the_published_copy(db, client):
    cleffa = await stack(db, "1", qty=2, copies_asks={1: 400})
    other = await stack(db, "2", value=300)   # not published
    await decorate(db, cleffa, copies=[1, 2], queue=[1, 2])
    p = (await pv(client, [{"id": cleffa, "quantity": 1}, other], 600)).json()
    it = p["items"][0]
    assert p["ok"] and it["copies"] == [1] and it["quantity"] == 1 and it["ambiguous"] is False
    assert it["weight"] == 400 and it["published_on"] == ["vinted"]
    assert [(c["copy"], c["published"], c["platforms"], c["ask"], c["photos"]) for c in it["available_copies"]] == [
        (1, True, ["vinted"], 400, 1), (2, False, [], None, 1)]
    assert it["closes"] == [{"copy": 1, "platforms": ["vinted"], "photos": 1}]
    r = await sell(client, [{"id": cleffa, "quantity": 1}, other], 600)
    assert r.status_code == 201
    rec = r.json()
    assert rec["members"][0]["copies"] == [1]
    assert rec["closed"] == [{"name": it["name"], "copies": [1], "platforms": ["vinted"]}]   # the unpublished stack closes nothing
    left = await db.collection_items.find_one({"_id": ObjectId(cleffa)})
    assert left["quantity"] == 1 and "sale" not in left                    # the survivor is unpublished
    assert await photo_orders(db, cleffa) == [(1, 2)]                       # copy 2's photo is now copy 1
    assert await queue_rows(db, cleffa) == [("1", "cancelled"), ("1", "confirmed")]   # copy 1's entry ended, copy 2's is #1 now
    survivor = await db.publish_queue.find_one({"item_id": f"{cleffa}#1", "state": "confirmed"})
    assert survivor["payload"]["item_id"] == f"{cleffa}#1" and survivor["copy"] == 1
    ex = await db.collection_exits.find_one({"card_id": "pokemon:a-1"})
    assert ex["copies"] == [1] and ex["published_on"] == ["vinted"]
    assert not any(c["published"] for c in (await pv(client, [{"id": cleffa, "quantity": 1}, other], 600)).json()["items"][0]["available_copies"])


async def test_both_published_is_ambiguous_default_lowest_explicit_wins(db, client):
    a = await stack(db, "1", qty=2, copies_asks={1: 400, 2: 500})
    b = await stack(db, "2", ask=300)
    await decorate(db, a, copies=[1, 2], queue=[1, 2])
    p = (await pv(client, [{"id": a, "quantity": 1}, b], 800)).json()
    assert p["items"][0]["ambiguous"] is True and p["items"][0]["copies"] == [1] and p["items"][0]["weight"] == 400
    p2 = (await pv(client, [{"id": a, "copies": [2]}, b], 800)).json()
    assert p2["items"][0]["copies"] == [2] and p2["items"][0]["weight"] == 500 and p2["items"][0]["ambiguous"] is True
    r = await sell(client, [{"id": a, "copies": [2]}, b], 800)
    assert r.status_code == 201
    left = await db.collection_items.find_one({"card_id": "pokemon:a-1"})
    assert left["quantity"] == 1 and left["sale"]["status"] == "listed"
    assert left["sale"]["listings"][0]["asking_base"] == 400 and left["sale"]["listings"][0]["copy"] == 1
    assert await photo_orders(db, a) == [(1, 1)]                            # copy 1 keeps its photo
    assert await queue_rows(db, a) == [("1", "confirmed"), ("2", "cancelled")]
    ex = await db.collection_exits.find_one({"card_id": "pokemon:a-1"})
    assert ex["copies"] == [2] and ex["published_on"] == ["vinted"]


async def test_zacian_three_copies_one_and_three_sold_copy_two_survives_as_one(db, client):
    z = await stack(db, "1", qty=3, copies_asks={1: 100, 2: 200, 3: 300})
    b = await stack(db, "2", ask=100)
    await decorate(db, z, copies=[1, 2, 3], queue=[1, 2, 3])
    p = (await pv(client, [{"id": z, "copies": [1, 3]}, b], 500)).json()
    assert p["items"][0]["quantity"] == 2 and p["items"][0]["weight"] == 200      # average of 100 and 300
    r = await sell(client, [{"id": z, "copies": [3, 1]}, b], 500)
    assert r.status_code == 201
    left = await db.collection_items.find_one({"card_id": "pokemon:a-1"})
    assert left["quantity"] == 1
    assert [l["asking_base"] for l in left["sale"]["listings"]] == [200] and left["sale"]["listings"][0]["copy"] == 1
    assert left["sale"]["copies"] == {"1": "listed"}
    assert await photo_orders(db, z) == [(1, 2)]
    assert await queue_rows(db, z) == [("1", "cancelled"), ("1", "confirmed"), ("3", "cancelled")]
    live = [q async for q in db.publish_queue.find({"item_id": f"{z}#1", "state": "confirmed"})]
    assert len(live) == 1 and live[0]["copy"] == 1
    ex = await db.collection_exits.find_one({"card_id": "pokemon:a-1"})
    assert ex["copies"] == [1, 3] and ex["quantity"] == 2


async def test_copies_validation_and_alias(db, client):
    a = await stack(db, "1", qty=3, copies_asks={1: 100})
    for bad, extra in (([4], {}), ([0], {}), ([1, 1], {}), ([], {}), ([1, 2], {"quantity": 3})):
        pr = await pv(client, [{"id": a, "copies": bad, **extra}], 100)
        assert pr.status_code == 200 and not pr.json()["ok"] and pr.json()["errors"][0]["code"] == 422, bad
        assert (await sell(client, [{"id": a, "copies": bad, **extra}], 100)).status_code == 422, bad
    assert not (await pv(client, [{"id": a, "copies": [1], "copy": 2}], 100)).json()["ok"]
    assert (await sell(client, [{"id": a, "copies": [1], "copy": 2}], 100)).status_code == 422
    ok = (await pv(client, [{"id": a, "copies": [1, 2], "quantity": 2}], 100)).json()
    assert ok["ok"] and ok["items"][0]["copies"] == [1, 2]
    alias = (await pv(client, [{"id": a, "copy": 3, "weight": 50}], 100)).json()
    assert alias["ok"] and alias["items"][0]["copies"] == [3]
    assert await db.collection_exits.count_documents({}) == 0


async def test_default_prefers_chosen_platform_then_any_published(db, client):
    sid = await stack(db, "1", qty=3, copies_asks={3: 300})
    await db.collection_items.update_one({"_id": ObjectId(sid)}, {"$set": {
        "sale": {"status": "listed", "copies": {"1": "listed", "3": "listed"}, "listings": [
            {"platform": "ebay", "asking_price": 150, "currency": "EUR", "asking_base": 150, "copy": 1},
            {"platform": "vinted", "asking_price": 300, "currency": "EUR", "asking_base": 300, "copy": 3}]}}})
    one = (await pv(client, [{"id": sid, "quantity": 1}], 100, platform="vinted")).json()["items"][0]
    assert one["copies"] == [3] and one["delist"] == [] and one["ambiguous"] is True
    two = (await pv(client, [{"id": sid, "quantity": 2}], 100, platform="vinted")).json()["items"][0]
    assert two["copies"] == [1, 3] and two["delist"] == ["ebay"] and two["published_on"] == ["ebay", "vinted"]
    dep = (await pv(client, [{"id": sid, "quantity": 1}], 100, platform="ebay")).json()["items"][0]
    assert dep["copies"] == [1]


async def test_reserved_copies_guard_with_chosen_copies(db, client):
    a = await stack(db, "1", qty=2, copies_asks={1: 100})
    await db.decks.insert_one({"game": "pokemon", "name": "d", "cards": [{"stack_id": a, "quantity": 1}]})
    p = (await pv(client, [{"id": a, "quantity": 2}], 100)).json()
    assert not p["ok"] and p["errors"][0]["code"] == 409
    assert (await sell(client, [{"id": a, "copies": [1, 2]}], 100)).status_code == 409
    assert (await sell(client, [{"id": a, "copies": [2], "weight": 100}], 100)).status_code == 201     # one copy stays free for the deck


async def test_single_copy_stack_unchanged(db, client):
    a = await stack(db, "1", ask=500, cost=100)
    it = (await pv(client, [a], 400)).json()["items"][0]
    assert it["copies"] == [1] and it["ambiguous"] is False and it["realised"] == 300
    assert (await sell(client, [a], 400)).status_code == 201
    assert await db.collection_items.count_documents({}) == 0


# ---- collection.remove(copies=) through the real API -------------------------------------------------------------

async def test_remove_api_copies_list(db, client):
    z = await stack(db, "1", qty=3, copies_asks={1: 100, 2: 200, 3: 300})
    await decorate(db, z, copies=[1, 2, 3], queue=[1, 2, 3])
    r = await client.post(f"/api/collection/{z}/remove", json={"reason": "sold", "price": 250, "copies": [1, 3], "quantity": 2})
    assert r.status_code == 200 and r.json()["removed"] == 2 and r.json()["quantity"] == 1
    left = await db.collection_items.find_one({"_id": ObjectId(z)})
    assert left["sale"]["listings"][0]["asking_base"] == 200 and await photo_orders(db, z) == [(1, 2)]
    ex = await db.collection_exits.find_one({"card_id": "pokemon:a-1"})
    assert ex["copies"] == [1, 3] and ex["published_on"] == ["vinted"] and ex["total"] == 500
    w = await stack(db, "2", qty=3)
    assert (await client.post(f"/api/collection/{w}/remove", json={"copies": [1, 1], "quantity": 2})).status_code == 422
    assert (await client.post(f"/api/collection/{w}/remove", json={"copies": [5]})).status_code == 422
    assert (await client.post(f"/api/collection/{w}/remove", json={"copies": [1], "copy": 1})).status_code == 422
    assert (await client.post(f"/api/collection/{w}/remove", json={"copies": [1], "quantity": 2})).status_code == 422
    assert (await client.post(f"/api/collection/{w}/remove", json={"copy": 1})).status_code == 200   # alias still works
