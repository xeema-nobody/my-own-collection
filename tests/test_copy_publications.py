"""Per-copy Vinted publications (docs/decisions.md "Per-copy Vinted publications"): sale status + listings, queue entries
and photos belong to one copy of a stack; selling a copy leaves the others in place and renumbers them."""
import io
from datetime import datetime, timezone

import httpx
import pytest
from bson import ObjectId
from PIL import Image

from app.config import settings
from app.main import app
from app.services.collection import copies
from app.services.trade import sale
from tests.conftest import make_card

CID = "pokemon:a-1"
V = {"platform": "vinted", "asking_price": 1500, "currency": "EUR", "listed_at": "2026-11-01"}


@pytest.fixture
async def client(db, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "publish_dir", str(tmp_path / "pub"))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def jpeg(color="red"):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return buf.getvalue()


async def stack(db, qty=2, key="k", cost=500, **extra):
    if not await db.cards.find_one({"_id": CID}):
        await db.cards.insert_one(make_card("a", "1"))
    acquired = {"type": "purchased", "price": cost, "currency": "EUR"} if cost is not None else None
    r = await db.collection_items.insert_one({
        "stack_key": key, "card_id": CID, "variant": None, "language": "en", "condition": "NM", "grading": None,
        "quantity": qty, "acquired": acquired, "created_at": datetime.now(timezone.utc), **extra})
    return str(r.inserted_id)


async def photo(client, sid, copy=None, color="red"):
    q = f"?copy={copy}" if copy else ""
    r = await client.post(f"/api/collection/{sid}/photos{q}", content=jpeg(color), headers={"content-type": "image/jpeg"})
    assert r.status_code == 201, r.text
    return r.json()


def row(item_id, **kw):
    return {"item_id": item_id, "title": "Charizard", "description": "A card", "price": 1500,
            "condition": "Very good", "parcel": "small", **kw}


async def confirm(client, *rows):
    r = await client.post("/api/publish/confirm", json={"items": list(rows)})
    assert r.status_code == 201, r.text
    return r.json()


async def put(client, sid, body):
    return await client.put(f"/api/collection/{sid}/sale", json=body)


async def doc(db, sid):
    return await db.collection_items.find_one({"_id": ObjectId(sid)})


# ---- sale per copy ------------------------------------------------------------------------------------------------

async def test_listings_and_status_are_per_copy_and_stack_status_is_combined(db, client):
    sid = await stack(db)
    r = await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})
    assert r.status_code == 200
    r = await put(client, sid, {"status": "none", "copy": 2})
    s = r.json()["sale"]
    assert s["status"] == "listed" and s["copies"] == {"1": "listed", "2": "none"}
    assert [(l["copy"], l["platform"]) for l in s["listings"]] == [(1, "vinted")]
    # copy 2 gets its own listing at another price; copy 1 keeps its own
    r = await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "asking_price": 900}]})
    s = r.json()["sale"]
    assert {l["copy"]: l["asking_price"] for l in s["listings"]} == {1: 1500, 2: 900}
    # clearing copy 1 leaves copy 2 listed
    s = (await put(client, sid, {"status": "none", "copy": 1})).json()["sale"]
    assert s["status"] == "listed" and s["copies"] == {"1": "none", "2": "listed"} and [l["copy"] for l in s["listings"]] == [2]
    # clearing the last copy drops the sale document
    s = (await put(client, sid, {"status": "none", "copy": 2})).json()["sale"]
    assert s == {"status": "none", "listings": []} and "sale" not in await doc(db, sid)


async def test_stack_status_is_published_when_any_copy_is(db, client):
    sid = await stack(db, qty=3)
    assert (await put(client, sid, {"status": "none", "copy": 1})).json()["sale"]["status"] == "none"
    assert (await put(client, sid, {"status": "listed", "copy": 3, "listings": [V]})).json()["sale"]["status"] == "listed"
    assert copies.combine([]) == "none" and copies.combine(["none", "listed"]) == "listed"
    assert copies.combine(["ready", "reserved", "withdrawn"]) == "none"   # old stored values are not a state any more


