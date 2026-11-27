"""Deck reservations: copies of a stack locked by decks. A stack id (ObjectId string) is unique across `deck_cards` and
`collection_items`, so one map serves both inventories (Pokémon decks reserve Deck cards only, MTG decks may add Singles)."""
from bson import ObjectId
from fastapi import HTTPException

from app.game import gf


async def reserved_map(db, exclude_deck: str | None = None) -> dict[str, int]:
    """Copies of each stack locked by decks ({stack_id: copies}); `exclude_deck` leaves one deck out (its own edit)."""
    match = gf(**({"_id": {"$ne": ObjectId(exclude_deck)}} if exclude_deck else {}))
    return {r["_id"]: r["n"] async for r in db.decks.aggregate([
        {"$match": match}, {"$unwind": "$cards"}, {"$group": {"_id": "$cards.stack_id", "n": {"$sum": "$cards.quantity"}}}])}


async def held(db, id_: str) -> int:
    return (await reserved_map(db)).get(str(id_), 0)


async def guard_reserved(db, id_: str, left: int) -> None:
    """409 when `left` copies would no longer cover what decks reserve on this stack."""
    n = await held(db, id_)
    if left < n:
        raise HTTPException(409, f"{n} cop{'y is' if n == 1 else 'ies are'} reserved by decks: take them out of the deck first")
