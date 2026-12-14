"""Step 23E: ledger lines (opening / bundle / item), worked example of docs/investment-ledger.md section 9."""
import httpx
import pytest
from bson import ObjectId

from app.main import app
from app.services.pricing.pricing import store_scraped_points
from tests.collection.test_openings import PULL, box
from tests.conftest import make_card
from tests.system.test_alerts import day, pt
from tests.trade.test_bundles_new_items import ncard, new

PIKA = "pokemon:sv3-2"


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def line(client, kind, id_=None):
    items = (await client.get("/api/trade/ledger", params={"kind": kind})).json()["items"]
    return next(i for i in items if id_ is None or i["id"] == id_)


async def worked(db, client):
    """2 boxes at 88.00, open 1: Charizard (market 60.00) and Pikachu (5.00), both NM."""
    s = await box(db, qty=2, cost=8800)
    await db.cards.insert_one(make_card("sv3", "2"))
    await store_scraped_points(db, PULL, [pt(6667)], day())      # x 0.9 = 60.00 EUR
    await store_scraped_points(db, PIKA, [pt(556)], day())       # 5.00 EUR
    r = await client.post(f"/api/collection/{s['id']}/open", json={"quantity": 1, "date": "2026-11-12",
                                                                   "pulled": [{"card_id": PULL}, {"card_id": PIKA}]})
    assert r.status_code == 201, r.text
    return r.json()["opening_id"]


async def stack_id(db, card_id):
    return str((await db.collection_items.find_one({"card_id": card_id}))["_id"])


async def sell(client, sid, price, fees=None, shipping=None, quantity=1):
    r = await client.post(f"/api/collection/{sid}/remove", json={"quantity": quantity, "reason": "sold", "price": price, "fees": fees,
                                                                  "shipping_paid": shipping, "platform": "vinted", "date": "2026-11-20"})
    assert r.status_code == 200, r.text


async def test_worked_example_opening_line(db, client):
    op = await worked(db, client)
    ln = await line(client, "opening", op)
    assert (ln["cost"], ln["received"], ln["held_value"], ln["result"], ln["recovered_pct"]) == (8800, 0, 6500, -2300, 0.0)
    assert ln["copies"]["total"] == 2 and ln["copies"]["held_selling"] == 2 and ln["unpriced"] == 0
    # Charizard to Own and back to Selling: the link survives the moves
    cz = await stack_id(db, PULL)
    await client.post("/api/collection/move-ownership", json={"moves": [{"id": cz}], "to": "own"})
    ln = await line(client, "opening", op)
    assert ln["copies"]["held_own"] == 1 and ln["result"] == -2300
    await client.post("/api/collection/move-ownership", json={"moves": [{"id": cz}], "to": "selling"})
    await sell(client, cz, 7000, fees=700, shipping=300)               # net 60.00
    ln = await line(client, "opening", op)
    assert (ln["received"], ln["recovered_pct"], ln["remaining"], ln["held_value"], ln["result"]) == (6000, 68.2, 2800, 500, -2300)
    assert ln["copies"]["sold"] == 1 and ln["copies"]["held_selling"] == 1
    await sell(client, await stack_id(db, PIKA), 800)
    ln = await line(client, "opening", op)
    assert (ln["received"], ln["recovered_pct"], ln["remaining"], ln["held_value"], ln["result"]) == (6800, 77.3, 2000, 0, -2000)
    assert ln["copies"]["sold"] == 2 and ln["recovered"] is False


async def test_detail_lists_held_sold_and_given(db, client):
    op = await worked(db, client)
    await sell(client, await stack_id(db, PULL), 7000, fees=700, shipping=300)
    pk = await stack_id(db, PIKA)
    await client.post(f"/api/collection/{pk}/remove", json={"quantity": 1, "reason": "gifted"})
    d = (await client.get(f"/api/trade/ledger/opening/{op}")).json()
    assert [(x["name"], x["net"], x["quantity"]) for x in d["sold"]] == [("Charizard", 6000, 1)]
    assert [(x["reason"], x["quantity"]) for x in d["given"]] == [("gifted", 1)]
    assert d["copies"]["given"] == 1 and d["received"] == 6000 and d["held"] == []
    assert (await client.get("/api/trade/ledger/opening/nope")).status_code == 404
    assert (await client.get("/api/trade/ledger/zzz/1")).status_code == 422


async def test_unknown_box_cost_gives_no_result_but_shows_proceeds(db, client):
    s = await box(db, qty=1, cost=None)
    await store_scraped_points(db, PULL, [pt(6667)], day())
    r = await client.post(f"/api/collection/{s['id']}/open", json={"pulled": [{"card_id": PULL}]})
    ln = await line(client, "opening", r.json()["opening_id"])
    assert ln["cost"] is None and ln["result"] is None and ln["held_value"] == 6000
    await sell(client, await stack_id(db, PULL), 7000)
    ln = await line(client, "opening", r.json()["opening_id"])
    assert ln["received"] == 7000 and ln["result"] is None
    t = (await client.get("/api/trade/ledger")).json()["totals"]
    assert t["cost_unknown"] >= 1


