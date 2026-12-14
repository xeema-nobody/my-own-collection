"""Step 18B: sell several stacks as one bundle (docs/bundles.md sections 1.1, 5, 7)."""
from datetime import datetime, timezone

import httpx
import pytest
from bson import ObjectId

from app.main import app
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


NOW = datetime.now(timezone.utc)


async def stack(db, num, qty=1, cost=None, ask=None, ownership=None, copies_asks=None, variant=None, value=None):
    """One stack on its own card. `ask` = asking_base per copy (every copy listed); `copies_asks` {copy: ask}."""
    if not await db.cards.find_one({"_id": f"pokemon:a-{num}"}):
        c = make_card("a", num, priced=False)
        if value:   # our price per copy (raw, EUR) so the stack has a value
            c["latest_price"] = {"pricecharting": {"market": {"raw": {"_": {"market": value, "currency": "EUR"}}}}}
        await db.cards.insert_one(c)
    doc = {"stack_key": f"k{num}{variant or ''}{ownership or ''}", "card_id": f"pokemon:a-{num}", "variant": variant, "language": "en",
           "condition": "NM", "grading": None, "quantity": qty, "created_at": NOW}
    if cost is not None:
        doc["acquired"] = {"type": "purchased", "price": cost, "currency": "EUR"}
    if ownership:
        doc["ownership"] = ownership
    asks = copies_asks or ({c: ask for c in range(1, qty + 1)} if ask is not None else {})
    if asks:
        doc["sale"] = {"status": "listed", "copies": {str(c): "listed" for c in asks},
                       "listings": [{"platform": "vinted", "asking_price": a, "currency": "EUR", "asking_base": a, "copy": c}
                                    for c, a in asks.items()]}
    return str((await db.collection_items.insert_one(doc)).inserted_id)


def body(ids, total, **kw):
    items = [i if isinstance(i, dict) else {"id": i} for i in ids]
    return {"items": items, "total": total, **kw}


async def test_worked_example_20_10_sold_24(db, client):
    a, b = await stack(db, "1", ask=2000, cost=1000), await stack(db, "2", ask=1000)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, b], 2400))).json()
    assert pv["ok"] and [r["share"] for r in pv["items"]] == [1600, 800]
    assert pv["reference_total"] == 3000 and pv["adjustment"] == 600 and pv["adjustment_pct"] == 20.0
    assert [r["weight_source"] for r in pv["items"]] == ["listing", "listing"]
    assert pv["items"][0]["realised"] == 600 and pv["items"][1]["realised"] is None   # cost known only on the first
    assert await db.collection_exits.count_documents({}) == 0 and await db.collection_bundles.count_documents({}) == 0


async def test_four_cards_13_50_sold_12_00_creates_four_exits_and_one_bundle(db, client):
    ids = [await stack(db, str(n), ask=a) for n, a in enumerate([300, 300, 450, 300], 1)]
    r = await client.post("/api/collection/bundles/sale", json=body(ids, 1200, platform="vinted", fees=100, shipping_paid=50, note="offer 10, counter 12"))
    assert r.status_code == 201
    rec = r.json()
    assert [m["share"] for m in rec["members"]] == [267, 267, 400, 266] and rec["total"] == 1200 and rec["adjustment"] == 150
    exits = [x async for x in db.collection_exits.find({"bundle_id": rec["id"]})]
    assert len(exits) == 4 and sum(x["total"] for x in exits) == 1200
    assert sum(x["fees"] for x in exits) == 100 and sum(x["shipping_paid"] for x in exits) == 50
    assert all(x["reason"] == "sold" and x["platform"] == "vinted" and x["note"] == "offer 10, counter 12" for x in exits)
    assert abs(sum(x["bundle_share"] for x in exits) - 1) < 1e-4
    assert await db.collection_items.count_documents({}) == 0   # whole stacks sold
    assert all(m["exit_id"] for m in rec["members"])
    got = (await client.get(f"/api/collection/bundles/{rec['id']}")).json()
    assert got["members"][2]["name"] and len((await client.get("/api/collection/bundles")).json()) == 1


async def test_realised_per_row_uses_exact_total(db, client):
    a, b = await stack(db, "1", ask=2000, cost=1000), await stack(db, "2", ask=1000, cost=300)
    r = (await client.post("/api/collection/bundles/sale", json=body([a, b], 2400, fees=30))).json()
    assert r["realised"] == (1600 - 1000 - 20) + (800 - 300 - 10)
    rows = [x async for x in db.collection_exits.find({})]
    assert sorted(x["realised"] for x in rows) == [490, 580]


