"""Step 18C: one price paid for several stacks, split into each stack's cost (docs/bundles.md 1.1, D7, D9)."""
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


async def stack(db, num, qty=1, value=None, cost=None, ownership=None, manual=None, kind=None):
    c = make_card("a", num, priced=False)
    if value:
        c["latest_price"] = {"pricecharting": {"market": {"raw": {"_": {"market": value, "currency": "EUR"}}}}}
    if kind:
        c["kind"] = kind
    if manual is not None:
        c["manual_price"] = manual
    await db.cards.insert_one(c)
    doc = {"stack_key": f"k{num}", "card_id": c["_id"], "variant": None, "language": "en", "condition": "NM",
           "grading": None, "quantity": qty, "created_at": NOW}
    if cost is not None:
        doc["acquired"] = {"type": "purchased", "price": cost, "currency": "EUR"}
    if ownership:
        doc["ownership"] = ownership
    return str((await db.collection_items.insert_one(doc)).inserted_id)


def body(ids, total, **kw):
    return {"items": [i if isinstance(i, dict) else {"id": i} for i in ids], "total": total, **kw}


async def test_worked_example_25_20_20_paid_50(db, client):
    ids = [await stack(db, "1", value=2500), await stack(db, "2", value=2000), await stack(db, "3", value=2000)]
    pv = (await client.post("/api/collection/bundles/purchase/preview", json=body(ids, 5000))).json()
    assert pv["ok"] and [r["per_copy"] for r in pv["items"]] == [1923, 1539, 1538]
    assert pv["reference_total"] == 6500 and pv["adjustment"] == 1500 and pv["adjustment_pct"] == 23.1
    assert pv["rounding"] == 0 and pv["replaces"] == 0
    assert (await db.collection_items.find_one({"stack_key": "k1"})).get("acquired") is None   # preview writes nothing
    r = await client.post("/api/collection/bundles/purchase", json=body(ids, 5000, source="Vinted seller", date="2026-12-01", note="3 for 50"))
    assert r.status_code == 201
    rec = r.json()
    assert [m["share"] for m in rec["members"]] == [1923, 1539, 1538] and rec["kind"] == "purchase" and rec["total"] == 5000
    a = (await db.collection_items.find_one({"stack_key": "k1"}))["acquired"]
    assert a["price"] == 1923 and a["type"] == "purchased" and a["bundle_id"] == rec["id"] and a["source"] == "Vinted seller"
    assert a["date"] == "2026-12-01" and a["currency"] == "EUR"
    costs = [(await db.collection_items.find_one({"stack_key": f"k{n}"}))["acquired"]["price"] for n in (1, 2, 3)]
    assert costs == [1923, 1539, 1538] and sum(costs) == 5000


async def test_pl_uses_the_new_cost_and_cache_is_bumped(db, client):
    a, b = await stack(db, "1", value=2500), await stack(db, "2", value=2000)
    before = (await client.get("/api/collection")).json()   # warms the valuation cache
    assert all(i["cost"] is None for i in before["items"])
    await client.post("/api/collection/bundles/purchase", json=body([a, b], 3000))
    after = {i["id"]: i for i in (await client.get("/api/collection")).json()["items"]}
    assert after[a]["cost"] == 1667 and after[a]["pl"] == 2500 - 1667
    assert after[b]["cost"] == 1333 and after[b]["pl"] == 2000 - 1333


async def test_quantity_above_one_rounds_per_copy_and_reports_the_difference(db, client):
    a, b = await stack(db, "1", qty=3, value=1000), await stack(db, "2", value=1000)
    pv = (await client.post("/api/collection/bundles/purchase/preview", json=body([a, b], 1001))).json()
    ra, rb = pv["items"]
    assert ra["share"] == 751 and ra["per_copy"] == 250 and ra["rounding"] == 1   # 3 x 250 = 750, 1 cent not representable
    assert rb["share"] == 250 and rb["rounding"] == 0 and pv["rounding"] == 1
    rec = (await client.post("/api/collection/bundles/purchase", json=body([a, b], 1001))).json()
    assert rec["members"][0]["share"] == 751 and rec["members"][0]["per_copy"] == 250   # exact share kept in the record
    assert (await db.collection_items.find_one({"stack_key": "k1"}))["acquired"]["price"] == 250


