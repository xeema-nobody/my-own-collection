from fastapi import APIRouter, HTTPException, Query

from app.api.deps import ensure_idle, get_db, spawn
from app.config import enabled_games, settings
from app.jobs import scheduler as sched
from app.db.models import FetchControlIn, FetchIn, PopFetchIn, PopSetIn
from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.providers.price import registry_json
from app.services.catalog_import import import_catalog, incomplete_sets
from app.services import catalog_audit, catalog_enrich, catalog_images, catalog_ja, jobs as jobs_svc
from app.services.price_fetch import fetch_prices, resolve_bulk, resolve_targets
from app.services.refresh import SCOPES, refresh_prices
from app.db import migrate_game_v1, migrate_ownership_v1
from app.services.snapshots import take_all
from app.services import daily_update, pop_fetch, pop_queue
from app.providers.pop import psa as pop_psa
from app.providers.pop import cgc as pop_cgc

router = APIRouter(prefix="/api/admin", tags=["admin"])


def _tcg(tcg: str) -> str:
    """Admin routes are not game-gated: the UI passes the active game as `tcg`."""
    if tcg not in enabled_games():
        raise HTTPException(400, f"game {tcg!r} is not enabled")
    return tcg


@router.get("/catalog/available-sets")
async def catalog_available_sets(tcg: str = "mtg"):
    """The provider's live set list for a game (one request, no cards) with how many cards we hold: a game with
    nothing imported yet has no sets in the database to pick from."""
    from app.services.catalog_provider import get_catalog
    tcg = _tcg(tcg)
    try:
        theirs = await (await get_catalog(tcg)).list_sets()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"catalog provider unavailable: {e}") from None
    have = {r["_id"]: r["n"] async for r in get_db().cards.aggregate(
        [{"$match": {"tcg": tcg}}, {"$group": {"_id": "$set.id", "n": {"$sum": 1}}}])}
    return [{"id": s["external_id"], "name": s["name"], "series": s.get("series"), "release_date": s.get("release_date"),
             "total": s.get("total"), "code": s.get("ptcgo_code"), "imported": have.get(s["external_id"], 0)} for s in theirs]


@router.get("/catalog/audit")
async def catalog_audit_route(tcg: str = "pokemon"):
    """Provider's live set list vs the database (one upstream call, no card download)."""
    tcg = _tcg(tcg)
    try:
        return await catalog_audit.audit(get_db(), tcg=tcg)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"catalog provider unavailable: {e}") from None


@router.post("/catalog/import", status_code=202)
async def catalog_import(tcg: str = "pokemon", sets: list[str] | None = Query(None)):
    tcg = _tcg(tcg)
    await ensure_idle("catalog_import")
    spawn(import_catalog(sets or None, tcg=tcg))
    return {"started": True}


@router.get("/catalog/ja/sets")
async def catalog_ja_sets():
    """Japanese sets TCGdex lists (one live request) with how many cards we hold."""
    try:
        return await catalog_ja.list_ja_sets()
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"catalog provider unavailable: {e}") from None


@router.post("/catalog/ja/import", status_code=202)
async def catalog_ja_import(sets: list[str] = Query(...)):
    await ensure_idle("catalog_import")
    spawn(catalog_ja.import_ja_sets(sets))
    return {"started": True, "sets": sets}


@router.get("/catalog/enrich")
async def catalog_enrich_status():
    """Cards still missing deck data (evolution link, attacks, abilities, trainer text) per scope."""
    return await catalog_enrich.status()


@router.post("/catalog/enrich", status_code=202)
async def catalog_enrich_run(scope: str = "deck"):
    """Backfill deck data onto cards we hold (idempotent, resumable; fields only, never prices)."""
    if scope not in catalog_enrich.SCOPES:
        raise HTTPException(422, f"scope must be one of {', '.join(catalog_enrich.SCOPES)}")
    await ensure_idle("catalog_enrich")
    spawn(catalog_enrich.enrich(scope))
    return {"started": True}


@router.get("/catalog/images/status")
async def catalog_images_status():
    return await catalog_images.status()


