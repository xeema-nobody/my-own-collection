import io
from datetime import datetime, timezone
from pathlib import Path

import httpx
import pytest
from PIL import Image

from app.config import settings
from app.main import app
from tests.conftest import make_card


@pytest.fixture
async def client(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "publish_dir", str(tmp_path / "pub"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def jpeg(color="red"):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return buf.getvalue()


async def stack(db, client, n=1, photos=2, sale=None):
    cid = f"pokemon:a-{n}"
    if not await db.cards.find_one({"_id": cid}):
        await db.cards.insert_one(make_card("a", str(n)))
    r = await db.collection_items.insert_one({
        "stack_key": f"k{n}", "card_id": cid, "variant": None, "language": "en", "condition": "NM", "grading": None,
        "quantity": 1, "acquired": None, "created_at": datetime.now(timezone.utc), **({"sale": sale} if sale else {})})
    sid = str(r.inserted_id)
    for i in range(photos):
        assert (await client.post(f"/api/collection/{sid}/photos", content=jpeg(), headers={"content-type": "image/jpeg"})).status_code == 201
    return sid


def row(sid, **kw):
    return {"item_id": sid, "title": "Charizard - Base 4 - Near Mint", "description": "A card", "price": 1500,
            "condition": "Very good", "parcel": "small", **kw}


async def confirm(client, *rows):
    r = await client.post("/api/publish/confirm", json={"items": list(rows)})
    assert r.status_code == 201, r.text
    return r.json()


async def test_confirm_claim_publish_saves_listing(db, client):
    sid = await stack(db, client)
    out = await confirm(client, row(sid))
    assert out["queued"] == 1 and out["results"][0]["mode"] == "create"
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["state"] == "publishing" and item["open_url"].endswith("/items/new")
    assert len(item["files"]) == 2 and item["files"][0].endswith("01.jpg")
    assert (Path(settings.publish_dir) / item["id"] / "01.jpg").exists()
    r = await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/55-x"})
    assert r.status_code == 200 and r.json()["state"] == "published"
    assert not (Path(settings.publish_dir) / item["id"]).exists()  # temp photos removed
    st = (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]
    assert st["status"] == "listed" and st["listings"][0]["url"].endswith("55-x") and st["listings"][0]["asking_price"] == 1500


async def test_one_at_a_time_and_empty_queue(db, client):
    a, b = await stack(db, client, 1), await stack(db, client, 2)
    assert (await client.post("/api/publish/queue/next")).json() is None
    await confirm(client, row(a), row(b))
    first = (await client.post("/api/publish/queue/next")).json()
    assert first["item_id"] == f"{a}#1"   # canonical: one queue entry per copy
    assert (await client.post("/api/publish/queue/next")).status_code == 409  # first not reported yet
    await client.post(f"/api/publish/queue/{first['id']}/result", json={"state": "failed", "error": "captcha"})
    second = (await client.post("/api/publish/queue/next")).json()
    assert second["item_id"] == f"{b}#1"


async def test_existing_link_means_update_and_keeps_other_platforms(db, client):
    sale = {"status": "listed", "listings": [
        {"platform": "vinted", "asking_price": 1000, "currency": "EUR", "url": "https://www.vinted.nl/items/777-old", "listed_at": "2026-11-01"},
        {"platform": "cardmarket", "asking_price": 1200, "currency": "EUR"}]}
    sid = await stack(db, client, sale=sale)
    assert (await confirm(client, row(sid, price=1400)))["results"][0]["mode"] == "update"
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["open_url"] == "https://www.vinted.nl/items/777/edit"
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published"})  # url falls back to the stored one
    ls = {l["platform"]: l for l in (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]["listings"]}
    assert ls["vinted"]["asking_price"] == 1400 and ls["vinted"]["listed_at"] == "2026-11-01" and ls["cardmarket"]["asking_price"] == 1200


async def test_refuses_duplicates_no_photos_unknown_and_bad_input(db, client):
    sid, bare = await stack(db, client, 1), await stack(db, client, 2, photos=0)
    await confirm(client, row(sid))
    out = await confirm(client, row(sid), row(bare), row("0" * 24))
    assert [r["ok"] for r in out["results"]] == [False, False, False]
    assert "already" in out["results"][0]["error"] and "photos" in out["results"][1]["error"]
    for bad in (row(sid, price=0), row(sid, condition="Mint"), row(sid, title="")):
        assert (await client.post("/api/publish/confirm", json={"items": [bad]})).status_code == 422


async def test_release_cancel_retry(db, client):
    sid = await stack(db, client)
    await confirm(client, row(sid))
    item = (await client.post("/api/publish/queue/next")).json()
    assert (await client.post(f"/api/publish/queue/{item['id']}/release")).json()["state"] == "confirmed"
    assert not (Path(settings.publish_dir) / item["id"]).exists()
    again = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{again['id']}/result", json={"state": "failed", "error": "dialog"})
    assert (await client.post(f"/api/publish/queue/{again['id']}/retry")).json()["state"] == "confirmed"
    assert (await client.post(f"/api/publish/queue/{again['id']}/cancel")).json()["state"] == "cancelled"
    assert (await client.post(f"/api/publish/queue/{again['id']}/cancel")).status_code == 409
    q = (await client.get("/api/publish/queue", params={"state": "cancelled"})).json()
    assert len(q) == 1 and q[0]["id"] == again["id"]
    assert (await client.get("/api/publish/queue", params={"state": "bogus"})).status_code == 422


def test_phone_gate_does_not_expose_publish():
    from app.security import PHONE_ALLOWED
    assert not any("publish" in path for _, path in PHONE_ALLOWED)


async def test_queue_filter_by_item(db, client):
    a, b = await stack(db, client, 1), await stack(db, client, 2)
    await confirm(client, row(a), row(b))
    rows = (await client.get("/api/publish/queue", params={"item_id": a})).json()
    assert [r["item_id"] for r in rows] == [f"{a}#1"]


async def test_pack_prefills_from_published_listing_market_is_suggestion(db, client):
    sid = await stack(db, client, 3)
    await confirm(client, row(sid, title="My own title", description="My text", price=1234, condition="Good", parcel="medium"))
    nxt = (await client.post("/api/publish/queue/next")).json()
    r = await client.post(f"/api/publish/queue/{nxt['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/99-x"})
    assert r.status_code == 200
    pack = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "vinted"})).json()["items"][0]
    assert pack["title"] == "My own title" and pack["description"] == "My text"
    assert pack["price"] == 1234 and pack["vinted_condition"] == "Good" and pack["vinted_parcel"] == "medium"
    assert pack["stored"]["price"] == 1234 and "market_price" in pack
    cm = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "cardmarket"})).json()["items"][0]
    assert cm["stored"] is None and cm["title"] != "My own title"