async def test_multi_copy_stack_total_exact_price_rounded(db, client):
    a = await stack(db, "1", qty=3, ask=500, cost=100)
    b = await stack(db, "2", ask=500)
    rec = (await client.post("/api/collection/bundles/sale", json=body([a, b], 1000))).json()
    assert [m["share"] for m in rec["members"]] == [750, 250]
    ex = await db.collection_exits.find_one({"quantity": 3})
    assert ex["total"] == 750 and ex["price"] == 250 and ex["realised"] == 750 - 300
    ex2 = await db.collection_exits.find_one({"quantity": 1})
    assert ex2["total"] == 250
    # a share that does not divide by the quantity: total stays exact, price rounded
    c = await stack(db, "3", qty=3, ask=100)
    d = await stack(db, "4", ask=100)
    await client.post("/api/collection/bundles/sale", json=body([c, d], 1001))
    e = await db.collection_exits.find_one({"card_id": "pokemon:a-3"})
    assert e["total"] == 751 and e["price"] == 250


async def test_partial_quantity_and_copy_level(db, client):
    a = await stack(db, "1", qty=4, copies_asks={1: 100, 2: 200, 3: 300, 4: 400})
    b = await stack(db, "2", qty=2, ask=500)
    pv = (await client.post("/api/collection/bundles/sale/preview",
                            json=body([{"id": a, "copy": 2}, {"id": b, "quantity": 1}], 600))).json()
    assert pv["ok"] and pv["items"][0]["weight"] == 200 and pv["items"][0]["quantity"] == 1   # that copy's own listing
    assert [r["share"] for r in pv["items"]] == [171, 429]
    # no copies named: the published copies first (all four are), lowest numbers: average of 100 and 200
    pv2 = (await client.post("/api/collection/bundles/sale/preview", json=body([{"id": a, "quantity": 2}], 100))).json()
    assert pv2["items"][0]["weight"] == 150 and pv2["items"][0]["quantity"] == 2
    r = await client.post("/api/collection/bundles/sale", json=body([{"id": a, "copy": 2}, {"id": b, "quantity": 1}], 600))
    assert r.status_code == 201
    left = await db.collection_items.find_one({"card_id": "pokemon:a-1"})
    assert left["quantity"] == 3
    left_b = await db.collection_items.find_one({"card_id": "pokemon:a-2"})
    assert left_b["quantity"] == 1


async def test_value_weight_manual_weight_and_missing_weight(db, client):
    a = await stack(db, "1", qty=2, value=1000)          # no listing -> our value per copy
    b = await stack(db, "2", value=500)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, b], 500))).json()
    assert [r["weight_source"] for r in pv["items"]] == ["value", "value"] and [r["weight"] for r in pv["items"]] == [1000, 500]
    assert [r["share"] for r in pv["items"]] == [400, 100]   # whole stack of 2 weighs 2000, the other 500
    unpriced = make_card("u", "9", priced=False)
    await db.cards.insert_one(unpriced)
    u = str((await db.collection_items.insert_one({
        "stack_key": "ku", "card_id": unpriced["_id"], "variant": None, "language": "en", "condition": "NM",
        "grading": None, "quantity": 1, "created_at": NOW})).inserted_id)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, u], 500))).json()
    assert not pv["ok"] and pv["items"][1]["weight_source"] == "missing" and pv["items"][1]["errors"][0]["code"] == 422
    assert pv["items"][0].get("share") is None   # no shares until every weight is known
    assert (await client.post("/api/collection/bundles/sale", json=body([a, u], 500))).status_code == 422
    assert await db.collection_exits.count_documents({}) == 0 and await db.collection_items.count_documents({}) == 3
    ok = (await client.post("/api/collection/bundles/sale", json=body([a, {"id": u, "weight": 700}], 500))).json()
    assert ok["members"][1]["weight_source"] == "manual" and sum(m["share"] for m in ok["members"]) == 500


async def test_all_typed_zero_equal_split_and_zero_total_and_premium(db, client):
    a, b, c = await stack(db, "1"), await stack(db, "2"), await stack(db, "3")
    pv = (await client.post("/api/collection/bundles/sale/preview",
                            json=body([{"id": i, "weight": 0} for i in (a, b, c)], 100))).json()
    assert pv["ok"] and pv["equal_split"] and [r["share"] for r in pv["items"]] == [34, 33, 33]
    # total larger than the reference: premium, exact
    d, e = await stack(db, "4", ask=1000), await stack(db, "5", ask=500)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([d, e], 3000))).json()
    assert [r["share"] for r in pv["items"]] == [2000, 1000] and pv["adjustment"] == -1500
    # total 0 (gift-like): allowed, realised negative when the cost is known
    f = await stack(db, "6", ask=100, cost=400)
    g = await stack(db, "7", ask=100)
    r = await client.post("/api/collection/bundles/sale", json=body([f, g], 0))
    assert r.status_code == 201 and r.json()["realised"] == -400


