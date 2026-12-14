from datetime import timezone

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase
from pymongo import ASCENDING, DESCENDING
from pymongo.errors import OperationFailure

from app.config import settings
from app.db import (
    migrate_game_v1,
    migrate_origins_v1,
    migrate_pop_meta,
    migrate_prices_v2,
    migrate_sealed_v1,
)
from app.services.system import jobs

_client: AsyncIOMotorClient | None = None
_db: AsyncIOMotorDatabase | None = None


def get_client() -> AsyncIOMotorClient:
    global _client
    if _client is None:
        # Bounded timeouts: a Mongo hang must not stall requests for 30s.
        _client = AsyncIOMotorClient(
            settings.mongo_url, tz_aware=True, tzinfo=timezone.utc,
            serverSelectionTimeoutMS=5_000, connectTimeoutMS=5_000, socketTimeoutMS=30_000,
        )
    return _client


def get_db() -> AsyncIOMotorDatabase:
    global _db
    if _db is None:
        _db = get_client()[settings.mongo_db]
    return _db


async def _replace_unique(coll, old: str, keys: list, name: str) -> None:
    """Swap a single-field unique index for its (game, ...) version: build the new one, then drop the old."""
    await coll.create_index(keys, unique=True, name=name)
    try:
        await coll.drop_index(old)
    except OperationFailure:  # already gone (fresh database or a previous boot)
        pass


