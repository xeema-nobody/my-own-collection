from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, get_game
from app.db.models import BundlePurchaseIn, BundleSaleIn
from app.services.trade import bundles as svc

router = APIRouter(prefix="/api/collection/bundles", tags=["bundles"], dependencies=[Depends(get_game)])


@router.post("/sale/preview")
async def sale_preview(body: BundleSaleIn):
    """Shares, per-copy prices and errors of a bundle sale. Writes nothing."""
    return await svc.preview_sale(get_db(), body)


@router.post("/sale", status_code=201)
async def sale(body: BundleSaleIn):
    return await svc.sell(get_db(), body)


@router.post("/purchase/preview")
async def purchase_preview(body: BundlePurchaseIn):
    """Reference value, shares, per-copy cost and what it replaces. Writes nothing."""
    return await svc.preview_purchase(get_db(), body)


@router.post("/purchase", status_code=201)
async def purchase(body: BundlePurchaseIn):
    return await svc.buy(get_db(), body)


@router.get("")
async def bundles(kind: str | None = Query(None, pattern="^(sale|purchase)$"), limit: int = Query(50, ge=1, le=500)):
    return await svc.list_bundles(get_db(), kind, limit)


@router.get("/{bundle_id}")
async def bundle(bundle_id: str):
    return await svc.get_bundle(get_db(), bundle_id)
