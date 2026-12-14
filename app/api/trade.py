from fastapi import APIRouter, Depends, HTTPException, Path, Query

from app.api.deps import get_db, get_game
from app.services.collection import ledger as ledger_svc
from app.services.collection import portfolio as portfolio_svc
from app.services.trade import purchases as svc
from app.services.trade import sold as sold_svc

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


@router.get("/ledger")
async def ledger(kind: str | None = Query(None, pattern="^(opening|bundle|item)$"), status: str | None = Query(None, pattern="^(open|recovered)$"),
                 since: str | None = Query(None, pattern=_DAY), until: str | None = Query(None, pattern=_DAY), q: str | None = Query(None, max_length=100),
                 limit: int = Query(50, ge=1, le=500), offset: int = Query(0, ge=0)):
    """Investment ledger: cost vs held value vs real proceeds per opening / bundle / bought item. Read-only."""
    return await ledger_svc.ledger(get_db(), kind, status, since, until, q, limit, offset)


@router.get("/ledger/{line}/{line_id}")
async def ledger_line(line: str = Path(pattern="^(opening|bundle|item)$"), line_id: str = Path(max_length=60)):
    """One ledger line with its members: held copies, sold rows with their share, copies given away."""
    out = await ledger_svc.line_detail(get_db(), line, line_id)
    if out is None:
        raise HTTPException(404, "ledger line not found")
    return out


@router.get("/portfolio")
async def portfolio():
    """Value of everything held now (own, selling, deck cards, sealed, slabs, others), each copy once. Read-only."""
    return await portfolio_svc.portfolio(get_db())
