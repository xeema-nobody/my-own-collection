import io
import zipfile
from datetime import datetime, timezone

import httpx
import pytest
from PIL import Image

from app.main import app
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def jpeg(color):
    buf = io.BytesIO()
    Image.new("RGB", (400, 300), color).save(buf, "JPEG")
    return buf.getvalue()


async def stack(db, num="1", priced=True, qty=1, grading=None, condition="NM", language="en", key=None):
    cid = f"pokemon:a-{num}"
    if not await db.cards.find_one({"_id": cid}):
        await db.cards.insert_one(make_card("a", num, priced=priced))
        if priced:
            now = datetime.now(timezone.utc)
            await db.cards.update_one({"_id": cid}, {"$set": {
                "latest_price.cardmarket.market.raw._": {"market": 2000, "currency": "EUR", "as_of": now,
                                                          "observed_on": now.strftime("%Y-%m-%d")},
                "latest_price.tcgplayer.market.raw.holofoil": {"market": 1500, "currency": "EUR", "as_of": now,
                                                                "observed_on": now.strftime("%Y-%m-%d")}}})
    r = await db.collection_items.insert_one({
        "stack_key": key or f"k{num}{grading}", "card_id": cid, "variant": None, "language": language,
        "condition": None if grading else condition, "grading": grading, "quantity": qty, "acquired": None,
        "created_at": datetime.now(timezone.utc)})
    return str(r.inserted_id)


async def pack(client, ids, **kw):
    r = await client.post("/api/collection/listing-pack", json={"ids": ids, **kw})
    assert r.status_code == 200, r.text
    return r.json()


async def test_raw_text_and_price_strategies(db, client):
    sid = await stack(db, language="ja")
    market = (await pack(client, [sid]))["items"][0]
    assert market["price"] and "Near Mint" in market["description"] and "Japanese" in market["description"]
    assert market["title"].startswith("Charizard") and "Japanese" in market["title"]
    under = (await pack(client, [sid], strategy="under", pct=10))["items"][0]["price"]
    floor = (await pack(client, [sid], strategy="floor"))["items"][0]["price"]
    assert under == round(market["price"] * 0.9) or abs(under - market["price"] * 0.9) <= 1
    assert floor <= market["price"]


async def test_price_is_per_copy(db, client):
    one, three = await stack(db, "1", qty=1), await stack(db, "1", qty=3, key="x")
    a = (await pack(client, [one]))["items"][0]["price"]
    b = (await pack(client, [three]))["items"][0]["price"]
    assert abs(a - b) <= 1


async def test_no_price_is_none_with_warning_never_zero(db, client):
    sid = await stack(db, "2", priced=False)
    it = (await pack(client, [sid]))["items"][0]
    assert it["price"] is None and any("needs price" in w for w in it["warnings"])


async def test_slab_text_has_grade_and_cert(db, client):
    g = {"company": "PSA", "grade": 9, "cert_number": "123456", "report_url": "https://www.psacard.com/cert/123456"}
    sid = await stack(db, "3", grading=g)
    it = (await pack(client, [sid]))["items"][0]
    assert "PSA 9" in it["title"] and "cert 123456" in it["description"] and "psacard.com" in it["description"]


async def test_vinted_title_cut_with_warning_and_missing_reported(db, client):
    sid = await stack(db, "4")
    await db.cards.update_one({"_id": "pokemon:a-4"}, {"$set": {"name": "X" * 150}})
    r = await pack(client, [sid, "64b000000000000000000000"])
    assert len(r["items"][0]["title"]) <= 100 and any("title cut" in w for w in r["items"][0]["warnings"])
    assert r["missing"] == ["64b000000000000000000000"]


async def test_photos_cover_first_and_zip(db, client):
    sid = await stack(db, "5")
    p1 = (await client.post(f"/api/collection/{sid}/photos", content=jpeg((255, 0, 0)))).json()
    p2 = (await client.post(f"/api/collection/{sid}/photos", content=jpeg((0, 255, 0)))).json()
    await client.patch(f"/api/photos/{p2['id']}", json={"cover": True})
    it = (await pack(client, [sid]))["items"][0]
    assert it["photos"] == [p2["id"], p1["id"]] and "no photos" not in it["warnings"]
    z = await client.get(f"/api/collection/{sid}/photos.zip")
    assert z.headers["content-type"] == "application/zip"
    assert zipfile.ZipFile(io.BytesIO(z.content)).namelist() == ["01.jpg", "02.jpg"]
    other = await stack(db, "6")
    assert (await client.get(f"/api/collection/{other}/photos.zip")).status_code == 404


