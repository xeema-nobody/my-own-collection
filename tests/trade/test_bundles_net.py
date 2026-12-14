"""Step 18J: net money received = price - fees - shipping (docs/bundles.md 13.3 E6, 13.6 second half)."""
from datetime import datetime, timezone

import httpx
import pytest

from app.main import app
from app.services.trade import sale
from tests.trade.test_bundles_sale import body, stack

NOW = datetime.now(timezone.utc)


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def test_preview_net_fees_shipping_and_realised(db, client):
    a, b = await stack(db, "1", ask=2000, cost=1000), await stack(db, "2", ask=1000)
    pv = (await client.post("/api/collection/bundles/sale/preview", json=body([a, b], 1200, fees=50, shipping_paid=100))).json()
    assert pv["net"] == 1050 and pv["fees_total"] == 50 and pv["shipping_total"] == 100
    shares = [r["share"] for r in pv["items"]]
    assert shares == [800, 400]                                           # shares unchanged by fees
    assert sum(r["net"] for r in pv["items"]) == 1050
    r0 = pv["items"][0]
    assert r0["net"] == r0["share"] - r0["fees"] - r0["shipping_paid"]
    assert r0["realised"] == r0["share"] - r0["fees"] - r0["shipping_paid"] - 1000
    none = (await client.post("/api/collection/bundles/sale/preview", json=body([a, b], 1200))).json()
    assert none["net"] == 1200 and none["fees_total"] == 0 and none["shipping_total"] == 0
    assert [r["net"] for r in none["items"]] == [800, 400]


async def test_confirm_stores_net_on_bundle_exits_and_report(db, client):
    ids = [await stack(db, str(n), ask=300) for n in (1, 2, 3)]
    rec = (await client.post("/api/collection/bundles/sale", json=body(ids, 1200, fees=50, shipping_paid=100))).json()
    assert rec["net"] == 1050
    exits = [x async for x in db.collection_exits.find({"bundle_id": rec["id"]})]
    assert sum(x["net"] for x in exits) == 1050 and all(x["net"] == x["total"] - x["fees"] - x["shipping_paid"] for x in exits)
    api = (await client.get("/api/collection/exits")).json()
    assert sum(x["net"] for x in api) == 1050
    rep = (await client.get("/api/collection/sales/report")).json()["sold"]
    assert rep["net"] == 1050 and rep["revenue"] == 1200 and rep["fees"] == 50 and rep["shipping"] == 100
    ids2 = [await stack(db, str(n), ask=300) for n in (4, 5)]
    rec2 = (await client.post("/api/collection/bundles/sale", json=body(ids2, 700))).json()
    assert rec2["net"] == 700 and all(m["fees"] is None for m in rec2["members"])   # empty fees / shipping: net = total
    assert (await sale.report(db))["sold"]["net"] == 1750


async def test_old_rows_without_net_computed_on_read_and_only_eur(db, client):
    await db.collection_exits.insert_many([
        {"game": "pokemon", "card_id": "pokemon:a-9", "quantity": 2, "reason": "sold", "price": 300, "currency": "EUR",
         "fees": 40, "shipping_paid": 10, "created_at": NOW, "date": "2026-01-01"},                    # old: no total, no net
        {"game": "pokemon", "card_id": "pokemon:a-9", "quantity": 1, "reason": "sold", "price": 900, "currency": "USD",
         "fees": 100, "created_at": NOW, "date": "2026-01-01"},
        {"game": "pokemon", "card_id": "pokemon:a-9", "quantity": 1, "reason": "gifted", "price": None, "currency": "EUR",
         "created_at": NOW, "date": "2026-01-01"}])
    api = {x["currency"] + x["reason"]: x for x in (await client.get("/api/collection/exits")).json()}
    assert api["EURsold"]["net"] == 600 - 40 - 10 and api["USDsold"]["net"] == 800 and api["EURgifted"]["net"] is None
    rep = (await sale.report(db))["sold"]
    assert rep["net"] == 550 and rep["revenue"] == 600                                     # the USD row counts in neither


async def test_plain_sale_stores_net_and_gift_none(db, client):
    a = await stack(db, "1", qty=2, cost=100)
    await client.post(f"/api/collection/{a}/remove", json={"quantity": 1, "reason": "sold", "price": 450, "fees": 30, "shipping_paid": 20})
    await client.post(f"/api/collection/{a}/remove", json={"quantity": 1, "reason": "gifted"})
    rows = {x["reason"]: x for x in [r async for r in db.collection_exits.find({})]}
    assert rows["sold"]["net"] == 400 and rows["gifted"].get("net") is None
    nofee = await stack(db, "2")
    await client.post(f"/api/collection/{nofee}/remove", json={"reason": "sold", "price": 450})
    assert (await db.collection_exits.find_one({"card_id": "pokemon:a-2"}))["net"] == 450
    unpriced = await stack(db, "3")
    await client.post(f"/api/collection/{unpriced}/remove", json={"reason": "sold"})
    assert (await db.collection_exits.find_one({"card_id": "pokemon:a-3"}))["net"] is None


async def test_exits_card_id_filter(db, client):
    a, b = await stack(db, "1", qty=2), await stack(db, "2")
    await client.post(f"/api/collection/{a}/remove", json={"reason": "sold", "price": 100})
    await client.post(f"/api/collection/{b}/remove", json={"reason": "sold", "price": 200})
    await client.post(f"/api/collection/{a}/remove", json={"reason": "gifted"})
    allx = (await client.get("/api/collection/exits")).json()
    one = (await client.get("/api/collection/exits?card_id=pokemon:a-1")).json()
    assert len(allx) == 3 and len(one) == 2 and {x["card_id"] for x in one} == {"pokemon:a-1"}