async def test_existing_cost_replaced_logged_and_restorable(db, client):
    a, b = await stack(db, "1", value=1000, cost=400), await stack(db, "2", value=1000)
    pv = (await client.post("/api/collection/bundles/purchase/preview", json=body([a, b], 1000))).json()
    assert pv["replaces"] == 1 and pv["items"][0]["replaces"] == 400 and pv["items"][1]["replaces"] is None
    await client.post("/api/collection/bundles/purchase", json=body([a, b], 1000))
    hist = (await client.get(f"/api/collection/{a}/history")).json()
    assert hist[0]["action"] == "bundle" and hist[0]["before"]["price"] == 400 and hist[0]["after"]["price"] == 500
    r = await client.post(f"/api/collection/{a}/history/{hist[0]['id']}/restore")
    assert r.status_code == 200
    now = (await db.collection_items.find_one({"_id": ObjectId(a)}))["acquired"]
    assert now["price"] == 400 and now["bundle_id"] is None


async def test_manual_cost_edit_drops_the_bundle_mark(db, client):
    a, b = await stack(db, "1", value=1000), await stack(db, "2", value=1000)
    await client.post("/api/collection/bundles/purchase", json=body([a, b], 1000))
    assert (await db.collection_items.find_one({"_id": ObjectId(a)}))["acquired"]["bundle_id"]
    r = await client.patch(f"/api/collection/{a}", json={"acquired": {"price": 777}})
    assert r.status_code == 200
    assert (await db.collection_items.find_one({"_id": ObjectId(a)}))["acquired"]["bundle_id"] is None


async def test_manual_price_items_and_typed_weights_and_missing_weight(db, client):
    a = await stack(db, "1", kind="other", manual=3000)    # Others: the manual price is the reference
    b = await stack(db, "2")                               # nothing known
    pv = (await client.post("/api/collection/bundles/purchase/preview", json=body([a, b], 1000))).json()
    assert not pv["ok"] and pv["items"][0]["weight_source"] == "value" and pv["items"][1]["weight_source"] == "missing"
    assert pv["items"][1]["errors"][0]["code"] == 422 and pv["items"][0].get("share") is None
    assert (await client.post("/api/collection/bundles/purchase", json=body([a, b], 1000))).status_code == 422
    assert (await db.collection_items.find_one({"stack_key": "k1"})).get("acquired") is None
    assert await db.collection_bundles.count_documents({}) == 0
    ok = await client.post("/api/collection/bundles/purchase", json=body([a, {"id": b, "weight": 1000}], 1000))
    assert ok.status_code == 201 and [m["share"] for m in ok.json()["members"]] == [750, 250]
    assert ok.json()["members"][1]["weight_source"] == "manual"


async def test_own_rows_can_be_bought_in_a_bundle_and_premium_and_zero_total(db, client):
    a, b = await stack(db, "1", value=500, ownership="own"), await stack(db, "2", value=500)
    pv = (await client.post("/api/collection/bundles/purchase/preview", json=body([a, b], 2000))).json()
    assert pv["ok"] and pv["adjustment"] == -1000 and [r["share"] for r in pv["items"]] == [1000, 1000]
    z = await client.post("/api/collection/bundles/purchase", json=body([a, b], 0))
    assert z.status_code == 201 and (await db.collection_items.find_one({"stack_key": "k1"}))["acquired"]["price"] == 0


async def test_validation_duplicate_deleted_and_equal_split_of_typed_zeros(db, client):
    a, b = await stack(db, "1", value=500), await stack(db, "2", value=500)
    assert (await client.post("/api/collection/bundles/purchase/preview", json=body([a, a], 100))).status_code == 422
    assert (await client.post("/api/collection/bundles/purchase/preview", json=body([a], -5))).status_code == 422
    assert (await client.post("/api/collection/bundles/purchase", json=body([a, "bad-id"], 100))).status_code == 409
    z = (await client.post("/api/collection/bundles/purchase/preview",
                           json=body([{"id": a, "weight": 0}, {"id": b, "weight": 0}], 101))).json()
    assert z["ok"] and [r["share"] for r in z["items"]] == [51, 50]
    await db.collection_items.delete_one({"_id": ObjectId(b)})
    assert (await client.post("/api/collection/bundles/purchase", json=body([a, b], 100))).status_code == 409
    assert (await db.collection_items.find_one({"_id": ObjectId(a)})).get("acquired") is None
    assert (await client.get("/api/collection/bundles", params={"kind": "purchase"})).json() == []