async def test_pack_shows_queued_payload_for_active_entry_not_market_price(db, client):
    sid = await stack(db, client, 4)
    await confirm(client, row(sid, title="Queued title", description="Queued text", price=450, condition="Good", parcel="medium"))
    for active in ("confirmed", "publishing"):
        if active == "publishing":
            assert (await client.post("/api/publish/queue/next")).status_code == 200
        p = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "vinted"})).json()["items"][0]
        assert p["queued"] is True and p["price"] == 450 and p["title"] == "Queued title" and p["description"] == "Queued text"
        assert (p["vinted_condition"], p["vinted_parcel"]) == ("Good", "medium")
        assert not any(w.startswith("needs price") for w in p["warnings"])
    cm = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "cardmarket"})).json()["items"][0]
    assert cm["queued"] is False and cm["title"] != "Queued title"
    qid = (await client.get("/api/publish/queue", params={"item_id": sid})).json()[0]["id"]
    await client.post(f"/api/publish/queue/{qid}/cancel")
    p = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "vinted"})).json()["items"][0]
    assert p["queued"] is False and p["title"] != "Queued title"


async def test_photo_served_only_while_publishing(db, client):
    sid = await stack(db, client)
    await confirm(client, row(sid))
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["photo_urls"] == [f"/api/publish/queue/{item['id']}/photo/1", f"/api/publish/queue/{item['id']}/photo/2"]
    r = await client.get(item["photo_urls"][0])
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and r.content[:2] == b"\xff\xd8"
    assert (await client.get(f"/api/publish/queue/{item['id']}/photo/3")).status_code == 404
    assert (await client.get(f"/api/publish/queue/{item['id']}/photo/0")).status_code == 404
    assert (await client.get(f"/api/publish/queue/{item['id']}/photo/x")).status_code == 422
    assert (await client.post(f"/api/publish/queue/{item['id']}/release")).status_code == 200
    assert (await client.get(item["photo_urls"][0])).status_code == 404  # released: temp folder gone