async def test_pulled_copy_in_a_mixed_stack_sells_untracked_first(db, client):
    op = await worked(db, client)
    cz = await stack_id(db, PULL)
    await db.collection_items.update_one({"_id": ObjectId(cz)}, {"$inc": {"quantity": 2}})     # 2 added by hand + 1 pulled
    await sell(client, cz, 1000, quantity=2)
    ln = await line(client, "opening", op)
    assert ln["received"] == 0 and ln["copies"]["held_selling"] == 2         # sold the untracked ones: no recovery claimed
    await sell(client, cz, 7000)
    assert (await line(client, "opening", op))["received"] == 7000


async def test_bundle_line_follows_a_card_that_joined_another_stack(db, client):
    a = await ncard(db, "1", 1000)
    first = await client.post("/api/collection/bundles/purchase", json={"new_items": [new(a, 1)], "total": 700, "ownership": "selling"})
    r = await client.post("/api/collection/bundles/purchase", json={"new_items": [new(a, 2), new(await ncard(db, "2", 3000))],
                                                                    "total": 4000, "ownership": "selling"})
    bid = r.json()["id"]
    ln = await line(client, "bundle", bid)
    assert ln["cost"] == 4000 and ln["copies"]["total"] == 3 and ln["copies"]["held_selling"] == 3
    await sell(client, str((await db.collection_items.find_one({"card_id": a}))["_id"]), 2000, quantity=3)   # untracked first, then the oldest origin
    first_ln = await line(client, "bundle", first.json()["id"])
    second = await line(client, "bundle", bid)
    assert first_ln["copies"]["sold"] == 1 and first_ln["received"] == 2000       # the older bundle's copy leaves first
    assert second["copies"]["sold"] == 2 and second["received"] == 4000


async def test_item_line_counts_only_copies_without_an_origin(db, client):
    a = await ncard(db, "1", 1000)
    await client.post("/api/collection", json={"card_id": a, "quantity": 3, "condition": "NM", "ownership": "selling",
                                               "acquired": {"type": "purchased", "price": 500, "currency": "EUR"}})
    items = (await client.get("/api/trade/ledger", params={"kind": "item"})).json()["items"]
    [it] = items
    assert it["cost"] == 1500 and it["copies"]["held_selling"] == 3 and it["currency"] == "EUR"
    await sell(client, str((await db.collection_items.find_one({}))["_id"]), 900, quantity=3)
    [it] = (await client.get("/api/trade/ledger", params={"kind": "item"})).json()["items"]
    assert it["received"] == 2700 and it["recovered"] is True and it["result"] == 1200 and it["recovered_pct"] == 180.0


async def test_opened_box_is_not_an_item_line_and_filters_work(db, client):
    op = await worked(db, client)
    kinds = [i["line"] for i in (await client.get("/api/trade/ledger")).json()["items"]]
    assert kinds.count("opening") == 1 and kinds.count("item") == 1      # the second, still sealed box
    assert (await client.get("/api/trade/ledger", params={"status": "recovered"})).json()["total_lines"] == 0
    assert (await client.get("/api/trade/ledger", params={"q": "30th nothing"})).json()["total_lines"] == 0
    assert (await client.get("/api/trade/ledger", params={"since": "2027-01-01"})).json()["total_lines"] == 0


async def test_non_eur_cost_is_listed_apart(db, client):
    s = await box(db, qty=1, cost=1000)
    await db.collection_items.update_one({"_id": ObjectId(s["id"])}, {"$set": {"acquired.currency": "USD"}})
    await client.post(f"/api/collection/{s['id']}/open", json={"pulled": [{"card_id": PULL}]})
    t = (await client.get("/api/trade/ledger")).json()["totals"]
    assert t["currency_other"] == {"USD": 1000} and t["cost"] == 0


async def test_stack_and_exit_rows_carry_origin_labels(db, client):
    op = await worked(db, client)
    items = (await client.get("/api/collection", params={"kind": "singles", "page_size": 50})).json()["items"]
    [cz] = [i for i in items if i["card_id"] == PULL]
    assert cz["origins"][0]["id"] == op and cz["origins"][0]["label"] and cz["origins"][0]["cost"] == 8800
    await sell(client, await stack_id(db, PULL), 7000)
    ex = (await client.get("/api/trade/sold")).json()["items"]
    assert ex[0]["origins"][0]["label"] == cz["origins"][0]["label"]
