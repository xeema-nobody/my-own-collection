from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.db.models import PlaceApplyIn, PlaceIn, PlaceMoveIn, PlacePatch, PlaceRuleIn
from app.security import require_laptop
from app.services.collection import places as svc

# Laptop only (managing where cards are stored); the phone only adds, with an optional place on the add body.
router = APIRouter(prefix="/api/places", tags=["places"], dependencies=[Depends(require_laptop), Depends(get_game)])
OWN = Query("all", pattern="^(all|own|selling)$")


@router.get("")
async def list_places():
    return await svc.all_places(get_db())


@router.post("", status_code=201)
async def create(body: PlaceIn):
    return await svc.create(get_db(), body)


@router.post("/move")
async def move(body: PlaceMoveIn):
    return await svc.move(get_db(), body)


@router.get("/where")
async def where(ownership: str = OWN):
    return await svc.where(get_db(), ownership)


@router.get("/summary")
async def summary(ownership: str = OWN):
    return await svc.summary(get_db(), ownership)


@router.get("/rules")
async def rules():
    return await svc.rules(get_db())


@router.put("/rules")
async def set_rule(body: PlaceRuleIn):
    return await svc.set_rule(get_db(), body.set_id, body.place_id)


@router.delete("/rules/{set_id}")
async def delete_rule(set_id: str):
    return await svc.delete_rule(get_db(), set_id)


@router.get("/proposals")
async def proposals():
    return await svc.proposals(get_db())


@router.post("/proposals/apply")
async def apply(body: PlaceApplyIn):
    return await svc.apply_proposals(get_db(), body.keys)


@router.get("/{place_id}/cards")
async def place_cards(place_id: str, ownership: str = OWN, recursive: bool = True,
                      source: str = Query("all", pattern="^(all|collection|deck)$")):
    return await svc.cards(get_db(), place_id, ownership, recursive, source)


@router.patch("/{place_id}")
async def patch(place_id: str, body: PlacePatch):
    return await svc.patch(get_db(), place_id, body)


@router.delete("/{place_id}")
async def delete(place_id: str, clear: bool = False):
    return await svc.delete(get_db(), place_id, clear)
