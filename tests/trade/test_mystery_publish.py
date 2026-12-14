"""Step 10E: a mystery product goes through the publish queue as `mystery:<id>`."""
import httpx
import pytest

from app.config import settings
from app.main import app
from app.services.pricing.pricing import get_rates, store_card_prices
from tests.conftest import make_card


@pytest.fixture
async def client(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "publish_dir", str(tmp_path / "pub"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def product(client, db) -> dict:
    doc = make_card("a", "1")
    await db.cards.insert_one(doc)
    await store_card_prices(db, doc, await get_rates(db))
    s = (await client.post("/api/collection", json={"card_id": doc["_id"], "condition": "NM", "quantity": 3})).json()
    r = await client.post("/api/mystery", json={"type": "booster", "price": 1500, "picks": [{"source": "collection", "stack_id": s["id"], "quantity": 2}]})
    assert r.status_code == 201, r.text
    return r.json()


def row(p, **kw):
    return {"item_id": f"mystery:{p['id']}", "title": p["title"], "description": p["description"], "price": p["price"],
            "condition": "Good", "parcel": "medium", **kw}


async def confirm(client, *rows):
    r = await client.post("/api/publish/confirm", json={"items": list(rows)})
    assert r.status_code == 201, r.text
    return r.json()


async def test_confirm_lets_mystery_through_with_the_product_category(client, db):
    p = await product(client, db)
    out = await confirm(client, row(p))
    assert out["queued"] == 1 and out["results"][0]["mode"] == "create"
    q = (await client.get("/api/publish/queue")).json()[0]
    assert q["item_id"] == f"mystery:{p['id']}" and q["payload"]["category"] == "Trading card lots" and q["payload"]["brand"] == "Pokémon"
    assert (await client.get(f"/api/mystery/{p['id']}")).json()["state"] == "queued"


async def test_other_rows_that_are_not_mystery_stay_refused(client, db):
    o = (await client.post("/api/others", json={"name": "Sleeves", "unit_price": 5})).json()
    out = await confirm(client, {"item_id": o["id"], "title": "t", "description": "d", "price": 500, "condition": "Good", "parcel": "small"})
    assert out["failed"] == 1 and "cannot be published" in out["results"][0]["error"]


async def test_confirm_refuses_unknown_sold_duplicate_and_no_price_mystery(client, db):
    out = await confirm(client, row({"id": "0" * 24, "title": "t", "description": "d", "price": 500}))
    assert out["failed"] == 1 and "not found" in out["results"][0]["error"]
    p = await product(client, db)
    assert (await confirm(client, row(p)))["queued"] == 1
    assert (await confirm(client, row(p)))["results"][0]["error"] == "already in the queue"


async def test_claim_report_published_marks_product_listed_with_url(client, db):
    p = await product(client, db)
    await confirm(client, row(p))
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["item_id"] == f"mystery:{p['id']}" and len(item["files"]) == 3 and item["mode"] == "create"
    r = await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/9-x"})
    assert r.status_code == 200 and r.json()["state"] == "published"
    got = (await client.get(f"/api/mystery/{p['id']}")).json()
    assert got["state"] == "listed" and got["url"] == "https://www.vinted.nl/items/9-x"
    # republish after a price change = update of the same listing
    await client.patch(f"/api/mystery/{p['id']}", json={"price": 1800})
    again = await confirm(client, row(got, price=1800))
    assert again["results"][0]["mode"] == "update"


async def test_failed_result_keeps_the_product_active_and_cancel_returns_it_to_draft_state(client, db):
    p = await product(client, db)
    await confirm(client, row(p))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "failed", "error": "captcha"})
    assert (await client.get(f"/api/mystery/{p['id']}")).json()["state"] == "active"
    q = (await confirm(client, row(p)))["results"][0]["id"]
    assert (await client.post(f"/api/publish/queue/{q}/cancel")).status_code == 200
    assert (await client.get(f"/api/mystery/{p['id']}")).json()["state"] == "active"


async def test_queue_endpoint_for_the_product_and_the_dissolve_guard_clear_after_cancel(client, db):
    p = await product(client, db)
    r = await client.post(f"/api/mystery/{p['id']}/queue")
    assert r.status_code == 201, r.text
    assert (await client.get(f"/api/mystery/{p['id']}")).json()["state"] == "queued"
    assert (await client.post(f"/api/mystery/{p['id']}/dissolve")).status_code == 409
    await client.post(f"/api/publish/queue/{r.json()['id']}/cancel")
    assert (await client.post(f"/api/mystery/{p['id']}/dissolve")).status_code == 200


async def test_republish_mystery_drops_the_url_on_deleted(client, db):
    p = await product(client, db)
    await confirm(client, row(p))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/9-x"})
    got = (await client.get(f"/api/mystery/{p['id']}")).json()
    assert (await confirm(client, row(got, republish=True)))["results"][0]["mode"] == "republish"
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["mode"] == "republish" and item["open_url"] == "https://www.vinted.nl/items/9-x"
    d = await client.post(f"/api/publish/queue/{item['id']}/deleted")
    assert d.status_code == 200 and d.json()["mode"] == "create"
    assert (await client.get(f"/api/mystery/{p['id']}")).json()["url"] is None