async def test_listed_value_is_asking_per_listed_copy(db, client):
    sid = await stack(db, qty=2)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [V, {**V, "platform": "ebay", "asking_price": 1200}]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "asking_price": 800}]})
    assert sale.listed_base(await doc(db, sid)) == 1200 + 800          # lowest ask per copy, summed (no x quantity)
    await put(client, sid, {"status": "none", "copy": 2})             # an unpublished copy has no listed value
    assert sale.listed_base(await doc(db, sid)) == 1200
    assert (await client.get("/api/collection/summary")).json()["listed_value"] == 1200
    rep = (await client.get("/api/collection/sales/report")).json()
    assert rep["by_status"] == {"listed": {"stacks": 1, "cards": 1}}
    assert rep["listed_value"] == 1200


async def test_whole_stack_put_keeps_old_behaviour(db, client):
    sid = await stack(db)
    s = (await put(client, sid, {"status": "listed", "listings": [V]})).json()["sale"]    # no copy = every copy
    assert s["copies"] == {"1": "listed", "2": "listed"} and sorted(l["copy"] for l in s["listings"]) == [1, 2]
    s = (await put(client, sid, {"status": "none"})).json()["sale"]
    assert s == {"status": "none", "listings": []} and "sale" not in await doc(db, sid)
    s = (await put(client, sid, {"status": "listed", "listings": [{**V, "copy": 2}]})).json()["sale"]
    assert s["copies"] == {"1": "none", "2": "listed"}


async def test_copy_bounds_and_guards(db, client):
    sid = await stack(db)
    assert (await put(client, sid, {"status": "listed", "copy": 3, "listings": [V]})).status_code == 422
    assert (await put(client, sid, {"status": "listed", "listings": [{**V, "copy": 5}]})).status_code == 422
    assert (await put(client, sid, {"status": "none", "copy": 0})).status_code == 422
    own = await stack(db, key="own", ownership="own")
    assert (await put(client, own, {"status": "listed", "copy": 1, "listings": [V]})).status_code == 409
    await db.decks.insert_one({"game": "pokemon", "name": "x", "cards": [{"stack_id": sid, "quantity": 1}]})
    assert (await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})).status_code == 409      # reserved by a deck
    assert (await put(client, sid, {"status": "none", "copy": 1})).status_code == 200       # clearing is always fine


async def test_legacy_sale_reads_as_copy_one(db, client):
    old = {"status": "listed", "listings": [{"platform": "vinted", "asking_price": 1500, "currency": "EUR", "asking_base": 1500}],
           "updated_at": datetime.now(timezone.utc)}
    sid = await stack(db, sale=old)
    item = (await client.get("/api/collection")).json()["items"][0]
    assert item["sale"]["copies"] == {"1": "listed", "2": "none"} and item["sale"]["listings"][0]["copy"] == 1
    assert sale.listed_base(await doc(db, sid)) == 1500
    old = await stack(db, key="r", sale={"status": "ready", "listings": []})   # written before the clean-up
    assert copies.copy_statuses(await doc(db, old)) == {1: "none", 2: "none"}


# ---- publishing per copy ------------------------------------------------------------------------------------------

async def test_two_copies_are_published_separately_with_their_own_photos(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    r = await confirm(client, row(f"{sid}#1"), row(f"{sid}#2", price=900))
    assert [x["ok"] for x in r["results"]] == [True, True]
    assert (await confirm(client, row(f"{sid}#2")))["results"][0]["error"] == "already in the queue"
    assert (await confirm(client, row(sid)))["results"][0]["error"] == "already in the queue"      # bare id = copy 1
    q = (await client.get("/api/publish/queue")).json()
    assert [(e["item_id"], e["copy"], e["photos"]) for e in q] == [(f"{sid}#1", 1, 2), (f"{sid}#2", 2, 1)]

    first = (await client.post("/api/publish/queue/next")).json()
    assert first["item_id"] == f"{sid}#1" and len(first["files"]) == 2
    assert (await client.post(f"/api/publish/queue/{first['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/11-a"})).status_code == 200
    s = (await doc(db, sid))["sale"]
    assert s["copies"] == {"1": "listed"} and [(l["copy"], l["url"]) for l in s["listings"]] == [(1, "https://www.vinted.nl/items/11-a")]

    second = (await client.post("/api/publish/queue/next")).json()
    assert second["item_id"] == f"{sid}#2" and len(second["files"]) == 1 and second["mode"] == "create"   # copy 1's link is not copy 2's
    assert (await client.post(f"/api/publish/queue/{second['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/22-b"})).status_code == 200
    s = (await doc(db, sid))["sale"]
    assert {l["copy"]: l["url"] for l in s["listings"]} == {1: "https://www.vinted.nl/items/11-a", 2: "https://www.vinted.nl/items/22-b"}
    assert s["copies"] == {"1": "listed", "2": "listed"} and {l["copy"]: l["asking_price"] for l in s["listings"]} == {1: 1500, 2: 900}


