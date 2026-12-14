from datetime import datetime, timedelta, timezone

import httpx
import pytest

from app.main import app
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


T0 = datetime(2026, 12, 1, tzinfo=timezone.utc)
_n = 0


async def card(db, n="1", name=None, **extra):
    cid = f"pokemon:a-{n}"
    if not await db.cards.find_one({"_id": cid}):
        c = {**make_card("a", n), **extra}
        if name:
            c["name"] = name
        await db.cards.insert_one(c)
    return cid


async def ex(db, n="1", reason="sold", qty=1, total=1000, net=None, date="2026-11-10", platform="vinted", realised=None, bundle=None,
             currency="EUR", grading=None, name=None, **extra):
    """Rows get a rising created_at so the insertion order is the newest-last order."""
    global _n
    _n += 1
    cid = await card(db, n, name, **extra)
    await db.collection_exits.insert_one({"game": "pokemon", "card_id": cid, "quantity": qty, "reason": reason, "total": total, "price": None if total is None else total // qty,
                                          "currency": currency, "date": date, "created_at": T0 + timedelta(minutes=_n), "platform": platform, "net": net,
                                          "realised": realised, "bundle_id": bundle, "grading": grading, "acquired": None})


async def get(client, **params):
    r = await client.get("/api/trade/sold", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def ids(body):
    return [x["card_id"].split("-")[1] for x in body["items"]]


async def test_empty(db, client):
    assert await get(client) == {"items": [], "total_lines": 0, "totals": {"cards": 0, "received": 0, "realised_known": 0, "currency_other": {}}}


async def test_same_row_shape_as_collection_exits_and_newest_first(db, client):
    await ex(db, "1", net=900, realised=100)
    await ex(db, "2", reason="gifted", total=None)
    body = await get(client)
    assert ids(body) == ["2", "1"]
    old = (await client.get("/api/collection/exits")).json()
    assert body["items"] == old   # same rows, same order, same keys


async def test_totals_cover_every_filtered_row_not_only_the_page(db, client):
    for i in range(5):
        await ex(db, str(i + 1), qty=2, total=1000, net=800, realised=50)
    await ex(db, "9", reason="gifted", total=None)
    body = await get(client, limit=2)
    assert len(body["items"]) == 2 and body["total_lines"] == 6
    assert body["totals"] == {"cards": 11, "received": 4000, "realised_known": 250, "currency_other": {}}


async def test_period_uses_the_sale_date(db, client):
    await ex(db, "1", date="2026-10-31")
    await ex(db, "2", date="2026-11-01")
    await ex(db, "3", date="2026-11-30")
    await ex(db, "4", date="2026-12-01")
    assert sorted(ids(await get(client, since="2026-11-01", until="2026-11-30"))) == ["2", "3"]
    assert sorted(ids(await get(client, since="2026-11-30"))) == ["3", "4"]
    assert ids(await get(client, until="2026-10-31")) == ["1"]


async def test_reason_platform_kind_and_name_filters(db, client):
    await ex(db, "1", reason="sold", platform="vinted", name="Pikachu")
    await ex(db, "2", reason="sold", platform="cardmarket", name="Charizard")
    await ex(db, "3", reason="gifted", platform=None, name="Pikachu Jr")
    await ex(db, "4", reason="removed", platform=None, name="Slab Mew", grading={"company": "PSA", "grade": 10})
    await ex(db, "5", reason="sold", platform="vinted", name="Booster", kind="sealed")
    assert sorted(ids(await get(client, reason="sold"))) == ["1", "2", "5"]
    assert sorted(ids(await get(client, reason="gifted"))) == ["3"]
    assert sorted(ids(await get(client, platform="VINTED"))) == ["1", "5"]
    assert ids(await get(client, platform="cardmarket")) == ["2"]
    assert ids(await get(client, kind="slab")) == ["4"]
    assert ids(await get(client, kind="sealed")) == ["5"]
    assert sorted(ids(await get(client, kind="single"))) == ["1", "2", "3"]
    assert sorted(ids(await get(client, q="pika"))) == ["1", "3"]
    assert ids(await get(client, q="  CHAR ")) == ["2"]
    assert ids(await get(client, q="pika", reason="sold", kind="single", platform="vinted")) == ["1"]


async def test_bundle_is_one_line_and_never_split_across_pages(db, client):
    await ex(db, "1", date="2026-11-01")
    for n in ("2", "3", "4"):
        await ex(db, n, bundle="b1", total=500)
    await ex(db, "5", date="2026-11-03")
    await ex(db, "6", date="2026-11-04")
    # lines newest first: 6, 5, bundle(4,3,2), 1
    p1 = await get(client, limit=2, offset=0)
    p2 = await get(client, limit=2, offset=2)
    assert p1["total_lines"] == 4
    assert ids(p1) == ["6", "5"]
    assert ids(p2) == ["4", "3", "2", "1"]   # the whole bundle on one page, with the line after it
    p3 = await get(client, limit=1, offset=2)
    assert ids(p3) == ["4", "3", "2"]
    assert (await get(client, limit=1, offset=3))["items"][0]["card_id"] == "pokemon:a-1"
    assert (await get(client, limit=2, offset=4))["items"] == []


async def test_bundle_rows_filtered_partly_stay_together(db, client):
    await ex(db, "1", bundle="b1", platform="vinted")
    await ex(db, "2", bundle="b1", platform="vinted", name="Slab", grading={"company": "PSA", "grade": 9})
    body = await get(client, kind="slab")
    assert ids(body) == ["2"] and body["total_lines"] == 1


async def test_other_currency_rows_are_apart_from_eur_totals(db, client):
    await ex(db, "1", total=1000, net=900, realised=90)
    await ex(db, "2", total=2000, net=1800, realised=180, currency="USD")
    body = await get(client)
    assert body["total_lines"] == 2
    assert body["totals"]["received"] == 900 and body["totals"]["realised_known"] == 90 and body["totals"]["currency_other"] == {"USD": 1800}
    assert body["totals"]["cards"] == 2


async def test_old_rows_without_net_compute_it_and_missing_stays_none(db, client):
    await ex(db, "1", total=1000, net=None)
    body = await get(client)
    assert body["items"][0]["net"] == 1000 and body["totals"]["received"] == 1000
    await ex(db, "2", reason="gifted", total=None)
    assert (await get(client, reason="gifted"))["items"][0]["net"] is None


async def test_other_game_rows_are_not_listed(db, client):
    await ex(db, "1")
    await db.collection_exits.insert_one({"game": "mtg", "card_id": "mtg:x-1", "quantity": 1, "reason": "sold", "total": 1, "currency": "EUR", "date": "2026-11-10", "created_at": T0})
    assert ids(await get(client)) == ["1"]


@pytest.mark.parametrize("params", [{"since": "2026-1-1"}, {"until": "x"}, {"reason": "lost"}, {"kind": "foil"}, {"limit": 0}, {"limit": 201}, {"offset": -1}])
async def test_bad_params_are_422(db, client, params):
    assert (await client.get("/api/trade/sold", params=params)).status_code == 422


async def test_read_only(db, client):
    await ex(db, "1")
    before = await db.collection_exits.find({}).to_list(None)
    await get(client)
    assert await db.collection_exits.find({}).to_list(None) == before
