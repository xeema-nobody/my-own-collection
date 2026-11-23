"""Step 10A backfill: `ownership: "selling"` on every inventory row that has none (the user: everything scanned so far
is for sale). Collection stacks (sealed products are stacks too) and deck cards. Idempotent; stack keys are never
rewritten because a selling key is the old key. NOT run on boot: it runs from `POST /api/admin/migrate/ownership`
after a backup. Missing already reads as selling, so the app works before and after."""
COLLECTIONS = ("collection_items", "deck_cards")
_MISSING = {"ownership": {"$exists": False}}


async def dry_run(db) -> dict[str, int]:
    return {c: await db[c].count_documents(_MISSING) for c in COLLECTIONS}


async def migrate(db) -> dict[str, int]:
    return {c: (await db[c].update_many(_MISSING, {"$set": {"ownership": "selling"}})).modified_count
            for c in COLLECTIONS}