@router.post("/catalog/images/repoint", status_code=202)
async def catalog_images_repoint():
    """Move stored card images from images.pokemontcg.io to TCGdex assets (reversible, idempotent)."""
    await ensure_idle("catalog_images")
    spawn(catalog_images.repoint_images())
    return {"started": True}


@router.post("/catalog/images/restore")
async def catalog_images_restore():
    await ensure_idle("catalog_images")
    return {"restored": await catalog_images.restore_images()}


@router.post("/catalog/import/retry-incomplete", status_code=202)
async def catalog_import_retry_incomplete(tcg: str = "pokemon"):
    tcg = _tcg(tcg)
    await ensure_idle("catalog_import")
    todo = await incomplete_sets(get_db(), tcg)
    if not todo:
        return {"started": False, "sets": []}
    spawn(import_catalog(todo, retry=True, tcg=tcg))
    return {"started": True, "sets": todo}


@router.post("/prices/refresh", status_code=202)
async def prices_refresh(scope: str = "tracked", sets: list[str] | None = Query(None), tcg: str | None = None):
    if tcg:
        _tcg(tcg)
    if scope not in SCOPES:
        raise HTTPException(422, f"scope must be one of {', '.join(SCOPES)} (prices are stored for tracked cards only)")
    await ensure_idle("price_refresh")
    spawn(refresh_prices(scope, sets or None, tcg=tcg))
    return {"started": True}


@router.post("/prices/fetch", status_code=202)
async def prices_fetch(body: FetchIn):
    """On-demand scraped price fetch (host fetcher) for cards / sets / owned, or a bulk `mode` over the collection."""
    await ensure_idle("price_fetch")
    await _need_fetcher()
    db = get_db()
    cards = await resolve_targets(db, body.cards, body.sets, body.owned, body.missing, body.wishlist)
    if body.mode:
        cards = list(dict.fromkeys(cards + await resolve_bulk(db, body.mode, body.stale_days, body.stack_id, body.scope)))
    if not cards:
        raise HTTPException(422, "no cards match the given targets")
    spawn(fetch_prices(cards, body.sources, body.force, mode=body.mode, scope=body.scope if body.mode else None))
    return {"started": True, "cards": len(cards)}


@router.get("/prices/fetch/current")
async def prices_fetch_current():
    """Running (else latest) price_fetch job, so any page can show progress after a reload."""
    return await jobs_svc.current(get_db(), "price_fetch")


@router.post("/prices/fetch/control")
async def prices_fetch_control(body: FetchControlIn):
    if not await jobs_svc.set_control(get_db(), "price_fetch", body.action):
        raise HTTPException(404, "no price fetch running")
    return {"ok": True, "action": body.action}


@router.post("/prices/fetch/retry", status_code=202)
async def prices_fetch_retry():
    """Re-run the last fetch's failures (not 'no match': those need a manual match first)."""
    await ensure_idle("price_fetch")
    await _need_fetcher()
    last = await jobs_svc.current(get_db(), "price_fetch")
    failed = [f for f in (last or {}).get("stats", {}).get("failures", [])]
    cards = list(dict.fromkeys(f["card_id"] for f in failed))
    if not cards:
        raise HTTPException(422, "nothing to retry")
    # Pairs that already succeeded are cache-fresh and skipped; only failed ones hit the network again.
    spawn(fetch_prices(cards, sorted({f["source"] for f in failed}), False, mode="retry"))
    return {"started": True, "cards": len(cards)}


async def _need_fetcher():
    try:
        await FetcherClient().status()
    except FetcherUnavailable as e:
        raise HTTPException(503, str(e)) from None


@router.get("/fetcher-status")
async def fetcher_status():
    """Indicator for the UI: an unreachable fetcher is a state, not an error."""
    try:
        return {"up": True, **await FetcherClient().status()}
    except FetcherUnavailable as e:
        return {"up": False, "detail": str(e)}


@router.post("/daily-update", status_code=202)
async def daily_update_run():
    """Manual "Run daily update": refresh, scraped fetch, snapshot, alerts + listings digest (Step 14A)."""
    await ensure_idle(daily_update.TYPE)
    spawn(daily_update.run())
    return {"started": True}