async def test_one_item_allowed_duplicate_rejected(db, client):
    a = await stack(db, "1", ask=500)
    assert (await client.post("/api/collection/bundles/sale/preview", json=body([a, a], 100))).status_code == 422
    assert (await client.post("/api/collection/bundles/sale", json=body([a], 450))).status_code == 201
    assert (await client.post("/api/collection/bundles/sale/preview", json=body([], 100))).status_code == 422
    assert (await client.post("/api/collection/bundles/sale/preview", json=body([a], -1))).status_code == 422


async def test_guards_own_reserved_missing_nothing_written(db, client):
    a = await stack(db, "1", ask=500)
    own_id = await stack(db, "2", ask=500, ownership="own")
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, own_id], 700))).json()
    assert not pv["ok"] and pv["errors"][0]["code"] == 422 and "own" in pv["errors"][0]["msg"]
    assert (await client.post("/api/collection/bundles/sale", json=body([a, own_id], 700))).status_code == 422
    # reserved by a deck
    r_id = await stack(db, "3", qty=2, ask=500)
    await db.decks.insert_one({"game": "pokemon", "name": "d", "cards": [{"stack_id": r_id, "quantity": 2}]})
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, r_id], 700))).json()
    assert not pv["ok"] and pv["errors"][0]["code"] == 409 and "reserved" in pv["errors"][0]["msg"]
    assert (await client.post("/api/collection/bundles/sale", json=body([a, r_id], 700))).status_code == 409
    # stack gone between preview and confirm
    await db.collection_items.delete_one({"card_id": "pokemon:a-1"})
    assert (await client.post("/api/collection/bundles/sale", json=body([a, r_id], 700))).status_code == 409
    assert (await client.post("/api/collection/bundles/sale", json=body(["nope"], 700))).status_code == 409
    assert await db.collection_exits.count_documents({}) == 0 and await db.collection_bundles.count_documents({}) == 0
    assert await db.collection_items.count_documents({}) == 2   # untouched


async def test_double_confirm_fails_cleanly(db, client):
    a, b = await stack(db, "1", ask=500), await stack(db, "2", ask=500)
    assert (await client.post("/api/collection/bundles/sale", json=body([a, b], 800))).status_code == 201
    assert (await client.post("/api/collection/bundles/sale", json=body([a, b], 800))).status_code == 409
    assert await db.collection_bundles.count_documents({}) == 1 and await db.collection_exits.count_documents({}) == 2


async def test_cost_in_other_currency_realised_none_and_delist_hint(db, client):
    a = await stack(db, "1", ask=500, cost=100)
    await db.collection_items.update_one({"_id": ObjectId(a)}, {"$set": {"acquired.currency": "USD"}})
    await db.collection_items.update_one({"_id": ObjectId(a)}, {"$push": {"sale.listings": {
        "platform": "cardmarket", "asking_price": 600, "currency": "EUR", "asking_base": 600, "copy": 1}}})
    b = await stack(db, "2", ask=500)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, b], 900, platform="vinted"))).json()
    assert pv["items"][0]["realised"] is None and pv["delist"] == ["cardmarket"]
    r = (await client.post("/api/collection/bundles/sale", json=body([a, b], 900, platform="vinted"))).json()
    assert r["delist"] == ["cardmarket"] and r["realised"] is None


async def test_report_counts_bundle_once_with_exact_total_old_exits_unchanged(db, client):
    # an old exit without `total`
    await db.collection_exits.insert_one({"game": "pokemon", "card_id": "pokemon:a-9", "quantity": 2, "reason": "sold",
                                          "price": 300, "currency": "EUR", "created_at": NOW, "date": "2026-01-01"})
    ids = [await stack(db, str(n), ask=300) for n in (1, 2, 3, 4)]
    await client.post("/api/collection/bundles/sale", json=body(ids, 1200))
    from app.services.trade import sale
    rep = (await sale.report(db))["sold"]
    assert rep["sales"] == 2 and rep["bundles"] == 1 and rep["cards"] == 6
    assert rep["revenue"] == 600 + 1200
    assert rep["realised"] is None and rep["realised_known"] == 0   # no cost anywhere
    # a bundle where one row has a known cost counts as one known sale; realised sums the known rows
    c1, c2 = await stack(db, "5", ask=500, cost=100), await stack(db, "6", ask=500)
    await client.post("/api/collection/bundles/sale", json=body([c1, c2], 800))
    rep = (await sale.report(db))["sold"]
    assert rep["sales"] == 3 and rep["bundles"] == 2 and rep["realised_known"] == 1 and rep["realised"] == 400 - 100


async def test_normal_sale_row_gets_total_and_exits_api_shows_bundle_fields(db, client):
    a = await stack(db, "1", qty=2, cost=100)
    r = await client.post(f"/api/collection/{a}/remove", json={"quantity": 2, "reason": "sold", "price": 450})
    assert r.json()["realised"] == 900 - 200
    ex = (await client.get("/api/collection/exits")).json()[0]
    assert ex["total"] == 900 and ex["bundle_id"] is None
