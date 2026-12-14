"""Manual "Run daily update" (roadmap Step 14A): the work the scheduler does at 04:00-06:00, on demand.

Order: tracked price refresh (catalog API) -> scraped fetch of the stalest owned / wishlisted cards (host fetcher) ->
snapshot -> alert rules + listings digest. One `daily_update` job record with one entry per phase. A phase that fails or
cannot run (fetcher down, another refresh running) is recorded and the rest still runs. Reuses the existing functions."""
import logging
from datetime import timezone

from app.config import enabled_games, settings
from app.core.time import utcnow
from app.db.mongo import get_db
from app.game import use_game
from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.services.pricing.price_fetch import fetch_prices, stalest_owned, summary_text
from app.services.pricing.refresh import refresh_prices
from app.services.pricing.snapshots import take_all
from app.services.system import alerts, jobs
from app.services.trade import reprice

log = logging.getLogger(__name__)
TYPE = "daily_update"
DUE_AFTER_H = 24


async def _refresh(db, trigger: str) -> str:
    s = await refresh_prices("tracked", trigger=trigger)
    return f"{s['cards']} cards" + (f", {s['errors']} set errors" if s["errors"] else "")


async def _fetch(db, trigger: str) -> str:
    client = FetcherClient(unattended=True)   # a run nobody watches must not wait for a login
    await client.status()                      # FetcherUnavailable -> "fetch skipped"
    cards = await stalest_owned(db, settings.scheduler_fetch_cap, settings.scheduler_fetch_wishlist)
    if not cards:
        return "nothing to fetch"
    return summary_text(await fetch_prices(cards, client=client, trigger=trigger))


async def _snapshot(db, trigger: str) -> str:
    await take_all(db)
    return "taken"


async def _evaluate(db, trigger: str) -> str:
    moved = sold = 0
    for g in enabled_games():
        with use_game(g):
            await alerts.evaluate(db)
            out = await reprice.evaluate(db)
            moved, sold = moved + out["price_moves"], sold + out["sold_comps"]
    return f"{moved} stacks moved, {sold} new sold comps" if moved or sold else "nothing new"


PHASES = (("refresh", _refresh), ("fetch", _fetch), ("snapshot", _snapshot), ("evaluate", _evaluate))


async def run(trigger: str = "manual", phases=PHASES) -> dict:
    """Raises `jobs.JobRunning` when one is already running. Never raises otherwise."""
    db = get_db()
    job = await jobs.start(db, TYPE, trigger)
    stats: dict = {"phase": None, "phases": [], "summary": None}
    try:
        for name, fn in phases:
            stats["phase"] = name
            await jobs.progress(db, job, stats)
            try:
                entry = {"name": name, "status": "ok", "detail": await fn(db, trigger)}
            except jobs.JobRunning:
                entry = {"name": name, "status": "skipped", "detail": "already running"}
            except FetcherUnavailable as e:
                entry = {"name": name, "status": "skipped", "detail": f"fetcher not running ({e})"}
            except Exception as e:  # noqa: BLE001 - one phase failing must not stop the others
                log.exception("daily update phase %s failed", name)
                entry = {"name": name, "status": "error", "detail": str(e)}
            stats["phases"].append(entry)
        stats["phase"] = None
        stats["summary"] = "; ".join(f"{p['name']} {p['status']}" + (f" ({p['detail']})" if p["detail"] else "")
                                     for p in stats["phases"])
        bad = [p for p in stats["phases"] if p["status"] != "ok"]
        status = "ok" if not bad else "error" if len(bad) == len(stats["phases"]) else "partial"
        await jobs.finish(db, job, status, stats)
    except Exception as e:  # noqa: BLE001
        await jobs.finish(db, job, "error", stats, str(e))
        raise
    return stats


async def status(db) -> dict:
    """Last run for the buttons: the latest job (same shape as the other jobs) plus its age and whether an update is due (last success older than 24 h)."""
    cur = await jobs.current(db, TYPE)
    last = await jobs.last_success(db, TYPE)
    now = utcnow()
    if last is not None and last.tzinfo is None:
        last = last.replace(tzinfo=timezone.utc)
    age_h = round((now - last).total_seconds() / 3600, 1) if last else None
    return {**(cur or {}), "last_success": last.isoformat() if last else None, "age_h": age_h,
            "due": last is None or (now - last).total_seconds() >= DUE_AFTER_H * 3600}
