"""game_v1 migration: `game="pokemon"` on every game-scoped collection, idempotent, with a dry run."""
import httpx
import pytest
from pymongo.errors import DuplicateKeyError

from app.db import migrate_game_v1
from app.main import app


@pytest.fixture
async def db(fresh_db):   # seeds documents without `game` and runs the migration: needs a never-migrated database
    return fresh_db


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def seed(db):
    for c in ("decks", "deck_cards", "deck_listings", "deck_exits", "deck_moves", "publish_queue", "wishlist",
              "collection_exits", "openings", "alerts", "alert_events", "scan_sessions", "scan_events"):
        await db[c].insert_many([{"n": 1, "stack_key": "a", "wish_key": "a"}, {"n": 2, "game": "pokemon", "stack_key": "b", "wish_key": "b"}])
    await db.collection_snapshots.insert_one({"date": "2026-11-01"})


async def test_dry_run_counts_and_changes_nothing(db):
    await seed(db)
    counts = await migrate_game_v1.dry_run(db)
    assert counts["decks"] == 1 and counts["wishlist"] == 1 and counts["collection_snapshots"] == 1
    assert await db.decks.count_documents({"game": {"$exists": False}}) == 1


async def test_migrate_backfills_and_is_idempotent(db):
    await seed(db)
    first = await migrate_game_v1.migrate(db)
    assert first["decks"] == 1 and first["collection_snapshots"] == 1
    assert await db.decks.count_documents({"game": {"$exists": False}}) == 0
    assert {d["game"] async for d in db.collection_snapshots.find()} == {"pokemon"}
    second = await migrate_game_v1.migrate(db)
    assert sum(second.values()) == 0
    assert sum((await migrate_game_v1.dry_run(db)).values()) == 0


async def test_game_scoped_unique_keys(db):
    """Same wish key / snapshot date can exist once per game, not twice in one."""
    await db.wishlist.insert_one({"wish_key": "k", "game": "pokemon"})
    await db.wishlist.insert_one({"wish_key": "k", "game": "fake"})
    with pytest.raises(DuplicateKeyError):
        await db.wishlist.insert_one({"wish_key": "k", "game": "pokemon"})
    await db.collection_snapshots.insert_one({"date": "d", "game": "pokemon"})
    await db.collection_snapshots.insert_one({"date": "d", "game": "fake"})
    with pytest.raises(DuplicateKeyError):
        await db.collection_snapshots.insert_one({"date": "d", "game": "pokemon"})


async def test_admin_endpoint_dry_run_default_then_real(db, client):
    await seed(db)
    r = (await client.post("/api/admin/migrate/game")).json()
    assert r["dry_run"] is True and r["counts"]["decks"] == 1
    assert await db.decks.count_documents({"game": {"$exists": False}}) == 1
    r = (await client.post("/api/admin/migrate/game", params={"dry_run": "false"})).json()
    assert r["dry_run"] is False and r["counts"]["decks"] == 1
    assert (await client.post("/api/admin/migrate/game", params={"dry_run": "false"})).json()["counts"]["decks"] == 0
