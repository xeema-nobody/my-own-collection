"""Step 14A: the manual "Run daily update" job."""
import httpx
import pytest

from app.main import app
from app.providers.fetcher import FetcherUnavailable
from app.providers.price.base import AdapterResult
from app.services.pricing import price_fetch as pf
from app.services.system import daily_update as du
from app.services.system import jobs
from tests.pricing.test_price_fetch import PC_URL, FakeProvider, log_ok, own, providers, pt, seed


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


@pytest.fixture
def calls(monkeypatch):
    """Every phase stubbed; records the order."""
    out = []

    async def refresh(scope="tracked", trigger="manual", **kw):
        out.append("refresh")
        return {"cards": 3, "errors": 0}

    async def take_all(db):
        out.append("snapshot")

    async def alerts_eval(db):
        out.append("alerts")

    async def reprice_eval(db):
        out.append("reprice")
        return {"price_moves": 2, "sold_comps": 1}

    async def status(self):
        out.append("fetcher")
        return {"sites": {}}

    async def fetch(cards, client=None, trigger="manual", **kw):
        out.append(("fetch", list(cards), trigger))
        return {"ok_cards": len(cards), "failed": 0, "needs_match": 0}

    monkeypatch.setattr(du, "refresh_prices", refresh)
    monkeypatch.setattr(du, "take_all", take_all)
    monkeypatch.setattr(du.alerts, "evaluate", alerts_eval)
    monkeypatch.setattr(du.reprice, "evaluate", reprice_eval)
    monkeypatch.setattr("app.providers.fetcher.FetcherClient.status", status)
    monkeypatch.setattr(du, "fetch_prices", fetch)
    return out


async def test_phases_run_in_order_one_job_record(db, calls):
    [a, b] = await seed(db, "1", "2")
    await own(db, a, b)
    stats = await du.run()
    assert [c if isinstance(c, str) else c[0] for c in calls] == ["refresh", "fetcher", "fetch", "snapshot", "alerts", "reprice"]
    assert [p["name"] for p in stats["phases"]] == ["refresh", "fetch", "snapshot", "evaluate"]
    assert all(p["status"] == "ok" for p in stats["phases"])
    assert "2 stacks moved, 1 new sold comps" in stats["summary"]
    [job] = await db.jobs.find({"type": "daily_update"}).to_list(None)
    assert job["status"] == "ok" and job["stats"]["phase"] is None


async def test_fetcher_down_skips_fetch_runs_the_rest(db, calls, monkeypatch):
    async def down(self):
        raise FetcherUnavailable("not running")
    monkeypatch.setattr("app.providers.fetcher.FetcherClient.status", down)
    stats = await du.run()
    by = {p["name"]: p for p in stats["phases"]}
    assert by["fetch"]["status"] == "skipped" and "fetcher not running" in by["fetch"]["detail"]
    assert by["snapshot"]["status"] == "ok" and by["evaluate"]["status"] == "ok"
    assert "fetch skipped" in stats["summary"]
    assert (await db.jobs.find_one({"type": "daily_update"}))["status"] == "partial"
    assert not any(isinstance(c, tuple) for c in calls)


async def test_phase_failure_is_isolated(db, calls, monkeypatch):
    async def boom(*a, **k):
        raise RuntimeError("api down")
    monkeypatch.setattr(du, "refresh_prices", boom)
    stats = await du.run()
    assert stats["phases"][0]["status"] == "error" and "api down" in stats["phases"][0]["detail"]
    assert [p["status"] for p in stats["phases"][1:]] == ["ok"] * 3
    assert (await db.jobs.find_one({"type": "daily_update"}))["status"] == "partial"


async def test_busy_refresh_is_skipped_not_fatal(db, calls, monkeypatch):
    async def busy(*a, **k):
        raise jobs.JobRunning("price_refresh already running")
    monkeypatch.setattr(du, "refresh_prices", busy)
    stats = await du.run()
    assert stats["phases"][0] == {"name": "refresh", "status": "skipped", "detail": "already running"}


async def test_second_run_while_running_is_409(db, client, calls):
    await jobs.start(db, "daily_update")
    r = await client.post("/api/admin/daily-update")
    assert r.status_code == 409
    with pytest.raises(jobs.JobRunning):
        await du.run()


async def test_endpoint_starts_and_current_reports_due(db, client, calls):
    cur = (await client.get("/api/admin/daily-update/current")).json()
    assert cur["due"] is True and cur["last_success"] is None and cur.get("status") is None
    assert (await client.post("/api/admin/daily-update")).status_code == 202
    for _ in range(50):
        import asyncio
        await asyncio.sleep(0.05)
        cur = (await client.get("/api/admin/daily-update/current")).json()
        if cur.get("status") == "ok":
            break
    assert cur["status"] == "ok" and cur["due"] is False and cur["age_h"] < 1 and "refresh ok" in cur["stats"]["summary"]


async def test_fresh_cards_are_skipped_by_the_fetch(db, monkeypatch, calls):
    """The fetch phase reuses fetch_prices: a card fetched in the last 24 h costs no request."""
    [a, b] = await seed(db, "1", "2")
    await own(db, a, b)
    await log_ok(db, a, 0)                       # a fetched today
    prov = FakeProvider("pricecharting", default=AdapterResult("ok", points=[pt("pricecharting")], url=PC_URL))

    async def real(cards, client=None, trigger="manual", **kw):
        return await pf.fetch_prices(cards, ["pricecharting"], provider_for=providers(pricecharting=prov), client=client,
                                     trigger=trigger)
    monkeypatch.setattr(du, "fetch_prices", real)

    async def status(self):
        return {"sites": {}}
    monkeypatch.setattr("app.providers.fetcher.FetcherClient.status", status)
    await du.run()
    assert [c for c, _ in prov.calls] == [b]     # b first (stalest), a skipped as fresh
    job = await db.jobs.find_one({"type": "price_fetch"})
    assert job["stats"]["skipped_cached"] == 1


async def test_fetch_capped_and_stalest_first(db, calls, monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "scheduler_fetch_cap", 1)
    [a, b] = await seed(db, "1", "2")
    await own(db, a, b)
    await log_ok(db, a, 3)
    await du.run()
    fetch = next(c for c in calls if isinstance(c, tuple))
    assert fetch[1] == [b]                        # never fetched = oldest; cap 1