async def test_remove_vinted_resets_to_create_and_keeps_other_platforms(db, client):
    sale = {"status": "withdrawn", "listings": [
        {"platform": "vinted", "asking_price": 150, "currency": "EUR", "url": "https://www.vinted.nl/items/777-old"},
        {"platform": "cardmarket", "asking_price": 1200, "currency": "EUR"}]}
    sid = await stack(db, client, sale=sale)
    await confirm(client, row(sid))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published"})
    r = await client.post(f"/api/publish/stack/{sid}/remove")
    assert r.status_code == 200 and r.json() == {"item_id": f"{sid}#1", "removed_entries": 1, "dropped_listings": 1}
    st = (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]
    assert st["status"] == "listed" and [l["platform"] for l in st["listings"]] == ["cardmarket"]
    assert [e["state"] for e in (await client.get(f"/api/publish/queue?item_id={sid}")).json()] == ["removed"]
    assert (await confirm(client, row(sid)))["results"][0]["mode"] == "create"


async def test_remove_vinted_listed_without_other_listing_becomes_unpublished_and_refuses_active(db, client):
    sale = {"status": "listed", "listings": [{"platform": "vinted", "asking_price": 150, "currency": "EUR", "url": "https://www.vinted.nl/items/9-x"}]}
    sid = await stack(db, client, sale=sale)
    await confirm(client, row(sid))
    assert (await client.post(f"/api/publish/stack/{sid}/remove")).status_code == 409  # waiting in the queue
    q = (await client.get(f"/api/publish/queue?item_id={sid}")).json()[0]
    await client.post(f"/api/publish/queue/{q['id']}/cancel")
    assert (await client.post(f"/api/publish/stack/{sid}/remove")).status_code == 200
    assert "sale" not in await db.collection_items.find_one({"stack_key": "k1"})   # no listing left: not published
    assert (await client.post("/api/publish/stack/6af000000000000000000000/remove")).status_code == 404
    assert (await client.post("/api/publish/stack/nope/remove")).status_code == 404


async def _failed(db, client, sid, error="uploaded item not found on the profile page"):
    await confirm(client, row(sid))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "failed", "error": error})
    return item["id"]


async def test_report_published_from_failed_repairs_listing(db, client):
    sid = await stack(db, client)
    qid = await _failed(db, client, sid)
    assert (await db.collection_items.find_one({"stack_key": "k1"})).get("sale") is None
    url = "https://www.vinted.nl/items/11087385581-imposter-professor-oak-near-mint"
    r = await client.post(f"/api/publish/queue/{qid}/result", json={"state": "published", "url": url})
    assert r.status_code == 200 and r.json()["state"] == "published" and r.json()["url"] == url and r.json()["error"] is None
    st = (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]       # same side effects as a normal publish
    assert st["status"] == "listed" and st["listings"][0]["url"] == url and st["listings"][0]["asking_price"] == 1500
    # now a normal published entry: a second report is refused
    assert (await client.post(f"/api/publish/queue/{qid}/result", json={"state": "published", "url": url})).status_code == 409