async def test_confirm_needs_photos_of_that_copy_and_a_real_copy(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    assert "no photos" in (await confirm(client, row(f"{sid}#2")))["results"][0]["error"]
    assert "copy not found" in (await confirm(client, row(f"{sid}#3")))["results"][0]["error"]
    assert (await confirm(client, row(f"{sid}#1")))["results"][0]["ok"] is True


async def test_update_of_copy_one_never_touches_copy_two(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [{**V, "url": "https://www.vinted.nl/items/11-a"}]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "url": "https://www.vinted.nl/items/22-b"}]})
    await confirm(client, row(f"{sid}#1", price=1400))
    item = (await client.post("/api/publish/queue/next")).json()
    assert item["mode"] == "update" and item["open_url"].endswith("/items/11/edit")
    await client.post(f"/api/publish/queue/{item['id']}/result", json={"state": "published"})
    ls = {l["copy"]: l for l in (await doc(db, sid))["sale"]["listings"]}
    assert ls[1]["asking_price"] == 1400 and ls[2]["asking_price"] == 1500 and ls[2]["url"].endswith("22-b")


async def test_remove_vinted_record_is_per_copy(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [{**V, "url": "https://www.vinted.nl/items/11-a"}]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "url": "https://www.vinted.nl/items/22-b"}]})
    r = await client.post(f"/api/publish/stack/{sid}%232/remove")
    assert r.status_code == 200 and r.json()["dropped_listings"] == 1
    d = await doc(db, sid)
    assert copies.copy_statuses(d) == {1: "listed", 2: "none"} and [l["copy"] for l in d["sale"]["listings"]] == [1]
    assert (await client.post(f"/api/publish/stack/{sid}%239/remove")).status_code == 404


# ---- selling / removing a copy ------------------------------------------------------------------------------------

async def test_selling_copy_one_keeps_copy_two_and_renumbers(db, client):
    sid = await stack(db, qty=3, cost=500)
    for c in (1, 2, 2, 3):
        await photo(client, sid, c)
    for c, price in ((1, 1500), (2, 1200), (3, 1000)):
        await put(client, sid, {"status": "listed", "copy": c, "listings": [{**V, "asking_price": price}]})
    await confirm(client, row(f"{sid}#1"), row(f"{sid}#2"), row(f"{sid}#3"))
    done = (await client.post("/api/publish/queue/next")).json()          # copy 1 was published once (history)
    await client.post(f"/api/publish/queue/{done['id']}/result", json={"state": "published", "url": "https://www.vinted.nl/items/1-a"})

    r = await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "price": 1500, "platform": "vinted", "copy": 1, "date": "2026-11-11"})
    assert r.status_code == 200 and (r.json()["quantity"], r.json()["deleted"], r.json()["delist"]) == (2, False, [])
    it = await doc(db, sid)
    assert it["quantity"] == 2 and it["sale"]["copies"] == {"1": "listed", "2": "listed"}
    assert {l["copy"]: l["asking_price"] for l in it["sale"]["listings"]} == {1: 1200, 2: 1000}     # 2 -> 1, 3 -> 2
    ph = sorted([(p["copy"], p["order"]) async for p in db.photos.find({"stack_id": sid})], key=lambda x: x[1])
    assert [c for c, _ in ph] == [1, 1, 2]                                                           # old copy 1 photo gone
    assert await db.photos.count_documents({"stack_id": sid, "cover": True}) == 1                   # cover passed on
    q = {e["item_id"]: e["state"] async for e in db.publish_queue.find({"state": {"$in": ["confirmed", "publishing"]}})}
    assert q == {f"{sid}#1": "confirmed", f"{sid}#2": "confirmed"}                                   # old #2 -> #1, old #3 -> #2
    gone = [e async for e in db.publish_queue.find({"state": {"$in": ["cancelled", "removed"]}})]
    assert [e["state"] for e in gone] == ["removed"]      # the sold copy's published entry is retired, history kept
    ex = (await client.get("/api/collection/exits")).json()[0]
    assert (ex["quantity"], ex["reason"], ex["platform"], ex["listed_days"]) == (1, "sold", "vinted", 10)
    # the queue entry that is now copy 1 publishes the photos that now are copy 1's (old copy 2's two photos)
    nxt = (await client.post("/api/publish/queue/next")).json()
    assert nxt["item_id"] == f"{sid}#1" and len(nxt["files"]) == 2


