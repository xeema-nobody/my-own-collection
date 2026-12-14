"""Why-list notes: odds, repair, basic-energy."""
from math import comb

from app.services.decks import deck_energy as de
from app.services.decks.deck_rules import DECK_SIZE
from app.services.decks.playtest import p_basic as pt_basic
from app.services.decks.proposals.consts import BASIC_ENERGY_NOTE, BASIC_GATE
from app.services.decks.proposals.pool import Cards
from app.services.decks.proposals.scoring import _best_attack


def odds_note(p_open: float | None, basics: int | None = None) -> str | None:
    """Why-list line when the Basic opening misses the gate; rounded down so a miss never reads 90% (12.23 H6). With the Basic count
    it names how many are needed (12.27 J3)."""
    if p_open is None or p_open >= BASIC_GATE:
        return None
    need = next((b for b in range(61) if pt_basic(60, b) >= BASIC_GATE), None)
    tail = f"({basics} Basics in 60; {need} needed for {round(BASIC_GATE * 100)}%)" if basics is not None else f"(target {round(BASIC_GATE * 100)}%)"
    return f"Basic opening {int(p_open * 100 + 1e-9)}% {tail}: too few Basics for these lines"


def repair_note(p: int, t: int, e: int) -> str:
    return f"Repaired for the Basic opening: {p} Pokémon, {t} Trainers, {e} energy"


def basic_energy_note(p: float | None) -> str | None:
    """12.29 K3: P(Basic and energy in the opening 7) under 80% is named; rounded down (12.23 H6)."""
    return None if p is None or p >= BASIC_ENERGY_NOTE else f"Basic and energy in the opening {int(p * 100 + 1e-9)}%"


def pay_odds(cand: dict, c: "Cards", main: list[str], basics: int) -> dict | None:
    """12.31 L8 (report only, exact): odds with only the energy that can pay the main attack's coloured cost. `pay` = Basic energy of those
    colours + Special Energy that provides one of them (rainbow: all). None when the main attack costs only Colorless. Turn 2 = the 8 cards seen
    before the first attack (7 + 1 draw); the opening = the first 7."""
    a = _best_attack(c.top(main), c.types, c.cap)
    need = {t for t in (a or {}).get("cost") or [] if t != "Colorless"}
    if not need:
        return None
    pay = sum(n for t, n in cand["deck"]["energy"].items() if t in need)
    for e in cand["entries"]:
        if e["supertype"] == "Energy":
            r = de.parse(e)
            if r.rainbow or need & set(r.units):
                pay += e["quantity"]
    miss = lambda n, k: comb(DECK_SIZE - n, k) / comb(DECK_SIZE, k)      # noqa: E731  P(none of n given cards in k drawn)
    return {"pay": pay, "need": sorted(need), "p_pay_turn2": 1 - miss(pay, 8),
            "p_basic_and_pay": 1 - miss(basics, 7) - miss(pay, 7) + comb(DECK_SIZE - basics - pay, 7) / comb(DECK_SIZE, 7)}
