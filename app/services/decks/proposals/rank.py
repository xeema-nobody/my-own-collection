"""Candidate ranking, energy split and plan support keys."""
import random
from collections import Counter
from typing import Callable

from app.services.decks import deck_energy as de
from app.services.decks import deck_pokemon as pm
from app.services.decks.deck_rules import is_pokemon, stage
from app.services.decks.proposals.consts import (
    BASIC_GATE,
    ENERGY_FLOOR,
    MIN_EVOLVED,
    MIN_LINE_CARDS,
    MIN_MAIN_EVOLVED,
)
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.scoring import _best_attack, _value


def _split_energy(mons: list[dict], total: int, types: set[str]) -> dict[str, int]:
    """Basic energy per type, weighted by the attack costs of the chosen Pokémon (Colorless is flexible, ignored)."""
    w: Counter = Counter()
    for m in mons:
        costs = [t for a in m.get("attacks") or [] for t in a.get("cost") or [] if t in types]
        for t in costs or [t for t in m.get("types") or [] if t in types]:
            w[t] += m["quantity"]
    if not w or total <= 0:
        return {}
    ts = [t for t, _ in w.most_common()]
    while len(ts) > 1 and total < 4 * len(ts):
        ts.pop()
    out = {t: min(4, total // len(ts)) for t in ts}
    rest, wsum = total - sum(out.values()), sum(w[t] for t in ts)
    shares = {t: rest * w[t] / wsum for t in ts}
    for t in ts:
        out[t] += int(shares[t])
    for t in sorted(ts, key=lambda t: shares[t] - int(shares[t]), reverse=True)[:total - sum(out.values())]:
        out[t] += 1
    return out


def _basic_split(mons: list[dict], total: int, types: set[str], special: list[dict], floors: dict[str, int]) -> dict[str, int]:
    """Basic energy per type once the Special Energy cards (each one card, credited to the types it provides) are counted in."""
    n = sum(e["quantity"] for e in special)
    base = _split_energy(mons, total + n, types)
    return de.size(base, total, de.credit(special, types), floors)


def _score(rep: dict) -> tuple:
    pt = rep.get("playtest") or {}
    odds = 0.5 * pt.get("p_basic_opening", 0) + 0.5 * pt.get("p_energy_turn2", 0)
    return (rep["ready"], pt.get("p_basic_opening", 0) >= BASIC_GATE, round(odds - 0.02 * len(rep["warnings"]), 4))


def _pt(cand: dict) -> dict:
    return cand["report"].get("playtest") or {}


def _odds_key(cand: dict, gate: Callable[[dict], bool]) -> tuple:
    return (cand["report"]["ready"], gate(cand), _pt(cand).get("p_basic_opening", 0))


def _better(alt: dict, cur: dict) -> bool:
    """A repaired variant replaces the deck only when the Basic odds rise and P(energy by turn 2) stays at ENERGY_FLOOR or does not fall (12.21 G1)."""
    pa, pc = _pt(alt), _pt(cur)
    return (alt["report"]["ready"] >= cur["report"]["ready"] and pa.get("p_basic_opening", 0) > pc.get("p_basic_opening", 0)
            and (pa.get("p_energy_turn2", 0) >= ENERGY_FLOOR or pa.get("p_energy_turn2", 0) >= pc.get("p_energy_turn2", 0)))


def _thin_lines(cand: dict, c: "Cards", main: list[str]) -> str | None:
    """12.31 L3: why the evolution lines of a candidate are too thin (fewer than MIN_LINE_CARDS line cards, MIN_EVOLVED evolved ones, or
    MIN_MAIN_EVOLVED evolved cards in the main line), else None."""
    names = {n for ch in _lines_in(cand, c) for n in ch}
    mons = [e for e in cand["entries"] if is_pokemon(e) and e["name"].lower() in names]
    line, evolved = sum(e["quantity"] for e in mons), sum(e["quantity"] for e in mons if stage(e))
    in_main = sum(e["quantity"] for e in mons if stage(e) and e["name"].lower() in main)
    if line >= MIN_LINE_CARDS and evolved >= MIN_EVOLVED and in_main >= MIN_MAIN_EVOLVED:
        return None
    return f"{line} line cards, {evolved} evolved, {in_main} evolved in the main line (needs {MIN_LINE_CARDS} line cards, {MIN_EVOLVED} evolved, {MIN_MAIN_EVOLVED} in the main line)"


def hard_hitters(cand: dict, c: "Cards") -> int:
    """12.33 M6: Pokémon copies in the candidate with a castable attack worth DUAL_DMG or more."""
    return sum(e["quantity"] for e in cand["entries"] if is_pokemon(e) and (a := _best_attack(e, c.types, c.cap)) and _value(a) >= pm.DUAL_DMG)


def _lines_in(cand: dict, c: "Cards") -> list[list[str]]:
    have = {e["name"].lower() for e in cand["entries"] if is_pokemon(e)}
    return [ch for ch in c.chains if len(ch) > 1 and all(n in have for n in ch)]


# ---- plans and candidates -----------------------------------------------------------------------------------------
def _noiser(seed: int) -> Callable[[str], float]:
    """Per-key relative noise in [-SEED_REL, +SEED_REL]: 0 for seed 0 (plain ranking), else stable for the same seed + key (12.31 L6)."""
    return (lambda key: (random.Random(f"{seed}|{key}").random() * 2 - 1) * pm.SEED_REL) if seed else (lambda key: 0.0)


def _band(seed: int) -> Callable[[str], float]:
    """Support-line noise in [-NOISE_BAND, +NOISE_BAND] score points: 0 for seed 0, else stable for the same seed + key (12.25 I1)."""
    return (lambda key: (random.Random(f"band|{seed}|{key}").random() * 2 - 1) * pm.NOISE_BAND) if seed else (lambda key: 0.0)


def support_key(c: "Cards", ch: list[str], arch: str, syn: float, band: Callable[[str], float], avoid: set[str]) -> tuple:
    """Sort key of a support chain (lower first): the old groups (avoid, line / plain), then ONE number: chain score + synergy points + seed band."""
    grp = (len(ch) > 1, bool(set(ch) & avoid)) if arch == "beatdown" else (bool(set(ch) & avoid), len(ch) < 2)
    return (*grp, -(c.chain_score(ch) + pm.SYNERGY_POINTS * syn + band("|".join(ch))))


def _complete(c: "Cards", ch: list[str]) -> bool:
    return len(ch) >= 2 and all(c.counts(ch))
