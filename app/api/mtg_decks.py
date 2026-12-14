from fastapi import APIRouter, Depends, Query

from app.api.deps import commander_game, get_db
from app.db.models import MtgAccept, MtgDeckCardsSet, MtgDeckIn, MtgDeckPatch, MtgProposeIn
from app.security import require_laptop
from app.services.mtg import mtg_decks as svc

# Laptop only: nothing here is in the phone allowlist. Magic Commander decks (Step 9d, docs/mtg-deck-rules.md).
router = APIRouter(prefix="/api/mtg-decks", tags=["mtg-decks"], dependencies=[Depends(require_laptop), Depends(commander_game)])


@router.get("")
async def list_decks():
    return await svc.list_decks(get_db())


@router.post("", status_code=201)
async def create(body: MtgDeckIn):
    return await svc.create(get_db(), body)


@router.get("/commanders")
async def commanders(q: str | None = Query(None, max_length=80), singles: bool = Query(False)):
    """Owned free cards that can lead a deck, with their colour identity."""
    return await svc.commanders(get_db(), q, singles)


@router.get("/commanders/{stack_id}/partners")
async def partners(stack_id: str, q: str | None = Query(None, max_length=80), singles: bool = Query(False)):
    """Cards that legally pair with this commander (partner, partner with, friends forever, doctor's companion, background)."""
    return await svc.partners(get_db(), stack_id, q, singles)


@router.post("/proposals")
async def propose(body: MtgProposeIn):
    return await svc.propose(get_db(), body)


@router.post("/proposals/accept", status_code=201)
async def accept(body: MtgAccept):
    return await svc.accept(get_db(), body)


@router.get("/{deck_id}")
async def get_deck(deck_id: str):
    return await svc.get(get_db(), deck_id)


@router.patch("/{deck_id}")
async def patch(deck_id: str, body: MtgDeckPatch):
    return await svc.patch(get_db(), deck_id, body)


@router.delete("/{deck_id}")
async def dissolve(deck_id: str):
    return await svc.delete(get_db(), deck_id)


@router.put("/{deck_id}/cards")
async def set_cards(deck_id: str, body: MtgDeckCardsSet):
    return await svc.set_cards(get_db(), deck_id, body)


@router.get("/{deck_id}/report")
async def report(deck_id: str):
    return await svc.report(get_db(), deck_id)


@router.get("/{deck_id}/pool")
async def pool(deck_id: str, q: str | None = Query(None, max_length=80), role: str | None = Query(None, max_length=20), limit: int = Query(60, ge=1, le=200), singles: bool = Query(False)):
    """Free cards that may go into this deck (inside the colour identity)."""
    return await svc.pool(get_db(), deck_id, q, role, limit, singles)
