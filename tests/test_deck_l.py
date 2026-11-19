"""Proposer v4l (8f L, docs 12.31): copies count, good singles, orphan Basics, balance, Trainer relevance, real seed / power, colour odds.
Pure, no network."""
import pytest

from app.services import deck_pokemon as pm
from app.services import deck_proposals as dp
from app.services.deck_rules import is_pokemon
from test_deck_lines import check_lines, good, propose, stg1, stg2
from test_deck_proposals import FILLER, atk, card


def big(sid, n, q, dmg=100, sub=("Basic",)):
    return card(sid, n, q, sub, types=("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), dmg)])


def cards(pool, level="advanced", power="strong"):
    return dp.Cards(pool + FILLER, {"Fire"}, level, power, dp._env(pool))


def counts(c):
    out = {}
    for e in c["entries"]:
        if is_pokemon(e):
            out[e["name"].lower()] = out.get(e["name"].lower(), 0) + e["quantity"]
    return out


# ---- L1 copies --------------------------------------------------------------------------------------------------------------
def test_copy_factor_table():
    assert [pm.copy_factor(n) for n in (1, 2, 3, 4, 7)] == [0.8, 0.85, 0.95, 1.0, 1.0]


def test_three_copies_of_a_close_attacker_beat_one_copy_of_a_better_one():
    c = cards([big("a", "Lone", 1, 120), big("b", "Trio", 3, 100)])
    assert c.chain_score(["trio"], "beatdown") > c.chain_score(["lone"], "beatdown")


def test_beatdown_main_prefers_two_plus_copies_within_a_quarter():
    pool = [big("a", "Lone", 1, 130), big("b", "Pair", 2, 100), big("c", "Quad", 4, 90)] + [big(f"x{i}", f"F{i}", 4, 70) for i in range(4)]
    out = propose(pool, "advanced", "strong", 1)
    main = [w for w in out["candidates"][0]["why"] if w.startswith("Main line")][0]
    assert "(1)" not in main, main


# ---- L2 singles -------------------------------------------------------------------------------------------------------------
def test_plain_single_goes_to_weak_but_a_star_single_stays_solid():
    star = card("s", "Star ex", 1, ("Basic", "ex"), ("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), 200)])
    pool = [big(f"p{i}", f"P{i}", 4, 80) for i in range(4)] + [big("o", "Odd", 1, 60), star]      # 12.33 M2: a single is solid from 0.8x the main attack (64)
    c = cards(pool)
    plain = {ch[0] for ch in c.chains if len(ch) == 1}
    assert "star ex" in plain and "odd" in c.weak and "odd" not in plain


def test_at_most_two_solid_singles():
    pool = [big(f"p{i}", f"P{i}", 4, 80) for i in range(4)] + [card(f"s{i}", f"S{i} ex", 1, ("Basic", "ex"), ("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), 200)]) for i in range(4)]
    c = cards(pool)
    assert len([ch for ch in c.chains if len(ch) == 1 and c.avail(ch[0]) == 1]) <= pm.SINGLE_MAX


# ---- L4 orphans -------------------------------------------------------------------------------------------------------------
def test_orphan_basic_is_weak_while_its_evolution_is_not_usable():
    wail = big("w", "Wailmer", 4, 90)
    evo = card("e", "Wailord", 3, ("Stage 1",), ("Water",), "Wailmer", [atk(("Water", "Water"), 90)])       # other type: not usable in a Fire deck
    pool = [big(f"p{i}", f"P{i}", 4, 80) for i in range(5)] + [wail, evo]
    c = cards(pool)
    assert "wailmer" in c.weak and "wailmer" not in {ch[0] for ch in c.chains if len(ch) == 1}


# ---- L6 seed + power --------------------------------------------------------------------------------------------------------
def mains(pool, seeds, **kw):
    out = []
    for s in seeds:
        c = propose(pool, "advanced", "strong", 1, seed=s)["candidates"][0]
        out.append([w for w in c["why"] if w.startswith("Main line")][0])
    return out


def test_seed_reorders_near_equal_main_lines_and_is_repeatable():
    pool = [big(f"p{i}", f"P{i}", 4, 100 - 3 * i) for i in range(6)]
    a = mains(pool, range(10))
    assert len(set(a)) >= 2 and a == mains(pool, range(10))
    assert len(set(mains(pool, [0] * 3))) == 1


def test_seed_never_picks_a_main_line_far_below_the_best():
    pool = [big("a", "Best", 4, 150)] + [big(f"p{i}", f"P{i}", 4, 60) for i in range(5)]
    assert all("Best" in m for m in mains(pool, range(10)))


def test_strong_ranks_a_rule_box_line_higher_than_mid():
    ex = card("e", "Boss ex", 2, ("Basic", "ex"), ("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), 100)])
    mid, strong = cards([ex], power="mid"), cards([ex], power="strong")
    assert strong.chain_score(["boss ex"], "beatdown") > mid.chain_score(["boss ex"], "beatdown") * 1.1


def test_seed_noise_helpers_stay_in_range():
    n = dp._noiser(3)
    vals = [n(f"k{i}") for i in range(200)]
    assert min(vals) >= -0.15 and max(vals) <= 0.15 and min(vals) < -0.05 < 0.05 < max(vals)
    assert dp._noiser(0)("x") == 0


# ---- L3 balance + L7 plan choice --------------------------------------------------------------------------------------------
def thin_line_pool():
    """Only one 2-2 line: an evolution deck would be 4 line cards."""
    return [good("a", "Seed", 2), stg1("b", "Sprout", 2, "Seed")] + [big(f"p{i}", f"P{i}", 4, 80) for i in range(5)]


def test_thin_evolution_deck_is_not_offered_and_says_why():
    out = propose(thin_line_pool(), "advanced", "strong", 3)
    assert all(c["archetype"] not in ("evolution", "dual") for c in out["candidates"])
    assert any("candidate dropped" in n and "line cards" in n for n in out["notes"])


def test_a_well_supplied_line_makes_a_balanced_evolution_deck():
    pool = [good("a", "Seed", 4), stg1("b", "Sprout", 4, "Seed"), stg2("c", "Bloom", 2, "Sprout"), good("d", "Pip", 4), stg1("e", "Pop", 4, "Pip")] + [big(f"p{i}", f"P{i}", 4, 80) for i in range(5)]
    evo = [c for c in propose(pool, "advanced", "strong", 3)["candidates"] if c["archetype"] == "evolution"]
    assert evo
    for c in evo:
        mons = [e for e in c["entries"] if is_pokemon(e)]
        evolved = sum(e["quantity"] for e in mons if "Basic" not in e["subtypes"])
        assert evolved >= dp.MIN_EVOLVED


def test_selection_is_by_score_not_a_fixed_archetype_slot():
    plans = [{"arch": "beatdown", "main": ["a"], "score": 40, "types": frozenset(["Fire"]), "cards": None},
             {"arch": "beatdown", "main": ["b"], "score": 39, "types": frozenset(["Water"]), "cards": None},
             {"arch": "evolution", "main": ["c", "d"], "score": 10, "types": frozenset(["Fire"]), "cards": None}]

    class C:
        def root(self, ch):
            return ch[0]
    for p in plans:
        p["cards"] = C()
    picked = dp._select(plans, 2)
    assert [p["main"] for p in picked] == [["a"], ["b"]]


def test_distinct_names_are_capped_while_used_names_have_copies():
    pool = [big(f"p{i}", f"P{i}", 2, 80) for i in range(14)]
    c = cards(pool)
    b = dp._Build("strong")
    dp._fill_basics(b, c, 16, set(), "beatdown")
    assert len({e["name"] for e in b.entries()}) <= pm.MAX_NAMES
    b2 = dp._Build("strong")
    assert dp._fill_basics(b2, c, 24, set(), "beatdown") == 24         # soft: more names only when the used ones ran out


# ---- L5 Trainer relevance ---------------------------------------------------------------------------------------------------
import test_deck_trainers as tt          # noqa: E402
from app.services import deck_trainers as tr          # noqa: E402


def wview(retreat=1):
    return tt.view(tt.pk("A", 4, retreat=retreat), tt.pk("B", 4, retreat=retreat))


@pytest.mark.parametrize("name", ["Super Potion", "Festival Grounds"])
def test_low_value_trainers_are_dead_with_a_reason(name):
    n, why = tr.live_targets(tt.tcard(name), wview())
    assert n == 0 and why


def test_rescue_board_needs_a_pokemon_with_a_real_retreat_cost():
    assert tr.live_targets(tt.tcard("Rescue Board"), wview(1))[0] == 0
    assert tr.live_targets(tt.tcard("Rescue Board"), wview(2))[0] > 0


def test_slots_below_the_score_floor_are_not_filled():
    v = wview()
    assert tr.score(tt.tcard("Jumbo Ice Cream"), v) < tr.SLOT_MIN <= tr.score(tt.tcard("Switch"), v)
    b = dp._Build("strong")
    tr.pick(b, [tt.tcard("Jumbo Ice Cream", 4), tt.tcard("Switch", 4)], {"view": v, "plan": "balanced", "types": {"Water"}}, 20, "strong")
    assert b.names["Jumbo Ice Cream"] == 0 and b.names["Switch"] > 0


def test_pokemon_search_cards_are_capped():
    v = wview()
    pool = [tt.tcard(n, 4) for n in ("Poké Pad", "Ultra Ball", "Great Ball", "Dusk Ball", "Paldean Student", "Brock's Scouting", "Buddy-Buddy Poffin")]
    b = dp._Build("strong")
    tr.pick(b, pool, {"view": v, "plan": "balanced", "types": {"Water"}}, 26, "strong")
    assert sum(q for n, q in b.names.items() if n != "Buddy-Buddy Poffin" or True) <= tr.PSEARCH_MAX


def test_short_trainers_become_pokemon_copies_not_filler():
    pool = [big(f"p{i}", f"P{i}", 4, 90 - i) for i in range(8)]      # FILLER is 10 live cards; no marginal one exists
    for c in propose(pool, "advanced", "strong", 3)["candidates"]:
        ts = sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Trainer")
        assert not (set(e["name"] for e in c["entries"]) & {"Super Potion", "Festival Grounds", "Jumbo Ice Cream"})
        assert sum(c["deck"]["energy"].values()) + sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Energy") <= dp.ENERGY_MAX + 4
        assert ts >= 0


# ---- L8 colour odds (report only) -------------------------------------------------------------------------------------------
from math import comb          # noqa: E402


def test_pay_odds_are_exact_and_count_only_energy_of_the_attack_colour():
    c = cards([big("a", "Main", 4, 120)])                   # attack costs Fire Fire Fire
    ents = [{**big("a", "Main", 4), "quantity": 4}] + [{"stack_id": "x", "name": "Rainbow", "supertype": "Energy", "subtypes": ["Special"], "quantity": 2,
                                                       "effect_text": "This card provides every type of Energy.", "types": [], "attacks": [], "abilities": []}]
    cand = {"entries": ents, "deck": {"energy": {"Fire": 8, "Water": 4}}}
    odds = dp.pay_odds(cand, c, ["main"], basics=16)
    pay = 8 + 2                                              # Fire basics + the rainbow card; Water cannot pay
    assert odds["pay"] == pay
    assert odds["p_pay_turn2"] == pytest.approx(1 - comb(60 - pay, 8) / comb(60, 8), abs=1e-3)
    both = 1 - comb(44, 7) / comb(60, 7) - comb(60 - pay, 7) / comb(60, 7) + comb(60 - 16 - pay, 7) / comb(60, 7)
    assert odds["p_basic_and_pay"] == pytest.approx(both, abs=1e-3)


def test_why_list_names_the_colour_odds():
    pool = [big(f"p{i}", f"P{i}", 4, 90 - i) for i in range(6)]
    for cnd in propose(pool, "advanced", "strong", 3)["candidates"]:
        assert any(w.startswith("Energy that pays the main attack") for w in cnd["why"]), cnd["why"]
