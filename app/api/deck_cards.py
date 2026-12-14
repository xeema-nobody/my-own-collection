from fastapi import APIRouter, Depends, Query

from app.api.deps import deck_cards_game, ensure_idle, get_db, spawn
from app.db.models import DeckCardBulkIn, DeckCardPatch, DeckMoveIn, OwnershipMoveIn
from app.security import require_laptop
from app.services.collection import collection_query as cq
from app.services.collection import ownership_move
from app.services.decks import deck_cards as svc
from app.services.pricing.refresh import refresh_prices

# Laptop only: the phone may add through /api/scan/add-deck and nothing here.
router = APIRouter(prefix="/api/deck-cards", tags=["deck-cards"], dependencies=[Depends(require_laptop), Depends(deck_cards_game)])


@router.get("")
async def list_items(q: str | None = None, set: str | None = None, rarity: str | None = None, type: str | None = None,
                     language: str | None = None, supertype: str | None = None, copies_min: int | None = Query(None, ge=1),
                     price_min: int | None = Query(None, ge=0), price_max: int | None = Query(None, ge=0),
                     needs_price: bool | None = None,
                     reservation: str | None = Query(None, pattern="^(free|reserved)$"),
                     ownership: str = Query("all", pattern="^(all|own|selling)$"),
                     place: str | None = Query(None, max_length=40),
                     in_own: str | None = Query(None, pattern="^(yes|no)$", description="card is / is not in the own collection"),
                     sort: str = Query("added", pattern="^(added|value|unit|qty|name|set|updated|place)$"),
                     order: str | None = Query(None, pattern="^(asc|desc)$"),
                     page: int = Query(1, ge=1), page_size: int = Query(50, ge=1, le=200)):
    query = cq.Query(q=q, set=set, rarity=rarity, type=type, language=language, price_min=price_min,
                     price_max=price_max, needs_price=needs_price, place=place, in_own=None if in_own is None else in_own == "yes", sort=sort, order=order, page=page, page_size=page_size)
    return await svc.list_items(get_db(), query, supertype, copies_min, reservation, ownership)


@router.get("/facets")
async def facets(ownership: str = Query("all", pattern="^(all|own|selling)$")):
    return await svc.facets(get_db(), ownership)


@router.get("/summary")
async def summary(ownership: str = Query("all", pattern="^(all|own|selling)$")):
    """Deck-pool value on its own (never added to the collection value)."""
    return await svc.summary(get_db(), ownership)


@router.post("/move-ownership")
async def move_ownership(body: OwnershipMoveIn):
    """Move deck-card copies between Own and Selling (only free copies when the stack would change id)."""
    return await ownership_move.move_deck(get_db(), body.moves, body.to)


@router.post("/bulk-add", status_code=201)
async def bulk_add(body: DeckCardBulkIn):
    """'Add from set': all items validated first, then merged into the inventory in one request."""
    return await svc.bulk_add(get_db(), body.items)


@router.get("/set-counts")
async def set_counts(set: str = Query(..., min_length=1)):
    """Copies already in Deck cards for each card of a set (shown while picking)."""
    return await svc.counts_for_set(get_db(), set)


@router.post("/prices", status_code=202)
async def calculate_prices(only_missing: bool = Query(True)):
    """Manual 'calculate price': one catalog fetch per set for the deck cards (not tracked, never automatic)."""
    await ensure_idle("price_refresh")
    spawn(refresh_prices("deck", only_missing=only_missing))
    return {"started": True}


@router.get("/moves")
async def moves(limit: int = Query(50, ge=1, le=200)):
    return await svc.recent_moves(get_db(), limit)


@router.patch("/{item_id}")
async def patch_item(item_id: str, body: DeckCardPatch):
    return await svc.patch(get_db(), item_id, body.quantity, body.notes)


@router.delete("/{item_id}")
async def remove(item_id: str, quantity: int | None = Query(None, ge=1)):
    return await svc.remove(get_db(), item_id, quantity)


@router.post("/{item_id}/move-to-collection")
async def move_to_collection(item_id: str, body: DeckMoveIn):
    return await svc.move_to_collection(get_db(), item_id, body.quantity, body.condition)
