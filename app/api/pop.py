from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import get_db, get_game
from app.services.pricing import pop_queue as svc

router = APIRouter(prefix="/api/pop", tags=["pop"], dependencies=[Depends(get_game)])


class PageIn(BaseModel):
    html: str
    final_url: str | None = None
    title: str | None = None


class FailIn(BaseModel):
    reason: str
    blocked: bool = False


async def _run(coro):
    try:
        return await coro
    except svc.QueueError as e:
        raise HTTPException(e.status, str(e)) from None


@router.post("/queue/next")
async def next_item():
    """The extension claims the next page of the running population run. Null = nothing to do (the run is finished)."""
    return await svc.claim_next(get_db())


@router.post("/queue/{item_id}/page")
async def page(item_id: str, body: PageIn):
    return await _run(svc.submit_page(get_db(), item_id, body.html, body.final_url, body.title))


@router.post("/queue/{item_id}/fail")
async def fail(item_id: str, body: FailIn):
    return await _run(svc.fail_item(get_db(), item_id, body.reason, body.blocked))