async def test_selling_the_listed_copy_delists_its_other_platforms_only(db, client):
    sid = await stack(db)
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [V, {**V, "platform": "ebay"}]})
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [{**V, "platform": "cardmarket"}]})
    r = await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "platform": "vinted", "copy": 2})
    assert r.json()["delist"] == ["ebay"] and r.json()["quantity"] == 1
    s = (await doc(db, sid))["sale"]
    assert s["copies"] == {"1": "listed"} and [l["platform"] for l in s["listings"]] == ["cardmarket"]


async def test_removing_the_last_listed_copy_clears_the_sale(db, client):
    sid = await stack(db)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})
    await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "copy": 1})
    assert "sale" not in await doc(db, sid)          # copy 2 was never for sale


async def test_copy_choice_guards_on_remove(db, client):
    sid = await stack(db, qty=2)
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "copy": 3})).status_code == 422
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "copy": 1, "quantity": 2})).status_code == 422
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "sold", "copy": 0})).status_code == 422
    own = await stack(db, key="own", ownership="own")
    assert (await client.post(f"/api/collection/{own}/remove", json={"reason": "sold", "copy": 1})).status_code == 409
    await db.decks.insert_one({"game": "pokemon", "name": "x", "cards": [{"stack_id": sid, "quantity": 2}]})
    assert (await client.post(f"/api/collection/{sid}/remove", json={"reason": "removed", "copy": 1})).status_code == 409
    assert (await doc(db, sid))["quantity"] == 2


async def test_plain_remove_still_takes_the_top_copy(db, client):
    sid = await stack(db, qty=2)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "asking_price": 900}]})
    await client.post(f"/api/collection/{sid}/remove", json={"reason": "removed"})
    it = await doc(db, sid)
    assert [l["asking_price"] for l in it["sale"]["listings"]] == [1500] and it["sale"]["copies"] == {"1": "listed"}
    assert [p["copy"] async for p in db.photos.find({"stack_id": sid})] == [1]


async def test_bulk_remove_drops_everything_of_the_stack(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await confirm(client, row(f"{sid}#1"), row(f"{sid}#2"))
    from app.services.collection import collection as svc
    out = await svc.remove_many(db, [sid], reason="removed")
    assert out["removed"] == 1 and out["copies"] == 2
    assert await db.photos.count_documents({"stack_id": sid}) == 0
    assert await db.publish_queue.count_documents({"state": {"$in": ["confirmed", "publishing"]}}) == 0
    assert (await client.post("/api/publish/queue/next")).json() is None      # nothing left to claim, no crash


async def test_patching_quantity_down_drops_the_top_copies_state(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [V]})
    r = await client.patch(f"/api/collection/{sid}", json={"quantity": 1})
    assert r.status_code == 200
    assert "sale" not in await doc(db, sid) and [p["copy"] async for p in db.photos.find({"stack_id": sid})] == [1]


