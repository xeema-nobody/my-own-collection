"""The game a request works in (header `X-Moc-Game`, default pokemon), carried in a ContextVar so services
can scope their queries without every signature growing a parameter. Set by `api.deps.get_game`; tasks
spawned from a request copy it. Background code with no request (scheduler) uses `use_game` per game.

Docs written before the `game` field existed (and test docs) have none: they count as the default game, so
filters match `game in (<game>, missing)` for pokemon and `game == <game>` for any other."""
from contextlib import contextmanager
from contextvars import ContextVar

from app.config import DEFAULT_GAME

_game: ContextVar[str] = ContextVar("moc_game", default=DEFAULT_GAME)


def current() -> str:
    return _game.get()


@contextmanager
def use_game(game: str):
    tok = _game.set(game)
    try:
        yield game
    finally:
        _game.reset(tok)


def set_current(game: str) -> None:
    _game.set(game)


def gf(game: str | None = None, **extra) -> dict:
    """Mongo filter for the current (or given) game, merged with `extra` fields."""
    g = game or current()
    return {"game": {"$in": [g, None]} if g == DEFAULT_GAME else g, **extra}


def stamp(doc: dict, game: str | None = None) -> dict:
    """`doc` with `game` set (for inserts / $setOnInsert)."""
    return {**doc, "game": game or current()}