async def init_indexes() -> None:
    db = get_db()
    # Backfill `game` first: the (game, key) unique indexes below must see every document with one.
    await migrate_game_v1.migrate(db)
    # Search is a regex over `search_text`; the old text index was never queried (15 MB at 20k cards).
    try:
        await db.cards.drop_index("cards_text")
    except OperationFailure:  # already gone (IndexNotFound / NamespaceNotFound)
        pass
    await db.cards.create_index([("name_norm", ASCENDING)])
    await db.cards.create_index([("tcg", 1), ("set.id", 1), ("number_sort", 1)])
    await db.cards.create_index([("tcg", 1), ("rarity", 1)])
    await db.cards.create_index([("tcg", 1), ("types", 1)])
    await db.cards.create_index([("tcg", 1), ("language", 1)])
    await db.sets.create_index([("tcg", 1), ("language", 1)])
    await db.sets.create_index([("tcg", 1), ("release_date", -1)])
    # One stack per card/variant/language/condition/grade; slabs with a cert are unique via cert.
    await db.collection_items.create_index(
        [("stack_key", ASCENDING)], unique=True
    )
    await db.collection_items.create_index([("card_id", ASCENDING)])
    # Deck cards inventory (Step 8a): one stack per card/variant/language, never part of the collection value.
    await _replace_unique(db.deck_cards, "stack_key_1", [("game", 1), ("stack_key", 1)], "deck_cards_game_stack_key")
    await db.deck_cards.create_index([("card_id", ASCENDING)])
    await db.deck_moves.create_index([("at", DESCENDING)])
    await db.deck_listings.create_index([("state", ASCENDING), ("created_at", ASCENDING)])
    await db.deck_listings.create_index([("deck_ids", ASCENDING)])
    await db.mystery_products.create_index([("game", 1), ("state", ASCENDING), ("created_at", ASCENDING)])
    await db.deck_exits.create_index([("created_at", ASCENDING)])
    await db.decks.create_index([("cards.stack_id", ASCENDING)])   # reservation lookups (Step 8b)
    await db.publish_queue.create_index([("game", 1), ("state", ASCENDING), ("created_at", ASCENDING)])
    await db.decks.create_index([("game", 1), ("updated_at", DESCENDING)])
    await db.deck_exits.create_index([("game", 1), ("created_at", DESCENDING)])
    await db.collection_exits.create_index([("game", 1), ("created_at", DESCENDING)])
    await db.collection_bundles.create_index([("game", 1), ("created_at", DESCENDING)])   # Step 18
    await db.collection_exits.create_index([("bundle_id", 1)], sparse=True)
    await db.openings.create_index([("game", 1), ("created_at", DESCENDING)])
    await db.alerts.create_index([("game", 1), ("enabled", 1)])
    await db.alert_events.create_index([("game", 1), ("read", 1), ("fired_at", -1)])
    await db.scan_sessions.create_index([("game", 1), ("status", 1)])
    await db.cards.create_index([("kind", ASCENDING)], sparse=True)
    await db.places.create_index([("game", 1), ("parent_id", 1), ("name_norm", 1)], unique=True, name="places_sibling_name")
    await db.place_rules.create_index([("game", 1), ("set_id", 1)], unique=True, name="place_rules_set")
    await db.photos.create_index([("stack_id", ASCENDING), ("order", ASCENDING)])
    await db.collection_edits.create_index([("item_id", ASCENDING), ("at", DESCENDING)])
    await db.list_presets.create_index([("scope", ASCENDING), ("name", ASCENDING)], unique=True)
    await _replace_unique(db.wishlist, "wish_key_1", [("game", 1), ("wish_key", 1)], "wishlist_game_wish_key")
    await db.wishlist.create_index([("card_id", ASCENDING)])
    # Rows must carry observed_on (and old index gone) before the v2 unique key can build.
    await migrate_prices_v2.migrate(db)
    await migrate_sealed_v1.migrate(db)
    await migrate_pop_meta.migrate(db)
    await migrate_origins_v1.migrate(db)
    await db.prices.create_index(
        [("card_id", 1), ("variant", 1), ("source", 1), ("kind", 1), ("grade_key", 1), ("observed_on", 1)],
        unique=True, name="prices_observation_key",
    )
    await db.sales.create_index([("card_id", 1), ("grade_key", 1), ("source", 1), ("sold_at", -1)])
    # Scraped sales dedupe on listing; manual sales carry no listing_id and stay unconstrained.
    await db.sales.create_index(
        [("card_id", 1), ("source", 1), ("listing_id", 1)], unique=True, name="sales_listing_key",
        partialFilterExpression={"listing_id": {"$type": "string"}})
    await db.product_matches.create_index([("card_id", 1)])
    await db.fetch_log.create_index([("card_id", 1)])
    await _replace_unique(db.collection_snapshots, "date_1", [("game", 1), ("date", 1)], "snapshots_game_date")
    await db.alerts.create_index([("enabled", 1)])
    await db.alert_events.create_index([("read", 1), ("fired_at", -1)])
    # System items dedupe on `key` (e.g. one 'fetch skipped' per day); rule events carry no key.
    await db.alert_events.create_index([("key", 1)], unique=True, name="alert_events_key",
                                       partialFilterExpression={"key": {"$type": "string"}})
    await db.fx_rates.create_index([("date", 1), ("base", 1), ("quote", 1)], unique=True)
    await db.jobs.create_index([("started_at", DESCENDING)])
    # Step 24D: finished job rows expire after 90 days (running rows have no finished_at and are never touched)
    await db.jobs.create_index([("finished_at", ASCENDING)], expireAfterSeconds=90 * 86400, name="jobs_finished_ttl")
    # Orphans must be closed before the unique index can build over existing `running` rows.
    await jobs.mark_orphans(db)
    await db.jobs.create_index([("type", ASCENDING)], unique=True, name="jobs_one_running_per_type",
                               partialFilterExpression={"status": "running"})
    await db.scan_sessions.create_index([("created_at", ASCENDING)], expireAfterSeconds=86400, name="scan_sessions_ttl")
    await db.collection_exits.create_index([("created_at", DESCENDING)])
    await db.openings.create_index([("created_at", DESCENDING)])
    # Phone-scan "added" log the laptop polls; old rows expire on their own.
    await db.scan_events.create_index([("at", DESCENDING)])
    await db.scan_events.create_index([("at", ASCENDING)], expireAfterSeconds=settings.scan_event_keep_days * 86400,
                                      name="scan_events_ttl")
    await db.cert_cache.create_index([("expires_at", ASCENDING)], expireAfterSeconds=0, name="cert_cache_ttl")
