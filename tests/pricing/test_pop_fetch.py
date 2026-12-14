"""Step 15C: pop_fetch job (fetcher route) with a fake fetcher, no network."""
from pathlib import Path

from app.providers.fetcher import FetcherUnavailable, FetchResponse
from app.services.pricing import pop_fetch
from app.services.system import jobs

FX = Path(__file__).resolve().parents[1] / "fixtures" / "pop"
GAME = "<a href=\"/population-report/tcg/pok\u00e9mon/2/scarlet-and-violet/842/\">Scarlet &amp; Violet</a>"
SET_URL = ("https://www.cgccards.com/population-report/tcg/pok%C3%A9mon/2/scarlet-and-violet/842/"
           "scarlet-and-violet-151-mew-en/19754/")


class FakeClient:
    def __init__(self, pages=None, down=False):
        self.calls, self.down = [], down
        self.pages = pages if pages is not None else {1: (FX / "cgc_151_page8.html").read_text()}

    async def status(self):
        if self.down:
            raise FetcherUnavailable("down")
        return {}

    async def fetch(self, site, url, **kw):
        self.calls.append(url)
        if url.rstrip("/").endswith("/2"):
            return FetchResponse("ok", url, "t", GAME)
        if url.endswith("/842/"):
            return FetchResponse("ok", url, "t", (FX / "cgc_series_sv.html").read_text())
        n = int(url.split("page=")[1]) if "page=" in url else 1
        html = self.pages.get(n)
        return FetchResponse("ok", url, "t", html) if html else FetchResponse("error", url, None, None, "timeout")


async def seed(db, code="MEW", cards=True):
    await db.sets.insert_one({"_id": "pokemon:sv3pt5", "external_id": "sv3pt5", "name": "Scarlet & Violet 151",
                              "series": "Scarlet & Violet", "ptcgo_code": code, "release_date": "2023-09-22"})
    if cards:
        await db.cards.insert_many([
            {"_id": "pokemon:sv3pt5-205", "name": "Mew ex", "number": "205", "rarity": "Hyper Rare", "set": {"id": "sv3pt5"}},
            {"_id": "pokemon:sv3pt5-1", "name": "Bulbasaur", "number": "1", "rarity": "Common", "set": {"id": "sv3pt5"}}])
        await db.collection_items.insert_one({"card_id": "pokemon:sv3pt5-205", "quantity": 1})


async def test_run_maps_set_reads_pages_matches_and_stores_official(db):
    await seed(db)
    c = FakeClient()
    st = await pop_fetch.run("cgc", client=c)
    card = await db.cards.find_one({"_id": "pokemon:sv3pt5-205"})
    assert card["grade_pop"]["CGC"]["10"] == 1292 and card["grade_pop_meta"]["CGC"]["source"] == "cgc"
    assert card["grade_pop_meta"]["CGC"]["top"] == {"pristine": 172} and card["grade_pop_meta"]["CGC"]["url"] == SET_URL
    assert st["cards_updated"] == 1 and st["unmatched_n"] == 1 and st["sets_done"] == 1   # Bulbasaur not in the slice
    assert "1 cards updated" in st["summary"] and (await db.jobs.find_one({"type": "pop_fetch"}))["status"] == "ok"
    m = await db.grader_sets.find_one({"_id": "CGC|sv3pt5"})
    assert m["url"] == SET_URL and m["confirmed"] is False
    assert c.calls[-1].endswith("?page=2")   # stopped at the first empty page


async def test_stored_mapping_skips_the_hierarchy_pages(db):
    await seed(db)
    await pop_fetch.save_mapping(db, "CGC", await db.sets.find_one({}), SET_URL, True)
    c = FakeClient()
    await pop_fetch.run("CGC", client=c)
    assert all("page" in u or u == SET_URL for u in c.calls) and not any(u.endswith("/842/") for u in c.calls)


async def test_unknown_set_code_without_name_match_needs_confirm_and_nothing_is_guessed(db):
    await seed(db, code="ZZZ")
    await db.sets.update_one({}, {"$set": {"name": "Something Else"}})
    st = await pop_fetch.run("CGC", client=FakeClient())
    assert st["needs_confirm"][0]["set_id"] == "sv3pt5" and st["cards_updated"] == 0
    assert await db.grader_sets.count_documents({}) == 0
    assert (await db.jobs.find_one({"type": "pop_fetch"}))["status"] == "partial"


async def test_fetcher_down_is_an_error_not_a_crash(db):
    await seed(db)
    st = await pop_fetch.run("CGC", client=FakeClient(down=True))
    j = await db.jobs.find_one({"type": "pop_fetch"})
    assert j["status"] == "error" and "fetcher not running" in j["error"] and st["cards_updated"] == 0


async def test_second_run_while_running_is_refused(db):
    await seed(db)
    await jobs.start(db, "pop_fetch")
    try:
        await pop_fetch.run("CGC", client=FakeClient())
        raise AssertionError("expected JobRunning")
    except jobs.JobRunning:
        pass


async def test_official_pop_survives_a_later_pricecharting_fetch(db):
    from app.services.pricing.sales import store_grade_pop
    await seed(db)
    await pop_fetch.run("CGC", client=FakeClient())
    await store_grade_pop(db, "pokemon:sv3pt5-205", {"CGC": {str(g): 1 for g in range(1, 11)}})
    assert (await db.cards.find_one({"_id": "pokemon:sv3pt5-205"}))["grade_pop"]["CGC"]["10"] == 1292


async def test_unsupported_grader_and_extension_grader_are_rejected(db):
    for g in ("XYZ",):
        try:
            await pop_fetch.run(g, client=FakeClient())
            raise AssertionError("expected ValueError")
        except ValueError:
            pass


# ---- API -------------------------------------------------------------------------------------------------------------

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture
async def api(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def test_api_graders_confirm_and_validation(api, db):
    await seed(db, cards=False)
    assert {"grader": "CGC", "via": "fetcher", "label": "CGC"} in (await api.get("/api/admin/pop-graders")).json()
    assert (await api.post("/api/admin/pop-fetch", json={"grader": "xyz"})).status_code == 400
    bad = await api.post("/api/admin/pop-sets", json={"grader": "CGC", "set_id": "sv3pt5", "url": "https://evil.example/x/1/"})
    assert bad.status_code == 400
    ok = await api.post("/api/admin/pop-sets", json={"grader": "cgc", "set_id": "sv3pt5", "url": SET_URL})
    assert ok.status_code == 200 and ok.json()["confirmed"] is True
    assert (await api.post("/api/admin/pop-sets", json={"grader": "CGC", "set_id": "nope", "url": SET_URL})).status_code == 404
    assert (await api.post("/api/admin/pop-fetch/control", json={"action": "cancel"})).status_code == 409
    assert (await api.get("/api/admin/pop-fetch/current")).json() is None
