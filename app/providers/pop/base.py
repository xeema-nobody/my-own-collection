"""Shared shapes for official pop parsers.

A parsed row: `{"number": "205", "name": "Mew ex", "variant": "Hyper Rare Holo", "total": 4165,
"pop": {"1": n, ... "10": n}, "top": {...}}`. `pop["10"]` is the PLAIN 10 only (CGC Gem Mint 10, BGS 10, PSA 10,
ACE 10); Pristine / Perfect / Black Label counts go to `top` and only show in tooltips (docs/variant-prices-and-pop-login.md 2.2)."""
import re

NUM_RE = re.compile(r"^\s*#?([A-Za-z]*\d+[A-Za-z]*)")


def card_number(text: str | None) -> str:
    """'205/165' -> '205', 'SWSH135' -> 'SWSH135', '#12' -> '12'. Empty when unreadable. Leading zeros dropped from pure digits."""
    m = NUM_RE.match((text or "").split("/")[0])
    if not m:
        return ""
    n = m.group(1)
    return n.lstrip("0") or "0" if n.isdigit() else n.upper()


def to_int(text: str | None) -> int:
    """'1,292' -> 1292; blank / junk -> 0 (a blank pop cell is a real zero)."""
    digits = re.sub(r"[^\d]", "", text or "")
    return int(digits) if digits else 0
