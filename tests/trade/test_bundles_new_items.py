"""Step 22D-22G: Buy a bundle = add and price new cards in one purchase (docs/copy-condition-and-bundle-add.md section 7)."""
from decimal import Decimal

import httpx
import pytest
from bson import ObjectId

from app.db.models import BundlePurchaseIn
from app.main import app
from app.services.trade import bundles as b
from tests.conftest import make_card
from tests.trade.test_bundles_purchase import stack

PREVIEW, BUY = "/api/collection/bundles/purchase/preview", "/api/collection/bundles/purchase"


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def ncard(db, num, value=None, **extra):
    """A catalog card of set `a` that we do not own; `value` = raw market cents, none = no price at all."""
    c = make_card("a", num, priced=False)
    if value:
        c["latest_price"] = {"pricecharting": {"market": {"raw": {"_": {"market": value, "currency": "EUR"}}}}}
    await db.cards.insert_one({**c, **extra})
    return c["_id"]


def new(cid, qty=1, **kw):
    return {"card_id": cid, "quantity": qty, **kw}


def req(rows, **kw):
    return {"new_items": rows, **kw}


async def stacks(db):
    return [d async for d in db.collection_items.find().sort("card_id", 1)]


# ---- 22D: pure maths + validators --------------------------------------------------------

def test_percent_to_total_half_up_integer_maths():
    assert b.percent_to_total(2000, 70) == 1400
    assert b.percent_to_total(2000, Decimal("70.5")) == 1410
    assert b.percent_to_total(1001, 50) == 501           # 500.5 -> 501 (half up)
    assert b.percent_to_total(1, Decimal("49.9")) == 0 and b.percent_to_total(1, 50) == 1
    assert b.percent_to_total(6500, Decimal("76.9")) == 4999     # 4998.5 -> 4999


def test_pct_of_one_decimal_half_up():
    assert b.pct_of(1923, 2500) == 76.9 and b.pct_of(1539, 2000) == 77.0 and b.pct_of(1538, 2000) == 76.9
    assert b.pct_of(175, 400) == 43.8 and b.pct_of(525, 600) == 87.5
    assert b.pct_of(5, None) is None and b.pct_of(5, 0) is None


def test_model_validators():
    ok = {"new_items": [{"card_id": "x"}], "total": 100}
    assert BundlePurchaseIn(**ok).ownership == "own"
    assert BundlePurchaseIn(new_items=[{"card_id": "x"}], percent=70).percent == Decimal(70)
    for bad in ({"new_items": [{"card_id": "x"}]},                                   # neither
                {**ok, "percent": 50},                                                # both
                {"total": 100},                                                       # no cards
                {"new_items": [{"card_id": "x", "quantity": 0}], "total": 1},
                {"new_items": [{"card_id": "x", "quantity": 100}], "total": 1},
                {"new_items": [{"card_id": "x"}], "percent": 1001},
                {"new_items": [{"card_id": "x"}], "percent": -1},
                {"new_items": [{"card_id": "x"}] * 101, "total": 1},
                {**ok, "ownership": "lost"}):
        with pytest.raises(ValueError):
            BundlePurchaseIn(**bad)


async def test_worked_example_1_percent_70(db, client):
    ids = [await ncard(db, "1", 1000), await ncard(db, "2", 500), await ncard(db, "3", 500)]
    pv = (await client.post(PREVIEW, json=req([new(c) for c in ids], percent=70))).json()
    assert pv["ok"] and pv["total"] == 1400 and pv["reference_total"] == 2000 and pv["percent"] == 70.0
    assert [r["share"] for r in pv["items"]] == [700, 350, 350] and [r["per_copy"] for r in pv["items"]] == [700, 350, 350]
    assert [r["market_pct"] for r in pv["items"]] == [70.0, 70.0, 70.0]
    same = (await client.post(PREVIEW, json=req([new(c) for c in ids], total=1400))).json()
    assert [r["share"] for r in same["items"]] == [700, 350, 350] and same["percent"] == 70.0


async def test_worked_example_2_step18_numbers(db, client):
    ids = [await ncard(db, "1", 2500), await ncard(db, "2", 2000), await ncard(db, "3", 2000)]
    pv = (await client.post(PREVIEW, json=req([new(c) for c in ids], total=5000))).json()
    assert [r["share"] for r in pv["items"]] == [1923, 1539, 1538] and sum(r["share"] for r in pv["items"]) == 5000
    assert [r["market_pct"] for r in pv["items"]] == [76.9, 77.0, 76.9] and pv["percent"] == 76.9
    assert pv["adjustment"] == 1500 and pv["reference_total"] == 6500