async def test_report_from_failed_rejects_bad_url_missing_url_and_other_states(db, client):
    sid = await stack(db, client)
    qid = await _failed(db, client, sid)
    for bad in ("https://example.com/items/123-x", "https://www.vinted.nl/member/123", "https://www.vinted.nl/items/abc", "https://www.vinted.nl/items/"):
        assert (await client.post(f"/api/publish/queue/{qid}/result", json={"state": "published", "url": bad})).status_code == 422, bad
    assert (await client.post(f"/api/publish/queue/{qid}/result", json={"state": "published"})).status_code == 422
    assert (await client.post(f"/api/publish/queue/{qid}/result", json={"state": "failed", "error": "again"})).status_code == 409   # failed -> failed stays refused
    assert (await client.get("/api/publish/queue", params={"state": "failed"})).json()[0]["id"] == qid                     # still failed, nothing saved
    assert (await db.collection_items.find_one({"stack_key": "k1"})).get("sale") is None
    good = {"state": "published", "url": "https://www.vinted.nl/items/55"}
    await client.post(f"/api/publish/queue/{qid}/retry")                                                                     # confirmed: not publishing
    assert (await client.post(f"/api/publish/queue/{qid}/result", json=good)).status_code == 409
    await client.post(f"/api/publish/queue/{qid}/cancel")
    assert (await client.post(f"/api/publish/queue/{qid}/result", json=good)).status_code == 409
    assert (await client.post("/api/publish/queue/000000000000000000000000/result", json=good)).status_code == 404


async def test_report_from_failed_touches_only_its_copy(db, client):
    sid = await stack(db, client)
    await db.collection_items.update_one({"stack_key": "k1"}, {"$set": {"quantity": 2}})
    for c in (1, 2):
        assert (await client.post(f"/api/collection/{sid}/photos", params={"copy": c}, content=jpeg(), headers={"content-type": "image/jpeg"})).status_code == 201
    await confirm(client, row(f"{sid}#1"))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "failed", "error": "x"})
    url = "https://www.vinted.nl/items/77-x"
    assert (await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published", "url": url})).status_code == 200
    from app.services.collection import copies
    stack_doc = await db.collection_items.find_one({"stack_key": "k1"})
    assert copies.listings_of(stack_doc, 1)[0]["url"] == url and copies.listings_of(stack_doc, 2) == []


# --- Step 21: republish (delete the old Vinted item, publish anew) ---

OLD = "https://www.vinted.nl/items/777-old"


def _sale(*extra):
    return {"status": "listed", "listings": [{"platform": "vinted", "asking_price": 150, "currency": "EUR", "url": OLD}, *extra]}


async def test_confirm_mode_republish_needs_a_link_and_the_flag(db, client):
    linked = await stack(db, client, 1, sale=_sale())
    plain = await stack(db, client, 2)
    r = (await confirm(client, row(linked, republish=True), row(plain, republish=True)))["results"]
    assert [x["mode"] for x in r] == ["republish", "create"]            # no link: flag ignored
    q = (await client.get("/api/publish/queue")).json()
    assert "republish" not in q[0]["payload"]
    await client.post(f"/api/publish/queue/{q[0]['id']}/cancel")
    assert (await confirm(client, row(linked)))["results"][0]["mode"] == "update"     # without the flag unchanged


async def test_claim_keeps_republish_then_deleted_makes_it_a_plain_create(db, client):
    other = {"platform": "cardmarket", "asking_price": 1200, "currency": "EUR"}
    sid = await stack(db, client, sale=_sale(other))
    await confirm(client, row(sid, republish=True))
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["mode"] == "republish" and item["open_url"] == OLD and item["url"] == OLD
    # released before /deleted: still a republish
    await client.post(f"/api/publish/queue/{item['id']}/release")
    again = (await client.post("/api/publish/queue/next")).json()
    assert again["mode"] == "republish" and again["open_url"] == OLD
    d = await client.post(f"/api/publish/queue/{again['id']}/deleted")
    assert d.status_code == 200 and d.json()["mode"] == "create" and d.json()["url"] is None and d.json()["republished_from"] == OLD
    st = (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]
    assert [l["platform"] for l in st["listings"]] == ["cardmarket"] and st["status"] == "listed"
    assert (await client.post(f"/api/publish/queue/{again['id']}/deleted")).status_code == 200      # idempotent
    # released after /deleted: a plain create on /items/new
    await client.post(f"/api/publish/queue/{again['id']}/release")
    third = (await client.post("/api/publish/queue/next")).json()
    assert third["mode"] == "create" and third["open_url"].endswith("/items/new") and third["url"] is None and third["republished_from"] == OLD
    r = await client.post(f"/api/publish/queue/{third['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/888-new"})
    assert r.status_code == 200
    links = [l["url"] for l in (await db.collection_items.find_one({"stack_key": "k1"}))["sale"]["listings"] if l["platform"] == "vinted"]
    assert links == ["https://www.vinted.nl/items/888-new"]


