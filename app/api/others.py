from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.db.models import OtherIn
from app.services.collection import others as svc

router = APIRouter(prefix="/api/others", tags=["others"], dependencies=[Depends(get_game)])


@router.get("")
async def entries(q: str | None = None, limit: int = Query(100, ge=1, le=300)):
    """Other (manual) catalog entries added so far."""
    return await svc.list_entries(get_db(), q, limit)


@router.post("", status_code=201)
async def add_other(body: OtherIn):
    """Define-or-find the item by name, then add one stack to the collection."""
    return await svc.add(get_db(), body)