async def test_worked_example_3_quantity(db, client):
    a, c = await ncard(db, "1", 200), await ncard(db, "2", 400)
    pv = (await client.post(PREVIEW, json=req([new(a, 3), new(c, 1)], total=700))).json()
    assert [r["share"] for r in pv["items"]] == [420, 280] and [r["per_copy"] for r in pv["items"]] == [140, 280]
    assert pv["rounding"] == 0
    pv = (await client.post(PREVIEW, json=req([new(a, 3), new(c, 1)], total=701))).json()
    assert [r["share"] for r in pv["items"]] == [421, 280] and pv["items"][0]["per_copy"] == 140
    assert pv["items"][0]["rounding"] == 1 and pv["rounding"] == 1


async def test_worked_example_4_typed_weight(db, client):
    a, c = await ncard(db, "1", 200), await ncard(db, "2", 400)
    pv = (await client.post(PREVIEW, json=req([new(a, 3), new(c, 1, weight=200)], total=700))).json()
    assert pv["reference_total"] == 800 and [r["share"] for r in pv["items"]] == [525, 175]
    assert [r["per_copy"] for r in pv["items"]] == [175, 175] and pv["items"][1]["weight_source"] == "manual"
    assert [r["market_pct"] for r in pv["items"]] == [87.5, 43.8] and pv["percent"] == 87.5     # against OUR value (600 / 400)


# ---- 22E: plan / preview ----------------------------------------------------------------------

async def test_preview_writes_nothing_and_reports_counts_and_row_fields(db, client):
    c = await ncard(db, "1", 1000)
    pv = (await client.post(PREVIEW, json=req([new(c, 2, condition="LP", language="ja", key="row1")], total=1000))).json()
    r = pv["items"][0]
    assert r["new"] and r["key"] == "row1" and r["ownership"] == "own" and r["joins"] is None and r["market"] == 1000
    assert r["condition"] == "LP" and r["name"] and pv["new_count"] == 1 and pv["joins_count"] == 0 and pv["ownership"] == "own"
    assert await db.collection_items.count_documents({}) == 0 and await db.collection_bundles.count_documents({}) == 0


@pytest.mark.parametrize("make", ["missing", "sealed", "other"])
async def test_unknown_sealed_and_other_cards_are_row_errors(db, client, make, code=422):
    ok = await ncard(db, "9", 100)
    if make == "missing":
        bad = "pokemon:nope-1"
    else:
        bad = await ncard(db, "8", 100, kind=make)
    pv = (await client.post(PREVIEW, json=req([new(ok), new(bad)], total=100))).json()
    assert not pv["ok"] and any(e["id"] and e["code"] == code for e in pv["errors"])
    assert (await client.post(BUY, json=req([new(ok), new(bad)], total=100))).status_code == 422
    assert await db.collection_items.count_documents({}) == 0 and await db.collection_bundles.count_documents({}) == 0


async def test_duplicate_rows_and_duplicate_keys_are_422(db, client):
    c = await ncard(db, "1", 100)
    pv = (await client.post(PREVIEW, json=req([new(c), new(c)], total=100))).json()
    assert not pv["ok"] and "duplicate row" in pv["errors"][0]["msg"]
    ok = (await client.post(PREVIEW, json=req([new(c), new(c, condition="EX")], total=100))).json()
    assert ok["ok"]                                              # another condition = another stack
    assert (await client.post(PREVIEW, json=req([new(c, key="k"), new(c, condition="EX", key="k")], total=100))).status_code == 422


async def test_row_without_price_blocks_until_typed(db, client):
    a, c = await ncard(db, "1", 100), await ncard(db, "2")
    pv = (await client.post(PREVIEW, json=req([new(a), new(c)], total=100))).json()
    assert not pv["ok"] and pv["items"][1]["weight_source"] == "missing" and pv["items"][1]["market"] is None
    assert pv["items"][1]["errors"][0]["code"] == 422 and pv["total"] is None
    typed = (await client.post(PREVIEW, json=req([new(a), new(c, weight=100)], total=100))).json()
    assert typed["ok"] and typed["items"][1]["market_pct"] is None        # typed weight, but no market to compare


async def test_all_zero_prices_need_typing_and_equal_split_of_typed_zeros(db, client):
    a, c = await ncard(db, "1"), await ncard(db, "2")
    z = (await client.post(PREVIEW, json=req([new(a, weight=0), new(c, weight=0)], total=101))).json()
    assert z["ok"] and [r["share"] for r in z["items"]] == [51, 50]