@router.get("/daily-update/current")
async def daily_update_current():
    """Running (else latest) daily update plus `due` / `age_h` for the button hint."""
    return await daily_update.status(get_db())


@router.get("/pop-graders")
async def pop_graders():
    """Graders with an official population report and how each is read (`fetcher` = host fetcher, `extension` = your Chrome)."""
    return [{"grader": g, "via": i["via"], "label": i["label"]} for g, i in pop_fetch.GRADERS.items()]


@router.post("/pop-fetch", status_code=202)
async def pop_fetch_run(body: PopFetchIn):
    """Manual "Fetch population" (Step 15C): one grader, the sets of the cards I own / wishlist (or given sets)."""
    g = body.grader.upper()
    try:
        info = pop_fetch.grader_info(g)
    except ValueError as e:
        raise HTTPException(400, str(e)) from None
    await ensure_idle(pop_fetch.TYPE)
    if info["via"] == "extension":   # the run is worked by the extension in the user's Chrome; the UI opens `open_url`
        try:
            return {"started": True, **await pop_queue.start_run(g, body.scope, body.set_ids)}
        except jobs_svc.JobRunning:
            raise HTTPException(409, "pop_fetch already running") from None
    spawn(pop_fetch.run(g, body.scope, body.set_ids))
    return {"started": True}


@router.get("/pop-fetch/current")
async def pop_fetch_current():
    return await jobs_svc.current(get_db(), pop_fetch.TYPE)


@router.post("/pop-fetch/control")
async def pop_fetch_control(body: FetchControlIn):
    if body.action == "cancel" and await pop_queue.cancel_run(get_db()):
        return {"ok": True}
    if not await jobs_svc.set_control(get_db(), pop_fetch.TYPE, body.action):
        raise HTTPException(409, "no population fetch running")
    return {"ok": True}


@router.post("/pop-sets")
async def pop_set_confirm(body: PopSetIn):
    """Confirm (or correct) which grader page is our set, when the automatic mapping found none or several."""
    g = body.grader.upper()
    if g not in pop_fetch.GRADERS or not {"CGC": pop_cgc, "PSA": pop_psa}[g].valid_set_url(body.url):
        raise HTTPException(400, "not a population report set page of that grader")
    s = await get_db().sets.find_one({"external_id": body.set_id})
    if not s:
        raise HTTPException(404, "unknown set")
    m = await pop_fetch.save_mapping(get_db(), g, s, body.url, True)
    m.pop("_id")
    return m


@router.post("/snapshot")
async def snapshot():
    d = await take_all(get_db())
    d.pop("_id", None)
    return d


@router.get("/jobs")
async def jobs(limit: int = Query(20, ge=1, le=200)):
    return [{**{k: v for k, v in j.items() if k != "_id"}, "id": str(j["_id"])}
            async for j in get_db().jobs.find().sort("started_at", -1).limit(limit)]


@router.get("/status")
async def status():
    return {"base_currency": settings.base_currency, "scheduler_enabled": settings.scheduler_enabled,
            "price_refresh_cron": settings.price_refresh_cron,
            "scheduler": {"enabled": settings.scheduler_enabled, "jobs": sched.next_runs()},
            "price_sources": registry_json()}


@router.get("/price-sources")
async def price_sources():
    return registry_json()


@router.post("/migrate/game")
async def migrate_game(dry_run: bool = True):
    """Step 8f C backfill (`game: "pokemon"` on documents that predate the game selector). Dry run by default:
    reports how many documents per collection are missing `game` and changes nothing. It also runs on every boot."""
    db = get_db()
    counts = await (migrate_game_v1.dry_run(db) if dry_run else migrate_game_v1.migrate(db))
    return {"dry_run": dry_run, "counts": counts}


@router.post("/migrate/ownership")
async def migrate_ownership(dry_run: bool = True):
    """Step 10A: `ownership: "selling"` on every collection stack / deck card that has none. Dry run by default;
    never runs on boot (back up first: scripts/backup.sh). A missing value already counts as selling."""
    db = get_db()
    counts = await (migrate_ownership_v1.dry_run(db) if dry_run else migrate_ownership_v1.migrate(db))
    return {"dry_run": dry_run, "counts": counts}
