from datetime import datetime, timedelta, timezone

from fastapi import Depends, APIRouter, Query

from app.game import gf
from app.api.deps import get_game, get_db
from app.services import collection as svc
from app.services.movers import movers
from app.services.snapshots import VALUATION_VERSION

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(get_game)])


@router.get("/history")
async def history(days: int = Query(90, ge=1, le=3650), include_legacy: bool = False):
    """Snapshots from before `VALUATION_VERSION` 2 priced graded stacks at their raw price: hidden unless asked."""
    since = (datetime.now(timezone.utc) - timedelta(days=days)).strftime("%Y-%m-%d")
    flt: dict = gf(date={"$gte": since})
    if not include_legacy:
        flt["valuation_version"] = {"$gte": VALUATION_VERSION}
    return [{**{k: v for k, v in s.items() if k != "_id"}, "legacy_valuation": s.get("valuation_version", 1) < VALUATION_VERSION}
            async for s in get_db().collection_snapshots.find(flt).sort("date", 1)]


@router.get("/breakdown")
async def breakdown(by: str = "set", ownership: str = Query("selling", pattern="^(all|own|selling)$")):
    rows = await svc.valuate(get_db(), ownership=ownership)
    out: dict[str, int] = {}
    for r in rows:
        if r["value"] is None or not r["card"]:
            continue
        c, it = r["card"], r["item"]
        key = {"set": c["set"]["name"], "rarity": c.get("rarity") or "Unknown", "tcg": c["tcg"],
               "condition": it.get("condition") or "Graded", "language": it["language"]}.get(by, "?")
        out[key] = out.get(key, 0) + r["value"]
    return [{"name": k, "value": v} for k, v in sorted(out.items(), key=lambda x: -x[1])]


@router.get("/places")
async def places_summary(ownership: str = Query("all", pattern="^(all|own|selling)$")):
    """Where-are-they headline for the Dashboard: copies / value per top place and the unplaced bucket."""
    from app.services import places
    return await places.summary(get_db(), ownership)


@router.get("/movers")
async def top_movers(days: int = Query(7, ge=1, le=365)):
    return await movers(get_db(), days)
