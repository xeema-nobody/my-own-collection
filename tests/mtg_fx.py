"""Commander fixture cards (tests/fixtures/scryfall/commander_cards.json) mapped like the real import (no network)."""
import json
from pathlib import Path

from app.providers.catalog.scryfall import map_card

_RAW = json.loads((Path(__file__).parent / "fixtures" / "scryfall" / "commander_cards.json").read_text())


def cards() -> dict[str, dict]:
    """name -> catalog doc (the catalog stores the `A // B` name for double-faced cards; keys are the full names)."""
    out = {}
    for r in _RAW:
        d = map_card(r)
        d.pop("_prices_raw", None)
        d.pop("_sources", None)
        out[r["name"]] = d
    return out


def card(name: str) -> dict:
    c = cards()
    if name in c:
        return c[name]
    return next(v for k, v in c.items() if k.split(" // ")[0] == name)
