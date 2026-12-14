"""Proposer v4j (8f J, docs 12.27): exact Basic opening odds, a repair skip frees its slots. Pure, no network."""
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from test_deck_f import line_pool, odds_propose
from test_deck_lines import check_lines
from test_deck_proposals import FILLER
from test_playtest import cards60

from app.services.decks import playtest as pt
from app.services.decks import proposals as dp
from app.services.decks.deck_rules import is_pokemon, stage


# ---- J1 exact odds ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("basics", [4, 8, 14, 15, 16, 20])
def test_basic_opening_is_exact_and_deterministic(basics):
    cards = cards60(basics=basics)
    n_basic = sum(c["kind"] == "basic" for c in cards)
    a, b = pt.stats(cards, 50, 1), pt.stats(cards, 50, 99)
    assert a["p_basic_opening"] == b["p_basic_opening"] == round(1 - pt.p_no_basic(60, n_basic), 4)


def test_basic_helper_matches_the_gate_numbers():
    assert round(pt.p_basic(60, 14), 3) == 0.861 and round(pt.p_basic(60, 15), 3) == 0.882 and pt.p_basic(60, 16) >= dp.BASIC_GATE
    assert pt.p_basic(60, 0) == 0


def test_other_fields_stay_simulated_and_consistent():
    s = pt.stats(cards60(), 300, 3)
    assert {"n", "seed", "mean_mulligans", "p_energy_turn2", "p_basic_and_energy_opening"} <= set(s)
    assert 0 <= s["p_basic_and_energy_opening"] <= s["p_basic_opening"]


# ---- J2 skip frees slots ------------------------------------------------------------------------------------------------
def _plan_cards(pool, level="advanced"):
    pool = pool + FILLER
    c = dp.Cards(pool, {"Fire"}, level, "strong", dp._env(pool))
    plan = max(dp._plans(c, "type", "Fire", frozenset(["Fire"]), dp._noiser(0)), key=lambda p: (p["arch"] == "evolution", p["score"]))
    return pool, c, plan


def _build(pool, c, plan, **kw):
    from app.services.decks.decks import _analyse
    return dp._build(plan, c, pool, 16, 17, kw.pop("extra", 5), _analyse, {"name": "x", "level": "advanced", "power": "strong", "theme": "Fire"},
                     set(), dp._noiser(0), repair=True, **kw)


def _roots(c, cand):
    return {c.root(ch) for ch in dp._lines_in(cand, c)}


def test_skip_does_not_bring_in_another_support_line():
    pool, c, plan = _plan_cards(line_pool())
    base = _build(pool, c, plan)
    lines = _roots(c, base)
    main = c.root(plan["main"])
    assert len(lines) >= 2
    drop = sorted(lines - {main})[0]
    alt = _build(pool, c, plan, skip=frozenset([drop]), only=frozenset(lines - {drop}))
    assert _roots(c, alt) == lines - {drop}                         # no replacement line
    mons = lambda x: sum(e["quantity"] for e in x["entries"] if is_pokemon(e))      # noqa: E731
    basics = lambda x: sum(e["quantity"] for e in x["entries"] if is_pokemon(e) and stage(e) == 0)       # noqa: E731
    assert mons(alt) == mons(base) and basics(alt) > basics(base)      # same Pokémon count, the freed slots are plain Basics
    check_lines(alt, pool, "advanced", "strong")


def test_only_none_keeps_the_old_behaviour():
    pool, c, plan = _plan_cards(line_pool())
    a = _build(pool, c, plan)
    b = _build(pool, c, plan, only=None)
    assert [(e["name"], e["quantity"]) for e in a["entries"]] == [(e["name"], e["quantity"]) for e in b["entries"]]


# ---- J3 note + repair result --------------------------------------------------------------------------------------------
def test_note_names_the_basic_count_and_rounds_down():
    assert dp.odds_note(0.8825, 15) == "Basic opening 88% (15 Basics in 60; 16 needed for 90%): too few Basics for these lines"
    assert dp.odds_note(0.861, 14) == "Basic opening 86% (14 Basics in 60; 16 needed for 90%): too few Basics for these lines"
    assert dp.odds_note(0.896) == "Basic opening 89% (target 90%): too few Basics for these lines"
    assert dp.odds_note(0.9008, 16) is None and dp.odds_note(None, 3) is None


@given(st.integers(0, 40))
@settings(max_examples=41, deadline=None)
def test_note_iff_exact_odds_below_gate(basics):
    p = round(pt.p_basic(60, basics), 4)
    assert (dp.odds_note(p, basics) is not None) == (p < dp.BASIC_GATE)


@pytest.mark.parametrize("level", ["intermediate", "advanced"])
def test_every_candidate_meets_the_gate_or_says_so(level):
    pool = line_pool()
    for c in odds_propose(pool, level)["candidates"]:
        p = c["report"]["playtest"]["p_basic_opening"]
        basics = sum(e["quantity"] for e in c["entries"] if is_pokemon(e) and stage(e) == 0)
        assert p == round(pt.p_basic(60, basics), 4)               # one exact number everywhere
        assert p >= dp.BASIC_GATE or any(w.startswith("Basic opening") for w in c["why"])
        check_lines(c, pool + FILLER, level, "strong")


def test_skipping_every_support_line_still_reaches_the_pokemon_target():
    pool, c, plan = _plan_cards(line_pool())
    alt = _build(pool, c, plan, only=frozenset(), extra=0)
    assert sum(e["quantity"] for e in alt["entries"] if is_pokemon(e)) >= 17          # p_want, not just the main line