async def test_percent_zero_and_total_zero_make_free_cards(db, client):
    a, c = await ncard(db, "1", 1000), await ncard(db, "2", 500)
    r = await client.post(BUY, json=req([new(a), new(c)], percent=0))
    assert r.status_code == 201 and r.json()["total"] == 0
    got = await stacks(db)
    assert [d["acquired"]["price"] for d in got] == [0, 0]                # free, not None


async def test_joins_info_same_side_and_other_side(db, client):
    c = await ncard(db, "1", 1000)
    await client.post("/api/collection", json={"card_id": c, "condition": "NM", "quantity": 2})          # selling twin
    own_pv = (await client.post(PREVIEW, json=req([new(c)], total=500))).json()                          # default own: no twin there
    assert own_pv["items"][0]["joins"] is None and own_pv["joins_count"] == 0
    sell_pv = (await client.post(PREVIEW, json=req([new(c)], total=500, ownership="selling"))).json()
    j = sell_pv["items"][0]["joins"]
    assert j["quantity"] == 2 and j["stack_id"] and sell_pv["joins_count"] == 1


async def test_joining_a_stack_that_is_also_listed_in_items_is_refused(db, client):
    c = await ncard(db, "1", 1000)
    sid = (await client.post("/api/collection", json={"card_id": c, "condition": "NM", "quantity": 1})).json()["id"]
    pv = (await client.post(PREVIEW, json={"items": [{"id": sid}], "new_items": [new(c)], "total": 100, "ownership": "selling"})).json()
    assert not pv["ok"] and any("also in the bundle" in e["msg"] for e in pv["errors"])


# ---- 22F: apply ---------------------------------------------------------------------------------

async def test_buy_three_new_cards_for_14_goes_to_own_by_default(db, client):
    ids = [await ncard(db, "1", 1000), await ncard(db, "2", 500), await ncard(db, "3", 500)]
    r = await client.post(BUY, json=req([new(c) for c in ids], percent=70, source="Vinted seller", date="2026-12-01", note="3 for 14"))
    assert r.status_code == 201, r.text
    rec = r.json()
    assert rec["kind"] == "purchase" and rec["total"] == 1400 and rec["status"] == "ok" and rec["ownership"] == "own"
    assert [m["created"] for m in rec["members"]] == [True] * 3 and [m["merged"] for m in rec["members"]] == [False] * 3
    assert [m["share"] for m in rec["members"]] == [700, 350, 350] and all(m["ownership"] == "own" and not m["conflict"] for m in rec["members"])
    got = await stacks(db)
    assert [d["ownership"] for d in got] == ["own"] * 3 and [d["acquired"]["price"] for d in got] == [700, 350, 350]
    assert all(d["acquired"]["bundle_id"] == rec["id"] and d["acquired"]["type"] == "purchased"
               and d["acquired"]["source"] == "Vinted seller" and d["acquired"]["date"] == "2026-12-01" for d in got)
    assert [m["stack_id"] for m in rec["members"]] == [str(d["_id"]) for d in got]
    assert await db.collection_bundles.count_documents({"kind": "purchase"}) == 1
    # Own scope shows them, Selling does not
    own_rows = (await client.get("/api/collection", params={"ownership": "own", "page_size": 50})).json()["items"]
    assert len(own_rows) == 3
    assert (await client.get("/api/collection", params={"ownership": "selling", "page_size": 50})).json()["items"] == []
    # Trade > Bought: ONE bundle line with the exact total
    bought = (await client.get("/api/trade/purchases")).json()
    assert bought["total_lines"] == 1 and bought["items"][0]["line"] == "bundle" and bought["items"][0]["total"] == 1400
    assert len(bought["items"][0]["members"]) == 3 and bought["totals"]["spent"] == 1400


async def test_typing_14_00_gives_the_same_result_as_70_percent(db, client):
    ids = [await ncard(db, "1", 1000), await ncard(db, "2", 500), await ncard(db, "3", 500)]
    r = await client.post(BUY, json=req([new(c) for c in ids], total=1400))
    assert r.status_code == 201 and [d["acquired"]["price"] for d in await stacks(db)] == [700, 350, 350]
    assert r.json()["total"] == 1400


