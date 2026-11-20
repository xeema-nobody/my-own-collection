"""Line integrity (8f E, docs 12.17): an evolving Basic never comes alone, lines are sized from the evolution supply and complete,
every Trainer has a live target. Pure, no network."""
import copy

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.services import deck_proposals as dp
from app.services import deck_rules
from app.services import deck_trainers as tr
from app.services.deck_rules import is_pokemon, stage
from test_deck_proposals import FILLER, atk, card, ev, tnr


def qty(c, n):
    return sum(e["quantity"] for e in c["entries"] if e["name"] == n)


def good(sid, n, q, **kw):
    return card(sid, n, q, types=("Fire",), attacks=[atk(("Fire",), 70)], **kw)


def stg1(sid, n, q, frm, **kw):
    return card(sid, n, q, ("Stage 1",), ("Fire",), frm, [atk(("Fire", "Fire"), 90)], **kw)


def stg2(sid, n, q, frm):
    return card(sid, n, q, ("Stage 2",), ("Fire",), frm, [atk(("Fire", "Fire", "Fire"), 160)])


def propose(pool, level="advanced", power="casual", count=3, seed=0, theme="Fire"):
    return dp.propose(pool + FILLER, theme, level, power, count, ev, seed)


def check_lines(c, pool, level, power):
    """The 12.17 invariants of one candidate: no orphan root, Basic >= Stage 1 >= Stage 2, Stage 1 >= 2, Trainers live."""
    ents = [e for e in c["entries"] if is_pokemon(e)]
    by = {e["name"]: sum(x["quantity"] for x in ents if x["name"] == e["name"]) for e in ents}
    low = {n.lower(): n for n in by}
    pre = {e["name"]: (e.get("evolves_from") or "").lower() for e in ents}
    types = set(c["deck"]["name"].split(" · ")[0].split(" + "))
    cards = dp.Cards(pool, types, level, power, dp._env(pool))
    for e in ents:
        n = e["name"]
        if stage(e) and stage(e) >= 1:
            assert pre[n] in low, f"{n} without {pre[n]}"
            assert by[n] <= by[low[pre[n]]], f"{n} x{by[n]} above {pre[n]}"
            assert by[n] >= 2 or stage(e) == 2 and by[n] >= 1, f"{n} x{by[n]} too thin"
        elif cards.is_root(n.lower()):
            assert any(low.get(x) for x in cards.evolutions(n.lower())), f"orphan root {n}"
    view = tr.DeckView([{**e, "quantity": by[e["name"]]} for e in {e["name"]: e for e in ents}.values()], types)
    for e in c["entries"]:
        if e["supertype"] == "Trainer":
            assert tr.live_targets(e, view)[0] > 0, f"dead Trainer {e['name']}"


# ---- golden ---------------------------------------------------------------------------------------------------------
def test_basic_with_owned_stage1_and_stage2_comes_with_them():
    pool = [good("a", "Charmander", 4), stg1("b", "Charmeleon", 3, "Charmander"), stg2("c", "Charizard", 2, "Charmeleon"),
            tnr("rc", "Rare Candy", 2, "Choose 1 of your Basic Pokémon in play. If you have a Stage 2 card in your hand that evolves from that Pokémon, put that card onto the Basic Pokémon to evolve it, skipping the Stage 1.", "Item")]
    for c in propose(pool)["candidates"]:
        if qty(c, "Charmander"):
            assert (qty(c, "Charmander"), qty(c, "Charmeleon"), qty(c, "Charizard")) == (4, 3, 2)
            check_lines(c, pool + FILLER, "advanced", "casual")


def test_line_is_sized_from_the_evolution_supply():
    pool = [good("a", "Charcadet", 4), stg1("b", "Ceruledge", 2, "Charcadet")]
    c = propose(pool, count=1)["candidates"][0]
    assert (qty(c, "Charcadet"), qty(c, "Ceruledge")) == (3, 2)


def test_line_below_the_minimum_is_skipped_but_a_good_basic_may_stay_plain():
    pool = [good("a", "Pidove", 4), stg1("b", "Tranquill", 1, "Pidove"), stg2("c", "Unfezant", 1, "Tranquill")]
    for c in propose(pool, count=3)["candidates"]:
        assert not qty(c, "Tranquill") and not qty(c, "Unfezant")                 # 1 copy of a Stage 1 is not a line
        check_lines(c, pool + FILLER, "advanced", "casual")


