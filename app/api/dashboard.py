
from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.services.collection import collection as svc
from app.services.pricing import snapshots
from app.services.pricing.movers import movers

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"], dependencies=[Depends(get_game)])


@router.get("/history")
async def history(days: int = Query(90, ge=1, le=3650), include_legacy: bool = False):
    """Snapshots from before `VALUATION_VERSION` 2 priced graded stacks at their raw price: hidden unless asked."""
    return await snapshots.history(get_db(), days, include_legacy)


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
    from app.services.collection import places
    return await places.summary(get_db(), ownership)


@router.get("/movers")
async def top_movers(days: int = Query(7, ge=1, le=365)):
    return await movers(get_db(), days)
