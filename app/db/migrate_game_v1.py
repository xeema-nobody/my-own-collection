"""Idempotent backfill for the game selector (Step 8f C): every game-scoped document gets `game: "pokemon"`.

Collections: everything the user owns per game except stacks (those follow their card's `tcg`). Shared on purpose:
settings, jobs, photos, FX, prices, sales, product matches, cards and sets (they carry `tcg`).
Runs on boot from `init_indexes` before the (game, key) unique indexes build; a second run changes nothing.
`dry_run` only counts, for `POST /api/admin/migrate/game`."""
from app.config import DEFAULT_GAME

COLLECTIONS = ("decks", "deck_cards", "deck_listings", "deck_exits", "deck_moves", "publish_queue", "wishlist",
               "collection_exits", "openings", "alerts", "alert_events", "scan_sessions", "scan_events",
               "collection_snapshots")
_MISSING = {"game": {"$exists": False}}


async def dry_run(db) -> dict[str, int]:
    """Documents still missing `game`, per collection."""
    return {c: await db[c].count_documents(_MISSING) for c in COLLECTIONS}


async def migrate(db) -> dict[str, int]:
    """Set `game` where missing; returns how many documents changed per collection."""
    return {c: (await db[c].update_many(_MISSING, {"$set": {"game": DEFAULT_GAME}})).modified_count
            for c in COLLECTIONS}
