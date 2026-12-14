"""Proposer v4f (8f F, docs 12.19): conditional attacks, one-copy filler Basics, Basic-opening repair, narrow search, energy total.
Pure, no network."""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_deck_energy import en
from test_deck_lines import check_lines, good, propose, stg1, stg2
from test_deck_proposals import FILLER, atk, card, ev
from test_deck_trainers import pk, tcard, view

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp
from app.services.decks.deck_rules import is_pokemon
from app.services.decks.decks import _analyse as ev_odds

NOTHING = "If your opponent doesn't have exactly 3 or 4 Prize cards remaining, this attack does nothing."
CHAIN = "You can use this attack only if this Pokémon used Stun Needle during your last turn."
SPECIAL = ("Prism Energy", "Boomerang Energy", "Gift Energy", "Spiky Energy")


# ---- F2 conditional attacks ---------------------------------------------------------------------------------------------
def a(dmg, effect=None, cost=("Fire",)):
    return {"name": "X", "cost": list(cost), "damage": str(dmg), "effect": effect}


def test_does_nothing_attack_is_worth_nothing():
    assert pm.attack_value(a(120, NOTHING)) == 0
    assert pm.attack_value(a(90, "If your opponent's Active Pokémon isn't a Pokémon ex, this attack does nothing.")) == 0


def test_chained_attack_counts_half():
    assert pm.attack_value(a(100, CHAIN)) == pytest.approx(50)


def test_plain_and_other_effects_unchanged():
    assert pm.attack_value(a(60)) == 60
    assert pm.attack_value(a(50, "Flip a coin. If heads, this attack does 30 more damage.")) == pytest.approx(50 * pm.COIN)
    assert "conditional" in pm.attack_notes(a(120, NOTHING))
    assert "conditional" in pm.attack_notes(a(100, CHAIN))


def test_real_attacker_needs_value_or_ability():
    types = {"Fire"}
    weak = card("w", "Weak", 1, types=("Fire",), attacks=[atk(("Fire",), 30)])
    strong = card("s", "Strong", 1, types=("Fire",), attacks=[atk(("Fire",), 60)])
    cond = card("c", "Cond", 1, types=("Fire",), attacks=[a(120, NOTHING)])
    abil = {**weak, "abilities": [{"name": "Draw", "effect": "Once during your turn, you may draw a card."}]}
    assert not pm.real_attacker(weak, types, 3)
    assert pm.real_attacker(strong, types, 3)
    assert not pm.real_attacker(cond, types, 3)
    assert pm.real_attacker(abil, types, 3)


def test_conditional_main_line_is_not_preferred():
    pool = [card("a", "Bird", 4, types=("Fire",), attacks=[a(120, NOTHING)]), card("b", "Plain", 4, types=("Fire",), attacks=[atk(("Fire",), 70)])]
    c = dp.Cards(pool + FILLER, {"Fire"}, "beginner", "casual", {})
    assert "bird" not in c.by_name and "plain" in c.by_name        # the conditional 120 is worth 0: junk, never a main line


# ---- F3 one-copy filler Basics ------------------------------------------------------------------------------------------
def basics_pool():
    return [good(f"b{i}", f"Mon{i}", 4) for i in range(6)] + [
        card("w", "Weakling", 1, types=("Fire",), attacks=[atk(("Fire",), 30)]),
        card("s", "Solo", 1, types=("Fire",), attacks=[atk(("Fire",), 70)])]


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_weak_one_copy_basic_is_never_filler(seed):
    out = propose(basics_pool(), level="beginner", seed=seed)
    assert out["candidates"]
    for c in out["candidates"]:
        assert not any(e["name"] == "Weakling" for e in c["entries"])


def test_one_copy_basic_with_a_real_attack_may_stay():
    out = propose(basics_pool(), level="beginner")
    assert any(e["name"] == "Solo" for c in out["candidates"] for e in c["entries"])


