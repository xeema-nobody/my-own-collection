from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.api.deps import get_db, get_game
from app.api.photos import _body, _wrap
from app.db.models import (
    MysteryCreateIn,
    MysteryItemsIn,
    MysteryPatch,
    MysteryProposeIn,
    MysterySettings,
)
from app.services.collection import mystery as svc
from app.services.collection import photos as photos_svc
from app.services.trade import publish_queue as pq

router = APIRouter(prefix="/api/mystery", tags=["mystery"], dependencies=[Depends(get_game)])


@router.get("/settings")
async def get_settings():
    return await svc.get_settings(get_db())


@router.put("/settings")
async def put_settings(body: MysterySettings):
    return await svc.put_settings(get_db(), body)


@router.post("/propose")
async def propose(body: MysteryProposeIn):
    """Seeded picks worth ~ratio % of the price. Stores and moves nothing; a new seed is a reroll."""
    return await svc.propose(get_db(), body)


@router.get("")
async def list_products(state: list[str] | None = Query(None)):
    return await svc.list_all(get_db(), state)


@router.post("", status_code=201)
async def accept(body: MysteryCreateIn):
    """Accept a proposal: the picked copies MOVE into a new product (nothing else moves them)."""
    return await svc.create(get_db(), body)


@router.get("/{product_id}")
async def get_product(product_id: str):
    return await svc.get(get_db(), product_id)


@router.patch("/{product_id}")
async def patch_product(product_id: str, body: MysteryPatch):
    return await svc.patch(get_db(), product_id, body)


@router.post("/{product_id}/redraft")
async def redraft(product_id: str):
    return await svc.redraft(get_db(), product_id)


@router.get("/{product_id}/candidates")
async def candidates(product_id: str, q: str | None = Query(None, max_length=60), limit: int = Query(50, ge=1, le=200)):
    """Stacks that can still be added to the product (Selling, priced, free), by name."""
    return await svc.candidates(get_db(), product_id, q, limit)


@router.post("/{product_id}/items")
async def add_items(product_id: str, body: MysteryItemsIn):
    return await svc.add_items(get_db(), product_id, body.picks)


@router.post("/{product_id}/items/remove")
async def remove_items(product_id: str, body: MysteryItemsIn):
    return await svc.remove_items(get_db(), product_id, body.picks)


@router.post("/{product_id}/dissolve")
async def dissolve(product_id: str):
    """Move every item back (unplaced) and delete the product."""
    return await svc.dissolve(get_db(), product_id)


@router.post("/{product_id}/queue", status_code=201)
async def queue(product_id: str, republish: bool = False):
    try:
        return await pq.confirm_mystery(get_db(), product_id, republish=republish)
    except pq.QueueError as e:
        raise HTTPException(e.status, str(e))


@router.get("/{product_id}/photos")
async def list_photos(product_id: str):
    return await photos_svc.list_for_stack(get_db(), f"mystery:{product_id}")


@router.post("/{product_id}/photos", status_code=201)
async def add_photo(product_id: str, request: Request, kind: str = Query("other", max_length=20)):
    raw = await _body(request)
    try:
        return await photos_svc.add(get_db(), f"mystery:{product_id}", raw, kind)
    except photos_svc.PhotoError as e:
        raise _wrap(e)
