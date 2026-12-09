import asyncio
import logging

from fastapi import Depends, Header, HTTPException, Query

from app import game as game_ctx
from app.config import DEFAULT_GAME, enabled_games
from app.db.mongo import get_db  # noqa: F401  (re-export: routers import db accessor from here)
from app.services import jobs as jobs_svc
from app.services.variants import union as variants_union, with_pattern_variants, with_set_variants

log = logging.getLogger(__name__)
_tasks: set[asyncio.Task] = set()


def spawn(coro):
    # Keep a ref so the task isn't GC'd; state lives in the `jobs` collection.
    t = asyncio.create_task(coro)
    _tasks.add(t)
    t.add_done_callback(lambda t: (_tasks.discard(t), t.exception() and log.error("job failed: %s", t.exception())))


async def ensure_idle(type_: str):
    # Fast 409; the unique partial index on `jobs` is the race-free backstop.
    if await jobs_svc.is_running(get_db(), type_):
        raise HTTPException(409, f"{type_} already running")


def clean(d: dict | None) -> dict | None:
    if d is None:
        return None
    d = {k: v for k, v in d.items() if k not in ("search_text", "name_norm", "number_sort")}
    d["id"] = d.pop("_id")
    if d.get("variants_found"):      # Step 16B: catalog variants + the ones found at the price sources
        d["variants"] = variants_union(d.get("variants"), d["variants_found"])
    if d.get("variants"):            # ball patterns of the BALL_SETS sets (static list, services/variants.py)
        d["variants"] = with_set_variants(d["variants"], (d.get("set") or {}).get("id") or d.get("set_id"))
    pat = with_pattern_variants(d.get("variants"), (d.get("set") or {}).get("id") or d.get("set_id"), d.get("rarity"))
    if pat or "variants" in d:       # Ascended Heroes pattern prints (static, services/variants.py)
        d["variants"] = pat
    return d


async def get_game(x_moc_game: str | None = Header(None), game: str | None = Query(None)) -> str:
    """Router dependency: validates `X-Moc-Game` (or `?game=` for plain download links; default pokemon) and makes it the request's game (see app/game.py).
    Must stay `async def`: a sync dependency runs in a thread and its context change would not reach the handler."""
    g = (x_moc_game or game or DEFAULT_GAME).strip().lower()
    if g not in enabled_games():
        raise HTTPException(400, f"unknown or disabled game {g!r}")
    game_ctx.set_current(g)
    return g


async def decks_game(game: str = Depends(get_game)) -> str:
    """Pokémon deck builder routers (`/api/decks`, `/api/deck-listings`): games with the 60-card builder."""
    g = enabled_games()[game]
    if not g.get("decks") or g.get("deck_kind", "pokemon") != "pokemon":
        raise HTTPException(404, "not available for this game")
    return game


async def commander_game(game: str = Depends(get_game)) -> str:
    """MTG Commander deck builder router (`/api/mtg-decks`, Step 9d)."""
    if enabled_games()[game].get("deck_kind") != "commander":
        raise HTTPException(404, "not available for this game")
    return game


async def deck_cards_game(game: str = Depends(get_game)) -> str:
    """Deck cards inventory routers: any game with `deck_cards` (MTG has the inventory before its deck builder)."""
    if not enabled_games()[game].get("deck_cards"):
        raise HTTPException(404, "not available for this game")
    return game