# ---- F1 odds repair -------------------------------------------------------------------------------------------------------
def line_pool():
    lines = []
    for i in range(3):
        lines += [good(f"l{i}", f"L{i}", 4), stg1(f"m{i}", f"L{i}b", 4, f"L{i}"), stg2(f"n{i}", f"L{i}c", 2, f"L{i}b")]
    return lines + [good(f"p{i}", f"Plain{i}", 4) for i in range(8)]


def odds_propose(pool, level, power="strong", seed=0):
    return dp.propose(pool + FILLER, "Fire", level, power, 3, ev_odds, seed)


def test_repair_never_lowers_the_opening_odds_and_keeps_the_rules(monkeypatch):
    pool = line_pool()
    base = {}
    monkeypatch.setattr("app.services.decks.proposals.build.REPAIR_MAX_P", 20)
    monkeypatch.setattr("app.services.decks.proposals.entry.REPAIR_MAX_P", 20)
    monkeypatch.setattr("app.services.decks.proposals.build.REPAIR_MIN_T", 26)
    for lv in ("intermediate", "advanced"):
        for c in odds_propose(pool, lv)["candidates"]:
            base[(lv, c["archetype"], c["deck"]["name"])] = c["report"]["playtest"]["p_basic_opening"]
    monkeypatch.undo()
    for lv in ("intermediate", "advanced"):
        for c in odds_propose(pool, lv)["candidates"]:
            old = base.get((lv, c["archetype"], c["deck"]["name"]))
            if old is not None:
                assert c["report"]["playtest"]["p_basic_opening"] >= min(old, dp.BASIC_GATE)      # repair stops at the gate (12.21 G1)
            mons = sum(e["quantity"] for e in c["entries"] if is_pokemon(e))
            tnr_ = sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Trainer")
            assert mons <= max(dp.REPAIR_MAX_P, dp.SHORT_P_MAX) and tnr_ <= 30
            assert sum(e["quantity"] for e in c["entries"]) + sum(c["deck"]["energy"].values()) == 60
            check_lines(c, pool + FILLER, lv, "strong")


def test_missed_gate_is_named_in_the_why_list():
    pool = line_pool()
    for c in odds_propose(pool, "advanced")["candidates"]:
        p = c["report"]["playtest"]["p_basic_opening"]
        said = [w for w in c["why"] if w.startswith("Basic opening")]
        assert bool(said) == (p < dp.BASIC_GATE), (p, c["why"])


# ---- F4 narrow search -----------------------------------------------------------------------------------------------------
def test_poffin_needs_three_targets():
    two = tr.live_targets(tcard("Buddy-Buddy Poffin"), view(pk("Squirtle", 2, hp=50), pk("Big", 4, hp=90)))
    assert two[0] == 0 and "3 or more" in two[1] and "has 2" in two[1]
    three = tr.live_targets(tcard("Buddy-Buddy Poffin"), view(pk("Squirtle", 3, hp=50), pk("Big", 4, hp=90)))
    assert three[0] == 3


def test_rare_candy_still_live_with_one_stage_2():
    mons = [pk("Squirtle", 4), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle", hp=90), pk("Blastoise", 1, ("Stage 2",), frm="Wartortle", hp=170)]
    assert tr.live_targets(tcard("Rare Candy"), view(*mons))[0] >= 1


# ---- F5 energy total ------------------------------------------------------------------------------------------------------
def energy_pool(n_special):
    return [good(f"b{i}", f"Mon{i}", 4) for i in range(6)] + [en(n, 4) for n in SPECIAL[:n_special]]


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.integers(0, 4), st.sampled_from(["beginner", "intermediate", "advanced"]), st.integers(0, 3))
def test_basic_plus_special_energy_never_above_16(n_special, level, seed):
    pool = energy_pool(n_special)
    for c in dp.propose(pool + FILLER, "Fire", level, "mid", 3, ev, seed)["candidates"]:
        special = sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Energy")
        mons = sum(e["quantity"] for e in c["entries"] if is_pokemon(e))
        assert special + sum(c["deck"]["energy"].values()) <= 16 or mons >= dp.POKEMON_MAX, c["deck"]["name"]   # a thin Trainer pool at 20 Pokémon is the only way over