async def test_cardmarket_sheet_skips_slabs_and_maps_condition(db, client):
    raw = await stack(db, "7", condition="LP", qty=2)
    slab = await stack(db, "8", grading={"company": "PSA", "grade": 10})
    pk = await pack(client, [raw, slab], platform="cardmarket")
    assert any("slab" in w for w in pk["items"][1]["warnings"])
    r = await client.get(f"/api/collection/listing-pack.csv?ids={raw},{slab}")
    lines = r.text.strip().splitlines()
    assert r.headers["content-type"].startswith("text/csv") and len(lines) == 2
    assert lines[0] == "name,set,number,language,condition,quantity,price,comment"
    assert ",EX,2," in lines[1]


async def test_mark_listed_uses_existing_sale_endpoint(db, client):
    sid = await stack(db, "9")
    price = (await pack(client, [sid]))["items"][0]["price"]
    r = await client.put(f"/api/collection/{sid}/sale", json={"status": "listed", "listings": [
        {"platform": "vinted", "asking_price": price, "listed_at": "2026-11-11"}]})
    assert r.json()["sale"]["status"] == "listed"


async def test_vinted_mapping_defaults_raw_vs_slab(db, client):
    raw = await stack(db, "5")
    slab = await stack(db, "6", grading={"company": "PSA", "grade": 9}, key="slab6")
    items = {i["stack_id"]: i for i in (await pack(client, [raw, slab]))["items"]}
    assert (items[raw]["vinted_condition"], items[raw]["vinted_parcel"], items[raw]["slab"]) == ("Very good", "small", False)
    assert (items[slab]["vinted_condition"], items[slab]["vinted_parcel"], items[slab]["slab"]) == ("New without tags", "medium", True)


def _row(card, **item):
    base = {"quantity": 1, "language": "en", "condition": "NM", "grading": None, "variant": "holofoil"}
    return {"item": {**base, **item}, "card": card}


def test_text_trainer_gallery_dropped_when_number_says_it():
    from app.services.trade.listing_pack import _text
    card = {"name": "Spiritomb", "number": "TG09", "rarity": "Trainer Gallery Rare Holo", "variants": ["holofoil"],
            "set": {"name": "Lost Origin Trainer Gallery"}}
    title, desc = _text(_row(card))
    assert title == "Spiritomb - Lost Origin TG09 - NM"
    assert "Trainer Gallery" not in desc and "Rarity" not in desc and "Variant" not in desc
    assert desc.startswith("✨ Spiritomb - Lost Origin TG09") and "Condition: Near Mint" in desc
    assert "sleeve" not in desc and "toploader" not in desc and "📦" in desc and "💬" in desc


def test_text_reprint_sets_use_a_vinted_set_name_and_no_old_number():
    from app.services.trade.listing_pack import _text
    card = {"name": "Cleffa", "number": "20", "variants": ["holofoil"], "set": {"id": "cel25c", "name": "Celebrations: Classic Collection"}}
    title, desc = _text(_row(card))
    assert title == "Cleffa - Celebrations 25th - NM"
    assert desc.startswith("✨ Cleffa - Celebrations 25th\n") and "Classic Collection" not in desc and "20" not in desc.split("\n")[0]
    oak = {**card, "name": "Imposter Professor Oak", "number": "73"}
    assert _text(_row(oak))[0] == "Imposter Professor Oak - Celebrations 25th - NM"
    assert _text(_row({**card, "set": {"id": "me55c", "name": "30th Celebration: Classic Collection"}}))[0] == "Cleffa - 30th Celebration - NM"
    assert _text(_row({**card, "set": {"id": "30th-c", "name": "30th Classic Collection"}}))[0] == "Cleffa - 30th Classic Collection - NM"