def test_evolving_basic_with_a_weak_attack_and_no_usable_line_is_not_used():
    weak = card("w", "Noibat", 4, types=("Fire",), attacks=[atk(("Fire",), 10)])
    pool = [weak, good("g", "Vulpix", 4), stg1("n", "Noivern", 1, "Noibat")]
    for c in propose(pool)["candidates"]:
        assert not qty(c, "Noibat")


def test_other_type_evolution_is_unusable_so_the_basic_is_a_plain_attacker_or_out():
    pool = [good("o", "Onix", 4), card("s", "Steelix", 3, ("Stage 1",), ("Metal",), "Onix", [atk(("Metal",), 100)]), good("v", "Vulpix", 4)]
    for c in propose(pool)["candidates"]:
        assert not qty(c, "Steelix")


def test_fill_basics_never_adds_a_line_root():
    pool = [good("a", "Charcadet", 4), stg1("b", "Ceruledge", 3, "Charcadet"), good("v", "Vulpix", 4), good("p", "Ponyta", 4)] + FILLER
    c = dp.Cards(pool, {"Fire"}, "advanced", "casual", dp._env(pool))
    b = dp._Build("casual")
    dp._fill_basics(b, c, 8, set())
    assert not b.names["Charcadet"] and b.names["Vulpix"] + b.names["Ponyta"] > 0


def test_add_chain_is_all_or_nothing_under_a_limit():
    pool = [good("a", "Charmander", 4), stg1("b", "Charmeleon", 3, "Charmander"), stg2("c", "Charizard", 2, "Charmeleon")] + FILLER
    c = dp.Cards(pool, {"Fire"}, "advanced", "casual", dp._env(pool))
    chain = ["charmander", "charmeleon", "charizard"]
    b = dp._Build("casual")
    assert dp._add_chain(b, c, chain, 3) == 0 and b.count() == 0
    assert dp._add_chain(b, c, chain, 9) == 9


def test_add_chain_drops_a_line_the_rule_box_cap_would_cut():
    ex = lambda sid, n, q, sub, frm=None: {**card(sid, n, q, sub, ("Fire",), frm, [atk(("Fire",), 90)]), "subtypes": list(sub)}   # noqa: E731
    pool = [ex("a", "Pyro ex", 4, ("Basic", "ex")), ex("b", "Pyro Two ex", 3, ("Stage 1", "ex"), "Pyro ex")] + FILLER
    c = dp.Cards(pool, {"Fire"}, "advanced", "mid", dp._env(pool))
    b = dp._Build("mid")
    chain = [ch for ch in c.chains if len(ch) == 2][0]
    assert dp._add_chain(b, c, chain, 9) == 0 and b.count() == 0                  # 3-box cap: the whole line or nothing


def test_deterministic_same_seed_same_output():
    pool = [good("a", "Charmander", 4), stg1("b", "Charmeleon", 3, "Charmander"), stg2("c", "Charizard", 2, "Charmeleon"),
            good("d", "Vulpix", 4), good("e", "Ponyta", 4)]
    runs = [propose(pool, seed=3) for _ in range(2)]
    key = lambda o: [[(e["stack_id"], e["quantity"]) for e in c["entries"]] for c in o["candidates"]]   # noqa: E731
    assert key(runs[0]) == key(runs[1])


def test_thin_evolution_supply_gives_no_partial_line():
    pool = [good("a", "Charcadet", 4), stg1("b", "Ceruledge", 1, "Charcadet")]       # only a thin line: nothing valid to build
    out = propose(pool, count=3)
    assert all(qty(c, "Ceruledge") != 1 for c in out["candidates"])


# ---- property -------------------------------------------------------------------------------------------------------------
@st.composite
def pools(draw):
    lines = []
    for i in range(draw(st.integers(2, 6))):
        kind = draw(st.sampled_from(["basic", "two", "three"]))
        n = f"M{i}"
        lines.append(good(f"b{i}", n, draw(st.integers(1, 4))))
        if kind != "basic":
            lines.append(stg1(f"x{i}", n + "b", draw(st.integers(1, 4)), n))
        if kind == "three":
            lines.append(stg2(f"y{i}", n + "c", draw(st.integers(1, 3)), n + "b"))
    return lines


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(pools(), st.sampled_from([("beginner", "casual"), ("intermediate", "mid"), ("advanced", "strong")]), st.integers(0, 3))
def test_no_orphan_line_and_every_trainer_live(pool, lp, seed):
    level, power = lp
    full = pool + FILLER
    for c in dp.propose(full, "Fire", level, power, 3, ev, seed)["candidates"]:
        check_lines(c, full, level, power)
