"""Proposer v4g (8f G, docs 12.21): Repel, KO threat of the main attack, weak filler Basics, repair keeps energy, line trim.
Pure, no network."""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_deck_f import line_pool, odds_propose
from test_deck_lines import check_lines, good, propose
from test_deck_proposals import FILLER, atk, card, tnr

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp
from app.services.decks.deck_rules import is_pokemon

REPEL = "Switch out your opponent's Active Pokémon to the Bench. (Your opponent chooses the new Active Pokémon.)"
ASLEEP = "Your opponent's Active Pokémon is now Asleep."


def fire_card(sid, name, qty, dmg, cost=1, effect=None, **kw):
    return card(sid, name, qty, types=("Fire",), attacks=[atk(("Fire",) * cost, dmg, effect)], **kw)


# ---- G2 Repel -----------------------------------------------------------------------------------------------------------
def test_repel_is_low_value_disruption_not_a_switch():
    fx = tr.parse(tnr("r", "Repel", 2, REPEL, "Item")).fx
    assert "switch" not in fx and "gust" not in fx
    assert fx.get("disruption") == pytest.approx(0.5)


def test_own_switch_cards_still_switch():
    assert tr.parse(tnr("s", "Switch", 4, "Switch your Active Pokémon with 1 of your Benched Pokémon.", "Item")).fx.get("switch")
    assert tr.parse(tnr("b", "Boss", 4, "Switch in 1 of your opponent's Benched Pokémon to the Active Spot.")).fx.get("gust")


def test_repel_never_takes_a_switch_slot():
    pool = [good(f"b{i}", f"Mon{i}", 4) for i in range(6)] + [tnr("r", "Repel", 2, REPEL, "Item"),
            tnr("sw", "Switch", 2, "Switch your Active Pokémon with 1 of your Benched Pokémon.", "Item")]
    for c in propose(pool, level="beginner")["candidates"]:
        assert c["roles"]["switch"] <= 2
        assert sum(e["quantity"] for e in c["entries"] if e["name"] == "Repel") <= c["roles"]["other"] + c["roles"]["extra"]


# ---- G3 KO threat -------------------------------------------------------------------------------------------------------
def test_ko_factor():
    assert pm.ko_factor(35) == pytest.approx(0.5)
    assert pm.ko_factor(70) == 1.0 and pm.ko_factor(200) == 1.0


def test_one_energy_poke_loses_to_a_real_attacker():
    cryo = fire_card("c", "Cryo", 2, 30, 1, ASLEEP, hp=90)
    big = fire_card("g", "Glast", 1, 100, 3, hp=130)
    types = {"Fire"}
    assert dp.attack_score(cryo, types, 3) < dp.attack_score(big, types, 3)


def test_weak_main_attack_is_named():
    pool = [fire_card(f"w{i}", f"Weak{i}", 4, 30) for i in range(6)]
    cs = propose(pool, level="beginner")["candidates"]
    assert cs and all(any(w.lower().startswith("weak main attack") for w in c["why"]) for c in cs)


def test_strong_main_attack_is_not_flagged():
    pool = [fire_card(f"s{i}", f"Strong{i}", 4, 90, 2) for i in range(6)]
    for c in propose(pool, level="beginner")["candidates"]:
        assert not any(w.lower().startswith("weak main attack") for w in c["why"])


# ---- G4 weak filler Basics ----------------------------------------------------------------------------------------------
def weak_pool():
    return [good(f"b{i}", f"Mon{i}", 4) for i in range(4)] + [fire_card(f"w{i}", f"Weak{i}", 4, 30, 2) for i in range(5)]


def test_weak_basic_is_not_filler_even_with_copies():
    c = dp.Cards(weak_pool() + FILLER, {"Fire"}, "beginner", "casual", {})
    assert not c.filler_ok("weak0") if "weak0" in c.by_name else "weak0" in c.weak
    assert c.filler_ok("mon0")


@settings(max_examples=12, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.sampled_from(["beginner", "intermediate", "advanced"]), st.sampled_from(["casual", "mid", "strong"]), st.integers(0, 3))
def test_weak_basics_are_capped(level, power, seed):
    for c in propose(weak_pool(), level=level, power=power, seed=seed)["candidates"]:
        if sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Pokémon") > dp.POKEMON_MAX:
            continue                # 12.35 N2: the last-resort fill may pass the caps when short Trainers would push energy above 16
        by = {}
        for e in c["entries"]:
            if e["name"].startswith("Weak"):
                by[e["name"]] = by.get(e["name"], 0) + e["quantity"]
        assert all(q <= pm.WEAK_PER_NAME for q in by.values()), by
        assert sum(by.values()) <= pm.WEAK_MAX, by
        assert not by or any(w.startswith("Weak Basics only for opening odds") for w in c["why"])


# ---- G1 repair keeps energy, then trims lines ---------------------------------------------------------------------------
@pytest.mark.parametrize("level", ["intermediate", "advanced"])
def test_repaired_deck_keeps_energy_at_16(level):
    pool = line_pool()
    for c in odds_propose(pool, level)["candidates"]:
        mons = sum(e["quantity"] for e in c["entries"] if is_pokemon(e))
        special = sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Energy")
        if mons > dp.POKEMON_MAX:
            assert special + sum(c["deck"]["energy"].values()) >= 16 - 1, c["deck"]["name"]


@pytest.mark.parametrize("level", ["intermediate", "advanced"])
def test_trimmed_lines_stay_complete_and_the_gate_is_met_when_the_pool_allows(level):
    pool = line_pool()
    for c in odds_propose(pool, level)["candidates"]:
        check_lines(c, pool + FILLER, level, "strong")
        assert c["report"]["playtest"]["p_basic_opening"] >= dp.BASIC_GATE or any(w.startswith("Basic opening") for w in c["why"])


def test_trim_is_deterministic():
    pool = line_pool()
    a = odds_propose(pool, "advanced", seed=1)["candidates"]
    b = odds_propose(pool, "advanced", seed=1)["candidates"]
    assert [x["entries"] for x in a] == [x["entries"] for x in b]