async def test_scan_undo_drops_the_added_copy_with_its_listing_and_photos(db, client):
    sid = await stack(db, qty=2)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [V]})
    await confirm(client, row(f"{sid}#2"))
    ev = await db.scan_events.insert_one({"game": "pokemon", "at": datetime.now(timezone.utc), "kind": "add", "stack_id": sid, "card_id": CID,
                                          "label": "x", "quantity_added": 1, "quantity_after": 2})
    r = await client.post("/api/scan/undo", json={"event_id": str(ev.inserted_id)})
    assert r.status_code == 200, r.text
    it = await doc(db, sid)
    assert it["quantity"] == 1 and it["sale"]["copies"] == {"1": "listed"} and [l["copy"] for l in it["sale"]["listings"]] == [1]
    assert [p["copy"] async for p in db.photos.find({"stack_id": sid})] == [1]
    assert await db.publish_queue.count_documents({"state": {"$in": ["confirmed", "publishing"]}}) == 0


# ---- listing pack / reprice ---------------------------------------------------------------------------------------

async def test_pack_has_one_row_per_copy_with_its_photos(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await photo(client, sid, 2)
    body = {"ids": [sid], "platform": "vinted"}
    items = (await client.post("/api/collection/listing-pack", json=body)).json()["items"]
    assert [(i["item_id"], i["copy"], len(i["photos"])) for i in items] == [(f"{sid}#1", 1, 1), (f"{sid}#2", 2, 2)]
    assert all("Quantity available" not in i["description"] for i in items)
    one = (await client.post("/api/collection/listing-pack", json={"ids": [f"{sid}#2"], "platform": "vinted"})).json()
    assert [i["item_id"] for i in one["items"]] == [f"{sid}#2"] and one["missing"] == []
    bad = (await client.post("/api/collection/listing-pack", json={"ids": [f"{sid}#7"], "platform": "vinted"})).json()
    assert bad["items"] == [] and bad["missing"] == [f"{sid}#7"]
    cm = (await client.post("/api/collection/listing-pack", json={"ids": [sid], "platform": "cardmarket"})).json()["items"]
    assert [(i["item_id"], i["copy"]) for i in cm] == [(sid, None)]       # the stock sheet stays one row per stack


async def test_photos_zip_per_copy(db, client):
    sid = await stack(db)
    await photo(client, sid, 1)
    await photo(client, sid, 2)
    await photo(client, sid, 2)
    import zipfile
    z = lambda r: zipfile.ZipFile(io.BytesIO(r.content)).namelist()
    assert len(z(await client.get(f"/api/collection/{sid}/photos.zip?copy=2"))) == 2
    assert len(z(await client.get(f"/api/collection/{sid}/photos.zip?copy=1"))) == 1
    assert len(z(await client.get(f"/api/collection/{sid}/photos.zip"))) == 3


async def test_reprice_rows_and_confirm_are_per_copy(db, client):
    sid = await stack(db)
    await put(client, sid, {"status": "listed", "copy": 1, "listings": [V]})
    await put(client, sid, {"status": "listed", "copy": 2, "listings": [{**V, "asking_price": 900}]})
    rows = (await client.get("/api/reprice")).json()["rows"]
    assert sorted((r["copy"], r["asking_price"]) for r in rows) == [(1, 1500), (2, 900)]
    r = await client.post("/api/reprice/confirm", json={"item_id": sid, "platform": "vinted", "asking_price": 800, "copy": 2})
    assert r.status_code == 200
    ls = {l["copy"]: l for l in (await doc(db, sid))["sale"]["listings"]}
    assert ls[1]["asking_price"] == 1500 and ls[2]["asking_price"] == 800 and ls[2]["needs_platform_update"] is True


async def test_queue_entry_records_stack_and_copy(db, client):
    sid = await stack(db)
    await photo(client, sid, 2)
    await confirm(client, row(f"{sid}#2"))
    q = await db.publish_queue.find_one({"item_id": f"{sid}#2"})
    assert q["stack_id"] == sid and q["copy"] == 2 and q["payload"]["item_id"] == f"{sid}#2"
    assert copies.stack_of(q["item_id"]) == sid
