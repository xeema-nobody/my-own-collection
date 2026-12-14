"""ownership_v1 migration: `ownership="selling"` where missing, idempotent, dry run by default."""
from datetime import datetime, timezone

import httpx
import pytest

from app.db import migrate_ownership_v1
from app.main import app


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def seed(db):
    now = datetime.now(timezone.utc)
    await db.collection_items.insert_many([
        {"stack_key": "a", "card_id": "x", "quantity": 1, "created_at": now},
        {"stack_key": "b", "card_id": "x", "quantity": 1, "ownership": "own", "created_at": now},
        {"stack_key": "c", "card_id": "x", "quantity": 1, "ownership": "selling", "created_at": now}])
    await db.deck_cards.insert_many([
        {"game": "pokemon", "stack_key": "d1", "card_id": "x", "quantity": 1},
        {"game": "pokemon", "stack_key": "d2", "card_id": "x", "quantity": 1}])


async def test_dry_run_counts_and_changes_nothing(db):
    await seed(db)
    assert await migrate_ownership_v1.dry_run(db) == {"collection_items": 1, "deck_cards": 2}
    assert await db.collection_items.count_documents({"ownership": {"$exists": False}}) == 1


async def test_migrate_sets_selling_keeps_own_and_is_idempotent(db):
    await seed(db)
    assert await migrate_ownership_v1.migrate(db) == {"collection_items": 1, "deck_cards": 2}
    assert await migrate_ownership_v1.migrate(db) == {"collection_items": 0, "deck_cards": 0}
    assert sorted([d["ownership"] async for d in db.collection_items.find()]) == ["own", "selling", "selling"]
    assert {d["stack_key"] async for d in db.collection_items.find()} == {"a", "b", "c"}     # keys never rewritten


async def test_endpoint_is_dry_by_default(db, client):
    await seed(db)
    r = await client.post("/api/admin/migrate/ownership")
    assert r.json() == {"dry_run": True, "counts": {"collection_items": 1, "deck_cards": 2}}
    assert await db.deck_cards.count_documents({"ownership": {"$exists": False}}) == 2
    r = await client.post("/api/admin/migrate/ownership", params={"dry_run": "false"})
    assert r.json()["counts"] == {"collection_items": 1, "deck_cards": 2}
    assert await db.deck_cards.count_documents({"ownership": {"$exists": False}}) == 0


async def test_missing_value_behaves_as_selling_before_the_migration(db, client):
    await seed(db)
    s = (await client.get("/api/collection", params={"ownership": "selling"})).json()
    assert s["total"] == 2        # a (missing) + c
