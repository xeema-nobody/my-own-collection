from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.game import current
from app.security import require_laptop
from app.services.collection import completion as svc

# Laptop only: read-only view of the own collection against the catalog.
router = APIRouter(prefix="/api/completion", tags=["completion"], dependencies=[Depends(require_laptop), Depends(get_game)])


@router.get("/sets")
async def sets(language: str | None = None):
    return await svc.sets(get_db(), current(), language)


@router.get("/sets/{set_id}")
async def set_cards(set_id: str, scope: str = Query("all", pattern="^(all|base|secret)$"),
                    show: str = Query("all", pattern="^(all|owned|missing)$"), language: str | None = None):
    return await svc.set_cards(get_db(), set_id, scope, show, language)
