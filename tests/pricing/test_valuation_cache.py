"""valuation_cache soft / hard bump (Step 17G): a user edit shows at once, a background price write at most
`valuation_min_rebuild_s` late. Unit tests with a fake db and a counting build function (no mongo)."""
import pytest

from app.config import settings
from app.services.pricing import valuation_cache as vc


class FakeDb:
    name = "fake"


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


@pytest.fixture
def cache(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(vc.time, "monotonic", clock)
    monkeypatch.setattr(settings, "valuation_cache_ttl", 3600)
    monkeypatch.setattr(settings, "valuation_min_rebuild_s", 20)
    calls = {"n": 0}

    async def build(db):
        calls["n"] += 1
        return [{"build": calls["n"]}]

    vc.bump()
    return type("C", (), {"clock": clock, "calls": calls, "build": staticmethod(build), "db": FakeDb()})


async def rows(c):
    return await vc.get_rows(c.db, c.build)


async def test_warm_reads_do_not_rebuild(cache):
    await rows(cache)
    await rows(cache)
    assert cache.calls["n"] == 1


async def test_hard_bump_drops_immediately(cache):
    await rows(cache)
    vc.bump()
    assert (await rows(cache)) == [{"build": 2}]


async def test_soft_bump_within_interval_keeps_serving_old_rows(cache):
    await rows(cache)
    for _ in range(50):          # a job writing 50 cards
        vc.bump(soft=True)
        cache.clock.t += 0.1
        assert (await rows(cache)) == [{"build": 1}]
    assert cache.calls["n"] == 1


async def test_soft_bump_rebuilds_once_after_the_interval(cache):
    await rows(cache)
    vc.bump(soft=True)
    cache.clock.t += 20
    assert (await rows(cache)) == [{"build": 2}]
    vc.bump(soft=True)                       # more writes right after: still the build from just now
    assert (await rows(cache)) == [{"build": 2}]
    cache.clock.t += 21
    assert (await rows(cache)) == [{"build": 3}]
    assert (await rows(cache)) == [{"build": 3}]   # not dirty any more: no rebuild
    assert cache.calls["n"] == 3


async def test_a_clean_cache_is_not_rebuilt_by_the_interval(cache):
    await rows(cache)
    cache.clock.t += 600                     # long after min_rebuild but inside the ttl and never dirtied
    await rows(cache)
    assert cache.calls["n"] == 1


async def test_hard_bump_during_pending_soft_wins(cache):
    await rows(cache)
    vc.bump(soft=True)
    vc.bump()                                # a user edit: drop now, do not wait for the interval
    assert (await rows(cache)) == [{"build": 2}]
    cache.clock.t += 1
    assert (await rows(cache)) == [{"build": 2}]   # and the dirty flag is gone


async def test_interval_zero_is_the_old_behaviour(cache, monkeypatch):
    monkeypatch.setattr(settings, "valuation_min_rebuild_s", 0)
    await rows(cache)
    vc.bump(soft=True)
    assert (await rows(cache)) == [{"build": 2}]


async def test_soft_bump_on_an_empty_cache_is_harmless(cache):
    vc.bump(soft=True)
    assert (await rows(cache)) == [{"build": 1}]


async def test_build_started_before_a_hard_bump_is_not_stored(cache):
    async def slow_build(db):
        cache.calls["n"] += 1
        vc.bump()                            # a user edit lands while the build runs
        return [{"stale": True}]
    assert (await vc.get_rows(cache.db, slow_build)) == [{"stale": True}]
    assert (await rows(cache)) == [{"build": 2}]   # not served from the cache


async def test_soft_bump_during_a_build_still_stores_it_but_marks_it_dirty(cache):
    """A price job writing while the list rebuilds must not keep the cache empty forever."""
    async def build_with_write(db):
        cache.calls["n"] += 1
        vc.bump(soft=True)
        return [{"build": cache.calls["n"]}]
    assert (await vc.get_rows(cache.db, build_with_write)) == [{"build": 1}]
    assert (await rows(cache)) == [{"build": 1}]   # stored, served inside the interval
    cache.clock.t += 20
    assert (await rows(cache)) == [{"build": 2}]   # dirty: rebuilt after it
