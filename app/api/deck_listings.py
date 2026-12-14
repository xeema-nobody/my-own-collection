from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query

from app.api.deps import decks_game, get_db
from app.db.models import DeckListingIn, DeckListingPatch, DeckSaleSettings, DeckSellIn
from app.security import require_laptop
from app.services.trade import deck_sale as svc
from app.services.trade import publish_queue as queue

# Laptop only (Step 8e): selling decks. Photos of a listing: app/api/photos.py.
router = APIRouter(prefix="/api/deck-listings", tags=["deck-sale"], dependencies=[Depends(require_laptop), Depends(decks_game)])


@router.get("")
async def list_listings(state: list[Literal["draft", "queued", "listed", "sold"]] | None = Query(None)):
    return await svc.list_all(get_db(), state)


@router.post("", status_code=201)
async def create(body: DeckListingIn):
    return await svc.create(get_db(), body)


@router.get("/settings")
async def get_settings():
    return await svc.get_settings(get_db())


@router.put("/settings")
async def put_settings(body: DeckSaleSettings):
    return await svc.put_settings(get_db(), body)


@router.get("/exits")
async def exits():
    return await svc.exits(get_db())


@router.get("/{listing_id}")
async def get_listing(listing_id: str):
    return await svc.get(get_db(), listing_id)


@router.patch("/{listing_id}")
async def patch(listing_id: str, body: DeckListingPatch):
    return await svc.patch(get_db(), listing_id, body)


@router.post("/{listing_id}/redraft")
async def redraft(listing_id: str):
    return await svc.redraft(get_db(), listing_id)


@router.delete("/{listing_id}")
async def delete(listing_id: str):
    return await svc.delete(get_db(), listing_id)


@router.post("/{listing_id}/queue", status_code=201)
async def queue_it(listing_id: str, republish: bool = False):
    """The user's confirmation: the Vinted extension may publish this listing (needs photos and a price)."""
    try:
        return await queue.confirm_listing(get_db(), listing_id, republish)
    except queue.QueueError as e:
        raise HTTPException(e.status, str(e))


@router.post("/{listing_id}/sell")
async def sell(listing_id: str, body: DeckSellIn):
    return await svc.sell(get_db(), listing_id, body)
