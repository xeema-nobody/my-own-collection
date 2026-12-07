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


NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


async def card(db, n="1", **extra):
    cid = f"pokemon:a-{n}"
    if not await db.cards.find_one({"_id": cid}):
        await db.cards.insert_one({**make_card("a", n), **extra})
    return cid


async def stack(db, n="1", qty=1, acq=None, **extra):
    cid = await card(db, n)
    r = await db.collection_items.insert_one({"stack_key": f"k{n}{qty}{id(acq)}", "card_id": cid, "variant": None, "language": "en", "condition": "NM",
                                              "grading": None, "quantity": qty, "acquired": acq, "created_at": NOW, **extra})
    return str(r.inserted_id)


def acq(price=1000, type="purchased", date="2026-10-05", source="cardmarket", currency="EUR", **x):
    return {"type": type, "price": price, "currency": currency, "date": date, "source": source, **x}


async def exit_row(db, n="1", reason="sold", qty=1, a=None, total=None, net=None, date="2026-11-10", platform="vinted", realised=None):
    cid = await card(db, n)
    await db.collection_exits.insert_one({"game": "pokemon", "card_id": cid, "quantity": qty, "reason": reason, "acquired": a, "total": total,
                                          "price": None if total is None else total // qty, "currency": "EUR", "date": date, "created_at": NOW,
                                          "platform": platform, "net": net, "realised": realised})


async def test_owned_stack_with_cost_is_a_purchase(db, client):
    await stack(db, qty=2, acq=acq(1500))
    r = (await client.get("/api/trade/purchases")).json()
    assert r["total_lines"] == 1
    line = r["items"][0]
    assert line["total"] == 3000 and line["unit_price"] == 1500 and line["status"] == "owned" and line["source"] == "cardmarket"
    assert r["totals"]["spent"] == 3000


async def test_free_and_no_cost_are_not_purchases_and_never_zero(db, client):
    await stack(db, "1", acq=acq(0, type="pulled"))
    await stack(db, "2", acq=None)
    await stack(db, "3", acq=acq(None))
    assert (await client.get("/api/trade/purchases")).json()["items"] == []
    rep = (await client.get("/api/trade/report")).json()
    assert rep["spent"] == 0 and rep["free_count"] == 1 and rep["no_cost_count"] == 2


async def test_exit_snapshot_cost_counts_and_report_adds_up(db, client):
    await stack(db, "1", qty=1, acq=acq(1000))                                   # owned at cost 1000
    await exit_row(db, "2", "sold", a=acq(2000), total=3500, net=3300, realised=1300)   # bought 2000 sold, received 3300
    await exit_row(db, "3", "gifted", a=acq(500), date="2026-11-11")             # unrecovered 500
    rep = (await client.get("/api/trade/report")).json()
    assert rep["spent"] == 3500 and rep["owned_at_cost"] == 1000 and rep["exits_cost"] == 2500
    assert rep["spent"] == rep["owned_at_cost"] + rep["exits_cost"]
    assert rep["received"] == 3300 and rep["net_cash"] == 3300 - 3500 and rep["realised"] == 1300 and rep["unrecovered"] == 500
    assert rep["by_platform"] == {"vinted": 3300} and rep["by_kind"] == {"single": 3500}


async def test_sold_without_net_is_computed_on_read(db, client):
    await exit_row(db, "1", "sold", a=acq(100), total=900, net=None)
    await db.collection_exits.update_one({}, {"$set": {"fees": 100, "shipping_paid": 50}})
    assert (await client.get("/api/trade/report")).json()["received"] == 750


async def test_bundle_purchase_is_one_grouped_line_with_exact_total(db, client):
    bid = ObjectId()
    await db.collection_bundles.insert_one({"_id": bid, "game": "pokemon", "kind": "purchase", "total": 1000, "currency": "EUR", "date": "2026-11-01",
                                            "source": "vinted", "members": [], "created_at": NOW})
    await stack(db, "1", acq=acq(333, bundle_id=str(bid), source="vinted", date="2026-11-01"))
    await stack(db, "2", acq=acq(667, bundle_id=str(bid), source="vinted", date="2026-11-01"))
    r = (await client.get("/api/trade/purchases")).json()
    assert r["total_lines"] == 1 and r["items"][0]["line"] == "bundle" and r["items"][0]["total"] == 1000
    assert len(r["items"][0]["members"]) == 2 and r["totals"]["spent"] == 1000


async def test_weighted_merge_stack_uses_its_average(db, client):
    await stack(db, qty=3, acq=acq(1333))
    assert (await client.get("/api/trade/report")).json()["spent"] == 3999


async def test_other_currency_listed_apart(db, client):
    await stack(db, "1", acq=acq(1000, currency="USD"))
    rep = (await client.get("/api/trade/report")).json()
    assert rep["spent"] == 0 and rep["currency_other"] == {"USD": 1000}


async def test_filters_period_kind_source_status_and_month_grouping(db, client):
    await stack(db, "1", acq=acq(1000, date="2026-09-03"))
    await stack(db, "2", acq=acq(2000, date="2026-10-04", source="vinted"))
    await db.cards.update_one({"_id": "pokemon:a-2"}, {"$set": {"kind": "sealed"}})
    f = lambda **p: client.get("/api/trade/purchases", params=p)
    assert (await f(since="2026-10-01")).json()["totals"]["spent"] == 2000
    assert (await f(until="2026-09-30")).json()["totals"]["spent"] == 1000
    assert (await f(kind="sealed")).json()["totals"]["spent"] == 2000
    assert (await f(source="VINTED")).json()["totals"]["spent"] == 2000
    assert (await f(status="sold")).json()["items"] == []
    assert (await f(q="zzz")).json()["items"] == []
    rep = (await client.get("/api/trade/report")).json()
    assert [m["month"] for m in rep["by_month"]] == ["2026-09", "2026-10"]
    assert (await client.get("/api/trade/report", params={"since": "2026-10-01"})).json()["spent"] == 2000


async def test_bad_params_rejected(db, client):
    assert (await client.get("/api/trade/purchases", params={"since": "yesterday"})).status_code == 422
    assert (await client.get("/api/trade/purchases", params={"kind": "x"})).status_code == 422
