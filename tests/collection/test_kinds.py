"""Step 10D: kind is derived from the row (slab / single / sealed / other); Others are manual catalog entries."""
from datetime import datetime, timezone

import httpx
import pytest

from app.db.models import CollectionIn, OtherIn, SealedIn
from app.main import app
from app.services.catalog.search import build_query, exclude_sealed
from app.services.collection import collection as coll
from app.services.collection import others, sealed
from app.services.pricing.pricing import store_scraped_points
from tests.conftest import make_card
from tests.system.test_alerts import day, pt

SET = {"_id": "pokemon:sv3", "tcg": "pokemon", "external_id": "sv3", "name": "Obsidian Flames", "series": "Scarlet & Violet",
       "release_date": datetime(2023, 8, 11, tzinfo=timezone.utc), "logo_url": "https://x/logo.png", "ptcgo_code": "OBF"}


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def seed(db):
    """One single, one slab, one sealed box, one other (priced 5.00)."""
    await db.sets.insert_one(dict(SET))
    card = make_card("sv3", "1")
    await db.cards.insert_one(card)
    await store_scraped_points(db, card["_id"], [pt(10000)], day())
    await coll.add(db, CollectionIn(card_id=card["_id"], condition="NM"))
    await coll.add(db, CollectionIn(card_id=card["_id"], grading={"company": "PSA", "grade": 9}))
    await sealed.add(db, SealedIn(set_id="sv3", type="booster_box"))
    o = await others.add(db, OtherIn(name="Ultra Pro sleeves", unit_price=500, quantity=3))
    return card, o


async def kinds(db, kind, **kw):
    return await coll.valuate(db, kind=kind, **kw)


def test_row_kind():
    assert coll.row_kind({"card": {"kind": "sealed"}, "item": {}}) == "sealed"
    assert coll.row_kind({"card": {"kind": "other"}, "item": {}}) == "other"
    assert coll.row_kind({"card": {}, "item": {"grading": {"company": "PSA", "grade": 9}}}) == "slab"
    assert coll.row_kind({"card": {}, "item": {"grading": None}}) == "single"
    assert coll.row_kind({"card": None, "item": {}}) == "single"


async def test_by_kind_splits_every_row_exactly_once(db):
    await seed(db)
    n = {k: len(await kinds(db, k)) for k in ("slabs", "singles", "sealed", "other", "cards", "all")}
    assert n == {"slabs": 1, "singles": 1, "sealed": 1, "other": 1, "cards": 2, "all": 4}


async def test_other_never_leaks_into_card_totals_search_or_snapshots(db):
    card, o = await seed(db)
    assert [r["item"]["card_id"] for r in await kinds(db, "cards")] != [o["card_id"]]
    assert all(r["card"].get("kind") not in ("sealed", "other") for r in await kinds(db, "cards"))
    from app.services.pricing.snapshots import take_snapshot
    snap = await take_snapshot(db)
    assert snap["total_value"] == sum(r["value"] or 0 for r in await kinds(db, "cards", ownership="selling"))
    names = [c["name"] async for c in db.cards.find(exclude_sealed(build_query("sleeves")))]
    assert names == []


async def test_other_value_is_the_manual_price_times_quantity(db):
    _, o = await seed(db)
    [row] = await kinds(db, "other")
    assert row["value"] == 1500 and row["price_kind"] == "manual" and row["source"] == "manual" and row["needs_price"] is False


async def test_other_without_price_is_unpriced_never_zero(db):
    o = await others.add(db, OtherIn(name="Mystery thing"))
    [row] = await kinds(db, "other")
    assert o["entry"]["name"] == "Mystery thing" and row["value"] is None


async def test_same_name_is_one_entry_and_a_new_price_updates_it(db):
    a = await others.add(db, OtherIn(name="Toploaders", unit_price=10, quantity=1))
    b = await others.add(db, OtherIn(name="  toploaders ", unit_price=20, quantity=2))
    assert a["card_id"] == b["card_id"] and await db.cards.count_documents({"kind": "other"}) == 1
    [row] = await kinds(db, "other")
    assert row["item"]["quantity"] == 3 and row["value"] == 60


async def test_other_own_and_selling_stay_apart(db):
    await others.add(db, OtherIn(name="Binder", unit_price=100, ownership="own"))
    await others.add(db, OtherIn(name="Binder", unit_price=100, ownership="selling"))
    assert len(await kinds(db, "other", ownership="own")) == 1 and len(await kinds(db, "other", ownership="selling")) == 1


async def test_api_kind_lists_and_summary(db, client):
    await seed(db)
    for kind, want in (("slabs", 1), ("singles", 1), ("sealed", 1), ("other", 1), ("cards", 2)):
        r = await client.get(f"/api/collection?kind={kind}")
        assert r.status_code == 200 and len(r.json()["items"]) == want, kind
    assert (await client.get("/api/collection?kind=bogus")).status_code == 422
    assert (await client.get("/api/collection/facets?kind=slabs")).status_code == 200
    s = (await client.get("/api/collection/summary")).json()
    assert s["slabs"]["units"] == 1 and s["singles"]["units"] == 1 and s["other"]["value"] == 1500 and s["sealed"]["units"] == 1
    assert s["own"]["other"]["units"] == 0


async def test_api_add_other_and_entries_and_price_patch(db, client):
    r = await client.post("/api/others", json={"name": "Dice", "unit_price": 250, "quantity": 2})
    assert r.status_code == 201 and r.json()["quantity"] == 2
    assert (await client.post("/api/others", json={"name": "", "quantity": 1})).status_code == 422
    assert [e["name"] for e in (await client.get("/api/others?q=dic")).json()] == ["Dice"]
    item = (await client.get("/api/collection?kind=other")).json()["items"][0]
    assert item["value"] == 500
    p = await client.patch(f"/api/collection/{item['id']}", json={"unit_price": 300})
    assert p.status_code == 200
    assert (await client.get("/api/collection?kind=other")).json()["items"][0]["value"] == 600


async def test_unit_price_patch_is_refused_on_cards(db, client):
    card, _ = await seed(db)
    single = (await client.get("/api/collection?kind=singles")).json()["items"][0]
    assert (await client.patch(f"/api/collection/{single['id']}", json={"unit_price": 5})).status_code == 422


async def test_other_cannot_be_published(db, client):
    await seed(db)
    item = (await client.get("/api/collection?kind=other")).json()["items"][0]
    r = await client.post("/api/publish/confirm", json={"items": [{"item_id": item["id"], "title": "t", "description": "d",
                                                                   "price": 100, "condition": "Good", "parcel": "small"}]})
    assert r.status_code == 201 and r.json()["queued"] == 0 and "other" in r.json()["results"][0]["error"]
    assert await db.publish_queue.count_documents({}) == 0


async def test_summary_published_units_market_and_asking_per_kind(db, client):
    card, _ = await seed(db)
    it = await db.collection_items.find_one({"card_id": card["_id"], "grading": None})
    await db.collection_items.update_one({"_id": it["_id"]}, {"$set": {"quantity": 2, "sale": {"status": "listed", "copies": {"1": "listed"},
        "listings": [{"platform": "vinted", "asking_price": 12000, "currency": "EUR", "asking_base": 12000, "copy": 1}]}}})
    s = (await client.get("/api/collection/summary")).json()["singles"]
    assert (s["units"], s["listed_units"], s["listed_stacks"]) == (2, 1, 1)
    assert s["listed_asking"] == 12000 and s["listed_market"] == s["value"] // 2
    assert (await client.get("/api/collection/summary")).json()["slabs"]["listed_units"] == 0