async def test_deleted_marks_old_entries_removed_and_unpublishes_a_lone_vinted_copy(db, client):
    sid = await stack(db, client, sale={"status": "listed", "listings": [{"platform": "vinted", "asking_price": 150, "currency": "EUR", "url": OLD}]})
    await confirm(client, row(sid))
    first = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{first['id']}/result", json={"state": "published"})
    await confirm(client, row(sid, republish=True))
    item = (await client.post("/api/publish/queue/next")).json()
    assert (await client.post(f"/api/publish/queue/{item['id']}/deleted")).status_code == 200
    assert "sale" not in await db.collection_items.find_one({"stack_key": "k1"})
    states = {e["id"]: e["state"] for e in (await client.get(f"/api/publish/queue?item_id={sid}")).json()}
    assert states[first["id"]] == "removed" and states[item["id"]] == "publishing"


async def test_deleted_touches_only_its_copy(db, client):
    sid = await stack(db, client, sale=_sale())
    await db.collection_items.update_one({"stack_key": "k1"}, {"$set": {"quantity": 2, "sale": {"status": "listed", "copies": {"1": "listed", "2": "listed"}, "listings": [
        {"platform": "vinted", "asking_price": 150, "currency": "EUR", "url": OLD},
        {"platform": "vinted", "copy": 2, "asking_price": 150, "currency": "EUR", "url": "https://www.vinted.nl/items/999-two"}]}}})
    await confirm(client, row(f"{sid}#1", republish=True))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/deleted")
    from app.services.collection import copies
    doc = await db.collection_items.find_one({"stack_key": "k1"})
    assert copies.listings_of(doc, 1) == [] and copies.listings_of(doc, 2)[0]["url"] == "https://www.vinted.nl/items/999-two"


async def test_deleted_refuses_wrong_state_and_non_republish(db, client):
    sid = await stack(db, client, sale=_sale())
    await confirm(client, row(sid, republish=True))
    q = (await client.get("/api/publish/queue")).json()[0]
    assert (await client.post(f"/api/publish/queue/{q['id']}/deleted")).status_code == 409      # still confirmed
    assert (await client.post("/api/publish/queue/6af000000000000000000000/deleted")).status_code == 404
    await client.post(f"/api/publish/queue/{q['id']}/cancel")
    await confirm(client, row(sid))                                                              # update mode
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["mode"] == "update" and (await client.post(f"/api/publish/queue/{item['id']}/deleted")).status_code == 409
    assert OLD in str(await db.collection_items.find_one({"stack_key": "k1"}))                   # nothing dropped


async def test_failed_after_deleted_is_a_plain_create_retry(db, client):
    sid = await stack(db, client, sale=_sale())
    await confirm(client, row(sid, republish=True))
    item = (await client.post("/api/publish/queue/next")).json()
    await client.post(f"/api/publish/queue/{item['id']}/deleted")
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "failed", "error": "after Upload: x"})
    await client.post(f"/api/publish/queue/{item['id']}/retry")
    again = (await client.post("/api/publish/queue/next")).json()
    assert again["mode"] == "create" and again["open_url"].endswith("/items/new")
