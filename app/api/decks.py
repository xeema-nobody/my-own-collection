from typing import Literal

from fastapi import APIRouter, Depends, Query

from app.api.deps import decks_game, ensure_idle, get_db, spawn
from app.db.models import (
    CandPlaytest,
    DeckCardsSet,
    DeckIn,
    DeckPatch,
    PlaytestAct,
    PlaytestStart,
    ProposalAccept,
    ProposeIn,
)
from app.security import require_laptop
from app.services.decks import decks as svc

# Laptop only: nothing here is in the phone allowlist.
router = APIRouter(prefix="/api/decks", tags=["decks"], dependencies=[Depends(require_laptop), Depends(decks_game)])


@router.get("")
async def list_decks():
    return await svc.list_decks(get_db())


@router.post("", status_code=201)
async def create(body: DeckIn):
    return await svc.create(get_db(), body)


@router.post("/proposals")
async def propose(body: ProposeIn):
    """Candidate decks from the free cards (read only: nothing is stored)."""
    return await svc.propose(get_db(), body)


@router.post("/proposals/accept", status_code=201)
async def accept(body: ProposalAccept):
    return await svc.accept(get_db(), body)


@router.post("/proposals/playtest/{op}")
async def candidate_playtest(op: Literal["start", "act", "stats"], body: CandPlaytest):
    """Try an unsaved candidate: stateless like the deck playtest, nothing is stored or reserved."""
    return await svc.candidate_playtest(get_db(), op, body)


@router.get("/{deck_id}")
async def get_deck(deck_id: str):
    return await svc.get(get_db(), deck_id)


@router.patch("/{deck_id}")
async def patch(deck_id: str, body: DeckPatch):
    return await svc.patch(get_db(), deck_id, body)


@router.delete("/{deck_id}")
async def dissolve(deck_id: str):
    return await svc.delete(get_db(), deck_id)


@router.put("/{deck_id}/cards")
async def set_cards(deck_id: str, body: DeckCardsSet):
    return await svc.set_cards(get_db(), deck_id, body.cards)


@router.get("/{deck_id}/report")
async def report(deck_id: str):
    return await svc.report(get_db(), deck_id)


@router.post("/{deck_id}/prices", status_code=202)
async def prices(deck_id: str):
    """Price the deck's own cards that have no price (catalog fetch, on demand)."""
    await ensure_idle("price_refresh")
    r = await svc.price(get_db(), deck_id)
    run = r.pop("run", None)
    if run:
        spawn(run)
    return r


@router.post("/{deck_id}/playtest/start")
async def playtest_start(deck_id: str, body: PlaytestStart):
    """Shuffle, opening hand with official mulligans, 6 Prizes. Returns the card list (slot -> card) and the state."""
    return await svc.playtest_start(get_db(), deck_id, body.seed)


@router.post("/{deck_id}/playtest/act")
async def playtest_act(deck_id: str, body: PlaytestAct):
    return await svc.playtest_act(get_db(), deck_id, body.state, body.action, body.slot)


@router.get("/{deck_id}/playtest/stats")
async def playtest_stats(deck_id: str, n: int = Query(1000, ge=10, le=20000), seed: int | None = Query(None, ge=0, le=2**31 - 1)):
    return await svc.playtest_stats(get_db(), deck_id, n, seed)
