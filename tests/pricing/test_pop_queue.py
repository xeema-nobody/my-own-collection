"""Step 15E: PSA pop through the extension queue (no network, fixtures)."""
from pathlib import Path

import httpx
import pytest

from app.main import app
from app.services.pricing import pop_queue as q
from app.services.system import jobs

FX = Path(__file__).resolve().parents[1] / "fixtures" / "pop"
rd = lambda n: (FX / n).read_text()
SET_URL = "https://www.psacard.com/pop/tcg-cards/2023/pokemon-mew-en-151/249030"


async def seed(db, code="MEW", name="Scarlet & Violet 151", released="2023-09-22"):
    await db.sets.insert_one({"_id": "pokemon:sv3pt5", "external_id": "sv3pt5", "name": name, "series": "Scarlet & Violet",
                              "ptcgo_code": code, "release_date": released})
    await db.cards.insert_many([
        {"_id": "pokemon:sv3pt5-205", "name": "Mew ex", "number": "205", "rarity": "Hyper Rare", "set": {"id": "sv3pt5"}},
        {"_id": "pokemon:sv3pt5-1", "name": "Bulbasaur", "number": "1", "rarity": "Common", "set": {"id": "sv3pt5"}}])
    await db.collection_items.insert_one({"card_id": "pokemon:sv3pt5-205", "quantity": 1})


async def work(db, pages: dict, final_url=None):
    """What the extension does: claim, 'open', post the matching fixture."""
    seen = []
    while (it := await q.claim_next(db)):
        seen.append(it["kind"])
        await q.submit_page(db, it["id"], pages[it["kind"]], final_url or it["url"].replace("#moc-pop", ""))
    return seen


PAGES = {"category": rd("psa_category_tcg.html"), "year": rd("psa_year_2023.html"), "set": rd("psa_set_mew_en_151.html")}


async def test_full_run_category_year_set_stores_official_psa_pop(db):
    await seed(db)
    out = await q.start_run("psa")
    assert out["open_url"] == "https://www.psacard.com/pop/tcg-cards/156940#moc-pop" and out["items"] == 2   # category + (blocked) year; the set item comes later
    assert await work(db, PAGES) == ["category", "year", "set"]
    c = await db.cards.find_one({"_id": "pokemon:sv3pt5-205"})
    assert c["grade_pop"]["PSA"]["10"] == 6116 and c["grade_pop_meta"]["PSA"]["source"] == "psa"
    assert c["grade_pop_meta"]["PSA"]["url"] == SET_URL
    assert (await db.cards.find_one({"_id": "pokemon:sv3pt5-1"}))["grade_pop"]["PSA"]["10"] == 64   # plain, not the reverse row
    m = await db.grader_sets.find_one({"_id": "PSA|sv3pt5"})
    assert m["url"] == SET_URL and m["confirmed"] is False
    assert (await db.grader_sets.find_one({"_id": "PSA|year|2023"}))["url"].endswith("/2023/227655")
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "ok" and "2 cards updated" in j["stats"]["summary"] and j["stats"]["queue"]["done"] == 3


async def test_second_run_uses_the_stored_mapping_and_goes_straight_to_the_set(db):
    await seed(db)
    await q.start_run("PSA")
    await work(db, PAGES)
    out = await q.start_run("PSA")
    assert out["items"] == 1 and out["open_url"] == SET_URL + "#moc-pop"
    assert await work(db, PAGES) == ["set"]


async def test_set_without_an_english_psa_page_is_needs_confirm_never_guessed(db):
    await seed(db, code="OBF", name="Obsidian Flames")
    await q.start_run("PSA")
    await work(db, PAGES)
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "partial" and j["stats"]["needs_confirm"][0]["set_id"] == "sv3pt5"
    assert await db.grader_sets.find_one({"_id": "PSA|sv3pt5"}) is None
    assert (await db.cards.find_one({"_id": "pokemon:sv3pt5-205"})).get("grade_pop") is None


