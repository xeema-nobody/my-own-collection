"""Proposer v4k (8f K, docs 12.29): plain Basics by value (60+ before 40-59), the repair and a low Basic + energy opening are named.
Pure, no network."""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_deck_f import line_pool, odds_propose
from test_deck_lines import check_lines, good, propose, stg1, stg2
from test_deck_proposals import FILLER, atk, card

from app.services.decks import deck_pokemon as pm
from app.services.decks import proposals as dp
from app.services.decks.deck_rules import is_pokemon


def solid(sid, n, q=4, dmg=70):
    return card(sid, n, q, types=("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), dmg)])


def weak(sid, n, q=4, dmg=45):
    """A 1-energy poke: its per-energy rate outranks a real 3-energy attack, which is the Cryogonal trap."""
    return card(sid, n, q, types=("Fire",), attacks=[atk(("Fire",), dmg)])


def lines():
    out = []
    for i in range(3):
        out += [good(f"l{i}", f"L{i}", 4), stg1(f"m{i}", f"L{i}b", 4, f"L{i}"), stg2(f"n{i}", f"L{i}c", 2, f"L{i}b")]
    return out


def pool_k(n_solid=8, n_weak=3):
    return lines() + [solid(f"s{i}", f"Solid{i}") for i in range(n_solid)] + [weak(f"w{i}", f"Weak{i}") for i in range(n_weak)]


def cards(pool, level="advanced", power="strong"):
    return dp.Cards(pool + FILLER, {"Fire"}, level, power, dp._env(pool))


def counts(c):
    out = {}
    for e in c["entries"]:
        if is_pokemon(e):
            out[e["name"].lower()] = out.get(e["name"].lower(), 0) + e["quantity"]
    return out


# ---- K1 the tier ---------------------------------------------------------------------------------------------------------
def test_real_attacker_minimum_is_a_parameter():
    e = weak("w", "W", 1, 45)
    assert pm.real_attacker(e, {"Fire"}, 3) and not pm.real_attacker(e, {"Fire"}, 3, pm.PLAIN_MIN)
    assert pm.real_attacker(solid("s", "S", 1), {"Fire"}, 3, pm.PLAIN_MIN)
    assert pm.PLAIN_MIN == 70


def test_forty_to_fifty_nine_is_weak_not_a_plain_chain():
    c = cards(pool_k())
    plain = {ch[0] for ch in c.chains if len(ch) == 1}
    assert {"weak0", "weak1", "weak2"} <= c.weak and not ({"weak0", "weak1", "weak2"} & plain)
    assert {f"solid{i}" for i in range(8)} <= plain and not ({f"solid{i}" for i in range(8)} & c.weak)


def test_one_copy_forty_five_is_still_usable_as_weak():
    c = cards(pool_k(n_weak=0) + [weak("w", "Lone", 1)])
    assert "lone" in c.weak and "lone" not in {ch[0] for ch in c.chains if len(ch) == 1}


def test_a_thin_pool_keeps_two_copy_basics_plain():
    pool = [weak("a", "A", 2), weak("b", "B", 3)]
    c = cards(pool)
    assert c.thin and {ch[0] for ch in c.chains if len(ch) == 1} >= {"a", "b"} and not c.weak


def test_fill_basics_takes_solid_before_weak_even_with_the_better_rate():
    c = cards(pool_k())
    assert c.chain_score(["weak0"]) > c.chain_score(["solid0"])            # the trap: rate says weak first
    b = dp._Build("strong")
    got = dp._fill_basics(b, c, 6, set(), "balanced")
    assert got == 6 and all(n.startswith("solid") for n in (e["name"].lower() for e in b.entries()))


def test_a_used_solid_still_beats_a_fresh_weak():
    c = cards(pool_k(n_solid=2))
    b = dp._Build("strong")
    dp._fill_plain(b, c, 8, {"solid0", "solid1"}, "balanced")
    assert {e["name"].lower() for e in b.entries()} == {"solid0", "solid1"}


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("level", ["intermediate", "advanced"])
def test_no_weak_copy_while_solid_basics_are_free(seed, level):
    pool = pool_k()
    for c in propose(pool, level, "strong", seed=seed)["candidates"]:
        assert not any(n.startswith("weak") for n in counts(c)), (seed, level, counts(c))
        check_lines(c, pool + FILLER, level, "strong")


def test_weak_fills_only_what_solid_cannot_and_within_the_caps():
    pool = lines() + [solid("s0", "Solid0", 2)] + [weak(f"w{i}", f"Weak{i}") for i in range(4)] + [good(f"p{i}", f"P{i}", 4) for i in range(2)]
    c = cards(pool)
    b = dp._Build("strong")
    dp._fill_plain(b, c, 12, set(), "balanced")
    n = counts({"entries": b.entries()})
    assert n.get("solid0") == 2
    w = {k: v for k, v in n.items() if k in c.weak}
    assert w and all(v <= pm.WEAK_PER_NAME for v in w.values()) and sum(w.values()) <= pm.WEAK_MAX


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(seed=st.integers(0, 50), n_solid=st.integers(0, 6), n_weak=st.integers(0, 4), dmg=st.integers(40, 59))
def test_weak_copies_never_pass_the_caps(seed, n_solid, n_weak, dmg):
    pool = lines() + [solid(f"s{i}", f"Solid{i}") for i in range(n_solid)] + [weak(f"w{i}", f"Weak{i}", 4, dmg) for i in range(n_weak)]
    for c in propose(pool, "advanced", "strong", seed=seed)["candidates"]:
        w = {k: v for k, v in counts(c).items() if k.startswith("weak")}
        assert all(v <= 4 for v in w.values())          # per-name cap by the 4-card rule; the odds-only cap is checked below
        check_lines(c, pool + FILLER, "advanced", "strong")


def test_same_seed_same_deck():
    pool = pool_k()
    a, b = propose(pool, "advanced", "strong", seed=3), propose(pool, "advanced", "strong", seed=3)
    assert [counts(c) for c in a["candidates"]] == [counts(c) for c in b["candidates"]]


# ---- K2 / K3 notes -------------------------------------------------------------------------------------------------------
def test_repair_note_text():
    assert dp.repair_note(22, 22, 16) == "Repaired for the Basic opening: 22 Pokémon, 22 Trainers, 16 energy"


@pytest.mark.parametrize("p,txt", [(0.7999, "Basic and energy in the opening 79%"), (0.778, "Basic and energy in the opening 77%"), (0.8, None), (0.9, None), (None, None)])
def test_basic_energy_note_rounds_down_and_hides_at_80(p, txt):
    assert dp.basic_energy_note(p) == txt


def test_repaired_deck_names_the_repair_and_an_unrepaired_one_does_not(monkeypatch):
    monkeypatch.setattr("app.services.decks.proposals.build.SHORT_P_MAX", 20)          # 12.31 L5 lets short Trainers become Pokémon copies, which hides the repair in this fixture
    monkeypatch.setattr("app.services.decks.proposals.build.BOUNDS", {"T": (20, 26)})
    cands = odds_propose(line_pool(), "advanced")["candidates"]
    flags = [(c.get("repaired"), any(w.startswith("Repaired for the Basic opening") for w in c["why"])) for c in cands]
    assert all(f == w for f, w in [(bool(r), n) for r, n in flags])
    assert any(r for r, _ in flags), "fixture should repair at least one deck"
