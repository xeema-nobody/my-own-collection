"""Attack and card scoring helpers: what a Pokémon is worth for a theme."""
import re

from app.db.models import ENERGY_TYPES
from app.services.decks import deck_pokemon as pm
from app.services.decks.deck_rules import RULE_BOX, is_pokemon, stage


def _is_rule_box(e: dict) -> bool:
    return bool(set(e.get("subtypes") or []) & RULE_BOX) or e["name"].endswith(" ex")


def _allowed(e: dict, level: str, power: str) -> bool:
    s = stage(e)
    if s is None or (level == "beginner" and (s > 0 or e.get("abilities"))) or (level == "intermediate" and s > 1):
        return False
    return not (power == "casual" and _is_rule_box(e))


def detect_theme(theme: str | None, pool: list[dict]) -> tuple[str, str | None]:
    """('type', 'Fire') | ('name', 'charizard') | ('keyword', 'vmax') | ('auto', None)."""
    t = (theme or "").strip()
    if not t:
        return "auto", None
    for et in ENERGY_TYPES:
        if et.lower() == t.lower():
            return "type", et
    low = t.lower()
    if any(is_pokemon(e) and low in e["name"].lower() for e in pool):
        return "name", low
    return "keyword", low


# ---- single cards -------------------------------------------------------------------------------------------------
def _damage(a: dict) -> int:
    m = re.search(r"\d+", str(a.get("damage") or ""))
    return int(m.group()) if m else (10 if a.get("effect") else 0)


def fits(e: dict, types: set[str]) -> bool:
    """The card's own types are all payable by the deck's energy types (Colorless fits anywhere)."""
    own = {t for t in (e.get("types") or []) if t != "Colorless"}
    return own <= types


def _castable(a: dict, types: set[str], cap: int) -> bool:
    cost = a.get("cost") or []
    return len(cost) <= cap and all(t == "Colorless" or t in types for t in cost)


def _value(a: dict, w: float = 1.0) -> float:
    """Attack damage after its effects (D3); `w` scales how much the effects count (1 = full, 0 = plain damage). A text-only attack counts 10 first."""
    plain = float(_damage(a))
    return plain + (pm.attack_value(a, floor_text=10) - plain) * w


def _rate(a: dict, w: float = 1.0) -> float:
    """Value per energy, scaled by how much of a KO threat the attack is (12.21 G3: a cheap 30-damage poke does not make a main line)."""
    v = _value(a, w)
    return v / max(len(a.get("cost") or []), 1) * pm.ko_factor(v)


def attack_score(e: dict, types: set[str], cap: int, w: float = 1.0) -> float:
    """Best value per energy of an attack the deck can pay; -1 = no castable attack (a dead Pokémon), 0 = no data."""
    atks = e.get("attacks") or []
    if not atks:
        return 0.0 if not e.get("has_data", True) else -1.0
    ok = [a for a in atks if _castable(a, types, cap)]
    return max((_rate(a, w) for a in ok), default=-1.0)


def _best_attack(e: dict, types: set[str], cap: int) -> dict | None:
    ok = [a for a in e.get("attacks") or [] if _castable(a, types, cap)]
    return max(ok, key=lambda a: (_rate(a), _value(a)), default=None)


def _hp(e: dict) -> int:
    m = re.search(r"\d+", str(e.get("hp") or ""))
    return int(m.group()) if m else 0


def _print_key(e: dict, types: set[str], cap: int) -> tuple:
    """Best print first: damage per energy, HP, newer regulation mark, more copies, then a stable tie-break."""
    return (-attack_score(e, types, cap), -_hp(e), _neg(e.get("regulation_mark")), -e["quantity"], e["stack_id"])


def _neg(mark: str | None) -> tuple:
    return tuple(-ord(c) for c in (mark or ""))


def _type_of(e: dict) -> str | None:
    return next((t for t in e.get("types") or [] if t in ENERGY_TYPES), None)