async def test_login_page_stops_the_whole_run_and_asks_to_log_in(db):
    await seed(db)
    await q.start_run("PSA")
    it = await q.claim_next(db)
    r = await q.submit_page(db, it["id"], "<html></html>", "https://app.collectors.com/signin?b=psa")
    assert r["stopped"] and "log in to PSA" in r["reason"]
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "partial" and "log in" in j["error"]
    assert await q.claim_next(db) is None and await db.pop_queue.count_documents({"state": "waiting"}) == 0


async def test_challenge_title_and_explicit_blocked_flag_stop_the_run(db):
    await seed(db)
    await q.start_run("PSA")
    it = await q.claim_next(db)
    r = await q.submit_page(db, it["id"], "x", "https://www.psacard.com/pop/tcg-cards/156940", title="Just a moment...")
    assert r["stopped"]
    await seed_again(db)


async def seed_again(db):
    await db.jobs.delete_many({})
    await db.pop_queue.delete_many({})
    await q.start_run("PSA")
    it = await q.claim_next(db)
    assert (await q.fail_item(db, it["id"], "challenge on page", blocked=True))["stopped"]


async def test_failed_set_page_is_recorded_and_the_run_still_ends(db):
    await seed(db)
    await q.start_run("PSA")
    await work(db, PAGES)
    await q.start_run("PSA")
    it = await q.claim_next(db)
    await q.fail_item(db, it["id"], "table did not appear")
    j = await db.jobs.find_one({"type": "pop_fetch"}, sort=[("started_at", -1)])
    assert j["status"] == "partial" and any("table did not appear" in e for e in j["stats"]["errors"])


async def test_empty_set_table_fails_that_item_not_the_run(db):
    await seed(db)
    await q.start_run("PSA")
    pages = {**PAGES, "set": "<html>no table</html>"}
    await work(db, pages)
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "partial" and any("no table" in e for e in j["stats"]["errors"])


async def test_cancel_drops_waiting_items_and_ends_cancelled(db):
    await seed(db)
    await q.start_run("PSA")
    await q.claim_next(db)
    assert await q.cancel_run(db) is True
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "cancelled" and await q.claim_next(db) is None
    assert await q.cancel_run(db) is False


async def test_only_one_run_at_a_time_and_unknown_items_404(db):
    await seed(db)
    await q.start_run("PSA")
    with pytest.raises(jobs.JobRunning):
        await q.start_run("PSA")
    with pytest.raises(q.QueueError):
        await q.submit_page(db, "64b64b64b64b64b64b64b64b", "x")
    with pytest.raises(q.QueueError):
        await q.fail_item(db, "not-an-id", "x")


# ---- API (what the extension calls, and what the Settings button calls) ---------------------------------------------

@pytest.fixture
async def api(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def test_api_start_returns_open_url_and_extension_endpoints_work(api, db):
    await seed(db)
    assert (await api.post("/api/pop/queue/next")).json() is None                      # nothing running
    r = await api.post("/api/admin/pop-fetch", json={"grader": "psa", "scope": "owned"})
    assert r.status_code == 202 and r.json()["open_url"].endswith("/pop/tcg-cards/156940#moc-pop")
    assert (await api.post("/api/admin/pop-fetch", json={"grader": "psa"})).status_code == 409
    it = (await api.post("/api/pop/queue/next")).json()
    assert it["kind"] == "category"
    ok = await api.post(f"/api/pop/queue/{it['id']}/page", json={"html": PAGES["category"], "final_url": it["url"]})
    assert ok.json() == {"ok": True}
    it = (await api.post("/api/pop/queue/next")).json()
    bad = await api.post(f"/api/pop/queue/{it['id']}/fail", json={"reason": "x"})
    assert bad.status_code == 200
    assert (await api.post("/api/pop/queue/nope/page", json={"html": "x"})).status_code == 404
    cur = (await api.get("/api/admin/pop-fetch/current")).json()
    assert cur["stats"]["via"] == "extension" and cur["status"] == "partial"      # the failed year page ended the run
    assert (await api.post("/api/admin/pop-fetch/control", json={"action": "cancel"})).status_code == 409
    g = (await api.get("/api/admin/pop-graders")).json()
    assert {"grader": "PSA", "via": "extension", "label": "PSA"} in g