def test_text_main_celebrations_keeps_its_number_and_svp_names_are_unified():
    from app.services.trade.listing_pack import _text
    lugia = {"name": "Lugia", "number": "22", "variants": ["holofoil"], "set": {"id": "cel25", "name": "Celebrations"}}
    assert _text(_row(lugia))[0] == "Lugia - Celebrations 22 - NM"
    for n in ("SVP Black Star Promos", "Scarlet & Violet Black Star Promos", "Scarlet & Violet Promos"):
        pk = {"name": "Toxel", "number": "119", "variants": ["holofoil"], "set": {"id": "svp", "name": n}}
        assert _text(_row(pk))[0] == "Toxel - Scarlet & Violet Promos 119 - NM"


def test_text_variant_only_when_card_has_several_and_never_rarity():
    from app.services.trade.listing_pack import _text
    card = {"name": "Alcremie VMAX", "number": "23", "rarity": "Rare Holo VMAX", "variants": ["normal", "holofoil"],
            "set": {"name": "Champion's Path"}}
    title, desc = _text(_row(card))
    assert title == "Alcremie VMAX - Champion's Path 23 - NM"
    assert "Rarity" not in desc and "Variant: Holo" in desc
    assert "Variant: Master Ball" in _text(_row({**card, "variants": ["normal", "masterBall"]}, variant="masterBall"))[1]


async def test_vinted_description_ends_with_min_order_and_offers_after_two_empty_lines(db, client):
    from app.services.trade.listing_pack import MIN_ORDER_LINE, OFFERS_LINE
    desc = (await pack(client, [await stack(db)]))["items"][0]["description"]
    assert desc.endswith(f"\n\n\n{MIN_ORDER_LINE}\n{OFFERS_LINE}")
    assert "€5" in MIN_ORDER_LINE


def test_footer_survives_the_length_cut_and_mystery_gets_only_the_offers_line():
    from app.services.trade.listing_pack import MIN_ORDER_LINE, OFFERS_LINE, with_footer
    warnings: list[str] = []
    out = with_footer("x" * 5000, 2000, warnings)
    assert len(out) <= 2000 and out.endswith(OFFERS_LINE) and MIN_ORDER_LINE in out and warnings
    assert MIN_ORDER_LINE not in with_footer("body", 2000, min_order=False)


def test_text_condition_code_in_title_full_name_in_description():
    from app.services.trade.listing_pack import CM_COND, _text
    card = {"name": "Spiritomb", "number": "TG09", "rarity": "Rare", "variants": ["holofoil"], "set": {"name": "Lost Origin"}}
    title, desc = _text(_row(card, condition="EX"))
    assert title == "Spiritomb - Lost Origin TG09 - EX" and "Condition: Excellent" in desc
    assert CM_COND["EX"] == "EX"


async def test_copy_condition_endpoint_title_filter_and_renumber(db, client):
    sid = await stack(db, qty=3)
    r = await client.put(f"/api/collection/{sid}/copies/2/condition", json={"condition": "EX"})
    assert r.status_code == 200 and r.json()["copy_conditions"] == {"2": "EX"}
    assert (await client.put(f"/api/collection/{sid}/copies/4/condition", json={"condition": "EX"})).status_code == 422
    # each copy's own condition in its title / description
    items = {i["copy"]: i for i in (await pack(client, [f"{sid}#1", f"{sid}#2"]))["items"]}
    assert items[1]["title"].endswith(" - NM") and items[2]["title"].endswith(" - EX") and "Condition: Excellent" in items[2]["description"]
    # filter + facets count the stack for every condition one of its copies has
    for cond in ("NM", "EX"):
        assert (await client.get("/api/collection", params={"condition": cond})).json()["total"] == 1
    assert (await client.get("/api/collection", params={"condition": "LP"})).json()["total"] == 0
    # selling copy 1 renumbers: the EX copy becomes copy 1
    await client.post(f"/api/collection/{sid}/remove", json={"quantity": 1, "copy": 1, "reason": "removed"})
    it = await db.collection_items.find_one({"stack_key": "k1None"})
    assert it["quantity"] == 2 and it["copy_conditions"] == {"1": "EX"}
    # back to the stack's condition drops the override
    await client.put(f"/api/collection/{sid}/copies/1/condition", json={"condition": "NM"})
    assert "copy_conditions" not in await db.collection_items.find_one({"stack_key": "k1None"})


async def test_copy_condition_refused_for_slab(db, client):
    sid = await stack(db, grading={"company": "PSA", "grade": 9}, key="slab1")
    assert (await client.put(f"/api/collection/{sid}/copies/1/condition", json={"condition": "EX"})).status_code == 422
