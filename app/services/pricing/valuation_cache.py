"""In-process cache of the whole-collection valuation.

`collection.valuate(db)` (no filter, no `as_of`) joins every stack with its card, sales and FX: ~560 ms at
5,000 stacks. The list/summary/dashboard endpoints all need it, so it is computed once and reused until
something that feeds it changes. Every write path calls `bump()`; `valuation_cache_ttl` bounds staleness
if one is ever missed (also covers time-dependent fields such as `stale`). Rows are shared: callers
must treat them as read-only. Single uvicorn process only (see docs/architecture.md).

Two kinds of bump (Step 17G): a hard `bump()` (every user edit) drops the rows, so the edit shows at once; a soft
`bump(soft=True)` (background price / FX / catalog writes, one per card) keeps the rows and only marks them dirty:
a dirty cache is rebuilt once its rows are `valuation_min_rebuild_s` old (default 20 s), so a job writing hundreds of
cards costs about one rebuild per interval instead of one per read."""
import asyncio
import logging
import time

from app.config import settings

log = logging.getLogger(__name__)

_rows: list[dict] | None = None
_db_name = ""
_built_at = 0.0
_version = 0          # bumped by every writer (soft or hard)
_hard_version = 0     # bumped by hard writers only: a build started before one of these is not stored
_dirty = False        # a soft bump landed since the rows were built
_lock: asyncio.Lock | None = None


def bump(soft: bool = False) -> None:
    """Hard (default): drop the cached valuation now (any change to stacks, sales, places, cards a user made).
    `soft=True`: background price / FX / catalog write, keep the rows and rebuild them at most every `valuation_min_rebuild_s`."""
    global _rows, _version, _hard_version, _dirty
    _version += 1
    if soft:
        _dirty = _rows is not None
        return
    _rows = None
    _dirty = False
    _hard_version += 1


_cur = ""


def _fresh() -> bool:
    ttl = settings.valuation_cache_ttl
    if _rows is None or ttl <= 0 or _db_name != _cur:
        return False
    age = time.monotonic() - _built_at
    return age < ttl and (not _dirty or age < settings.valuation_min_rebuild_s)


async def get_rows(db, build) -> list[dict]:
    """Cached rows, or `await build(db)` once (concurrent cold callers share one build)."""
    global _rows, _built_at, _lock, _db_name, _cur, _dirty
    _cur = db.name
    if _fresh():
        return _rows  # type: ignore[return-value]
    if _lock is None:
        _lock = asyncio.Lock()
    async with _lock:
        if _fresh():
            return _rows  # type: ignore[return-value]
        started, started_hard = _version, _hard_version
        rows = await build(db)
        if started_hard == _hard_version and settings.valuation_cache_ttl > 0:  # no user edit landed meanwhile
            # soft writes during the build: keep the rows (else a running price job would keep the cache empty) but dirty
            _rows, _built_at, _db_name, _dirty = rows, time.monotonic(), db.name, started != _version
        return rows


# ---- prewarm (Step 17H) ----
_tasks: set[asyncio.Task] = set()


async def prewarm(db, fresh: bool = False) -> bool:
    """Build the valuation now so the first list request after a restart or a job is warm (about 80 ms, not 0.5-2 s).
    `fresh` drops the rows first (a job just ended: show its last throttled writes). Never raises: returns False on failure."""
    if settings.valuation_cache_ttl <= 0:
        return False
    try:
        from app.services.collection.collection import (
            _valuate_all,  # lazy: collection imports this module
        )
        if fresh:
            bump()
        await get_rows(db, _valuate_all)
        return True
    except Exception as e:  # noqa: BLE001 - a failing prewarm must never break start-up or a job
        log.warning("valuation prewarm failed: %s", e)
        return False


def prewarm_soon(db, fresh: bool = False) -> asyncio.Task | None:
    """Fire-and-forget `prewarm` (does not block readiness or the job that ended). None when the cache is off."""
    if settings.valuation_cache_ttl <= 0:
        return None
    t = asyncio.get_running_loop().create_task(prewarm(db, fresh))
    _tasks.add(t)
    t.add_done_callback(_tasks.discard)
    return t