async def test_selling_switch_creates_selling_stacks(db, client):
    c = await ncard(db, "1", 1000)
    r = await client.post(BUY, json=req([new(c, 2, condition="EX")], total=1500, ownership="selling"))
    assert r.status_code == 201 and r.json()["members"][0]["ownership"] == "selling"
    d = (await stacks(db))[0]
    assert d["quantity"] == 2 and d["condition"] == "EX" and d["ownership"] == "selling" and d["acquired"]["price"] == 750


async def test_joining_an_existing_stack_merges_cost_and_gets_no_bundle_id(db, client):
    c = await ncard(db, "1", 1000)
    await client.post("/api/collection", json={"card_id": c, "condition": "NM", "quantity": 1, "ownership": "own",
                                               "acquired": {"type": "purchased", "price": 300, "currency": "EUR"}})
    r = await client.post(BUY, json=req([new(c, 1)], total=500))
    assert r.status_code == 201
    m = r.json()["members"][0]
    assert m["merged"] is True and m["created"] is False
    got = await stacks(db)
    assert len(got) == 1 and got[0]["quantity"] == 2
    assert got[0]["acquired"]["price"] == 400 and not got[0]["acquired"].get("bundle_id")     # (300 + 500) / 2


async def test_same_card_on_the_other_side_is_a_new_stack(db, client):
    c = await ncard(db, "1", 1000)
    await client.post("/api/collection", json={"card_id": c, "condition": "NM", "quantity": 1})            # selling
    r = await client.post(BUY, json=req([new(c, 1)], total=500))                                           # own
    assert r.json()["members"][0]["created"] is True
    got = await stacks(db)
    assert len(got) == 2 and {d.get("ownership", "selling") for d in got} == {"own", "selling"}


async def test_mixed_request_prices_existing_and_new_in_one_allocation(db, client):
    old = await stack(db, "1", value=1000)
    c = await ncard(db, "2", 1000)
    r = await client.post(BUY, json={"items": [{"id": old}], "new_items": [new(c)], "total": 1500})
    assert r.status_code == 201, r.text
    m = r.json()["members"]
    assert [x["share"] for x in m] == [750, 750] and m[0].get("created") is None and m[1]["created"] is True
    assert (await db.collection_items.find_one({"_id": ObjectId(old)}))["acquired"]["price"] == 750


async def test_other_currency_is_kept(db, client):
    c = await ncard(db, "1", 1000)
    r = await client.post(BUY, json=req([new(c)], total=800, currency="USD"))
    assert r.status_code == 201 and (await stacks(db))[0]["acquired"]["currency"] == "USD"


async def test_partial_failure_keeps_created_stacks_and_marks_the_record(db, client, monkeypatch):
    from app.services.collection import collection as coll
    ids = [await ncard(db, "1", 1000), await ncard(db, "2", 500), await ncard(db, "3", 500)]
    real, calls = coll.add, []

    async def flaky(db_, i, origins=None):
        calls.append(i.card_id)
        if len(calls) == 2:
            raise RuntimeError("boom")
        return await real(db_, i, origins)
    monkeypatch.setattr(coll, "add", flaky)
    r = await client.post(BUY, json=req([new(c) for c in ids], total=1400))
    assert r.status_code == 500 and "half way" in r.json()["detail"]
    assert await db.collection_items.count_documents({}) == 1
    rec = await db.collection_bundles.find_one({})
    assert rec["status"] == "partial" and len(rec["members"]) == 1 and rec["total"] == 1400


async def test_pressing_confirm_twice_creates_two_bundles_documented(db, client):
    c = await ncard(db, "1", 1000)
    for _ in range(2):
        assert (await client.post(BUY, json=req([new(c)], total=500))).status_code == 201
    assert await db.collection_bundles.count_documents({}) == 2
    assert (await stacks(db))[0]["quantity"] == 2          # the second joined the first


# ---- 22G: fetch missing prices for cards we do not own ----------------------------------------------

async def test_fetch_missing_prices_by_card_id_works_for_cards_not_owned(db, client, monkeypatch):
    calls = []

    async def fake(card_ids, sources=None, force=False, **kw):
        calls.append(list(card_ids))

    async def status(self):
        return {"sites": {}}
    monkeypatch.setattr("app.providers.fetcher.FetcherClient.status", status)
    monkeypatch.setattr("app.api.admin.fetch_prices", fake)
    a = await ncard(db, "1")
    assert await db.collection_items.count_documents({}) == 0
    r = await client.post("/api/admin/prices/fetch", json={"cards": [a]})
    assert r.status_code == 202 and r.json() == {"started": True, "cards": 1}
    import asyncio
    await asyncio.sleep(0.05)
    assert calls == [[a]]
