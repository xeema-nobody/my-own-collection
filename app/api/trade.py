from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.services import purchases as svc
from app.services import sold as sold_svc

router = APIRouter(prefix="/api/trade", tags=["trade"], dependencies=[Depends(get_game)])

_DAY = "^\\d{4}-\\d{2}-\\d{2}$"


@router.get("/purchases")
async def purchases(kind: str | None = Query(None, pattern="^(single|slab|sealed|other)$"), since: str | None = Query(None, pattern=_DAY),
                    until: str | None = Query(None, pattern=_DAY), source: str | None = None, type: str | None = Query(None, pattern="^(purchased|traded)$"),
                    status: str | None = Query(None, pattern="^(owned|sold|gifted|removed)$"), q: str | None = None,
                    limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    """What was bought: owned stacks and exit snapshots with a paid cost; bundle purchases grouped. Read-only."""
    return await svc.list_purchases(get_db(), kind, since, until, source, type, status, q, limit, offset)


@router.get("/report")
async def report(since: str | None = Query(None, pattern=_DAY), until: str | None = Query(None, pattern=_DAY)):
    """Spent vs received, net cash, realised profit, owned at cost. Read-only."""
    return await svc.report(get_db(), since, until)


@router.get("/sold")
async def sold(since: str | None = Query(None, pattern=_DAY), until: str | None = Query(None, pattern=_DAY), platform: str | None = Query(None, max_length=60),
               reason: str | None = Query(None, pattern="^(sold|gifted|removed)$"), kind: str | None = Query(None, pattern="^(single|slab|sealed|other)$"),
               q: str | None = Query(None, max_length=100), limit: int = Query(30, ge=1, le=200), offset: int = Query(0, ge=0)):
    """Sold / gifted / removed history, newest first, filtered and paged by line (a bundle sale is one line). Read-only."""
    return await sold_svc.list_sold(get_db(), since, until, platform, reason, kind, q, limit, offset)
