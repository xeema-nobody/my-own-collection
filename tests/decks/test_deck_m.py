"""Proposer v4m (8f M, docs 12.33): prints that count, good singles, weak filler, gust spill, power, dual with real hitters. Pure, no network."""
import test_deck_trainers as tt
from test_deck_lines import propose, stg1
from test_deck_proposals import FILLER, atk, card, ev

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp
from app.services.decks.deck_rules import is_pokemon


def big(sid, n, q, dmg=100, sub=("Basic",), types=("Fire",)):
    return card(sid, n, q, sub, types=types, attacks=[atk((types[0], types[0], types[0]), dmg)])


def cards(pool, level="advanced", power="strong", types=("Fire",)):
    return dp.Cards(pool + FILLER, set(types), level, power, dp._env(pool))


def counts(c):
    out: dict = {}
    for e in c["entries"]:
        if is_pokemon(e):
            out[e["name"].lower()] = out.get(e["name"].lower(), 0) + e["quantity"]
    return out


# ---- M1 prints ---------------------------------------------------------------------------------------------------------------
def test_constants():
    assert pm.copy_factor(1) == 0.8 and pm.SINGLE_RATIO == 0.8 and pm.SINGLE_MAX == 3


def test_a_weak_print_does_not_count_as_a_copy():
    c = cards([big("a", "Chew", 1, 60), big("b", "Chew", 3, 25)] + [big(f"p{i}", f"P{i}", 4, 80) for i in range(4)])
    assert c.avail("chew") == 1


def test_a_print_at_the_cutoff_counts():
    c = cards([big("a", "Chew", 2, 100), big("b", "Chew", 2, 60)])
    assert c.avail("chew") == 4


def test_weak_print_only_enters_as_capped_weak_filler():
    pool = [big("a", "Chew", 1, 80), big("b", "Chew", 3, 30)] + [big(f"p{i}", f"P{i}", 4, 80) for i in range(5)]
    c = cards(pool)
    b = dp._Build("strong")
    dp._add_name(b, c, "chew", 4)
    assert b.names["Chew"] == 1                                    # the 30 print is skipped by default
    b2 = dp._Build("strong")
    dp._fill_weak(b2, c, 4)
    assert b2.names["Chew"] <= pm.WEAK_PER_NAME and b2.entries()[0]["stack_id"] == "b"


def test_roots_keep_all_prints():
    pool = [big("a", "Root", 2, 80), big("b", "Root", 2, 10), stg1("s", "Mid", 4, "Root")]
    assert cards(pool).avail("root") == 4


def test_no_decks_with_a_weak_print_beside_a_strong_one():
    pool = [big("a", "Chew", 1, 80), big("b", "Chew", 3, 30)] + [big(f"p{i}", f"P{i}", 4, 80) for i in range(6)]
    for c in propose(pool, "advanced", "strong", 3)["candidates"]:
        assert not any(e["stack_id"] == "b" and e["quantity"] > pm.WEAK_PER_NAME for e in c["entries"])


# ---- M2 singles --------------------------------------------------------------------------------------------------------------
def single_pool(dmg):
    return [big(f"p{i}", f"P{i}", 4, 100) for i in range(3)] + [big("s", "Solo", 1, dmg)]


def test_a_single_at_080_of_the_main_attack_is_kept():
    c = cards(single_pool(80))
    assert "solo" in {ch[0] for ch in c.chains if len(ch) == 1}


def test_a_single_at_070_is_not():
    c = cards(single_pool(70))
    assert "solo" not in {ch[0] for ch in c.chains if len(ch) == 1}


def test_at_most_three_singles():
    pool = [big(f"p{i}", f"P{i}", 4, 100) for i in range(3)] + [big(f"s{i}", f"S{i}", 1, 100) for i in range(6)]
    c = cards(pool)
    assert len([ch for ch in c.chains if len(ch) == 1 and c.avail(ch[0]) == 1]) <= pm.SINGLE_MAX


def test_singles_rank_by_value_not_last():
    pool = [big(f"p{i}", f"P{i}", 4, 90) for i in range(3)] + [big("s", "Solo", 1, 130)]
    c = cards(pool)
    b = dp._Build("strong")
    dp._fill_basics(b, c, 4, set(), "beatdown")
    assert b.names["Solo"] == 1


# ---- M3 weak filler ----------------------------------------------------------------------------------------------------------
def test_a_basic_under_sixty_is_never_a_plain_slot_at_three_copies():
    pool = [big(f"p{i}", f"P{i}", 4, 90) for i in range(6)] + [big("w", "Weak", 4, 50)]
    for c in propose(pool, "advanced", "strong", 3)["candidates"]:
        assert counts(c).get("weak", 0) <= pm.WEAK_PER_NAME


# ---- M4 gust ----------------------------------------------------------------------------------------------------------------
def wview():
    return tt.view(tt.pk("A", 4), tt.pk("B", 4))


def pick(pool, budget=26, plan="balanced"):
    b = dp._Build("strong")
    r = tr.pick(b, pool, {"view": wview(), "plan": plan, "types": {"Water"}}, budget, "strong")
    return b, r


def test_spill_respects_the_gust_ceiling():
    pool = [tt.tcard("Boss's Orders", 4), tt.tcard("Switch", 4)]
    b, _ = pick(pool, 26)
    assert b.names["Boss's Orders"] <= tr.PLANS["balanced"]["gust"]


def test_a_coin_flip_card_never_takes_a_spill_slot():
    b, r = pick([tt.tcard("Pokémon Catcher", 4), tt.tcard("Ultra Ball", 4)], 26)
    assert b.names["Pokémon Catcher"] <= tr.PLANS["balanced"]["gust"]
    assert b.names["Ultra Ball"] > 0


def test_catcher_only_without_boss_s_orders():
    b, r = pick([tt.tcard("Pokémon Catcher", 4), tt.tcard("Boss's Orders", 4)], 20)
    assert b.names["Pokémon Catcher"] == 0 and b.names["Boss's Orders"] > 0
    assert any(x["name"] == "Pokémon Catcher" and "Boss's Orders" in x["reason"] for x in r["left_out"])
    b2, _ = pick([tt.tcard("Pokémon Catcher", 4)], 20)
    assert b2.names["Pokémon Catcher"] > 0


# ---- M5 power ----------------------------------------------------------------------------------------------------------------
def test_mid_and_strong_differ_on_a_rule_box_pool():
    ex = [card(f"e{i}", f"Boss{i} ex", 2, ("Basic", "ex"), ("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), 110)]) for i in range(5)]
    plain = [big(f"p{i}", f"P{i}", 4, 100) for i in range(6)]
    mid = propose(ex + plain, "advanced", "mid", 1)["candidates"][0]
    strong = propose(ex + plain, "advanced", "strong", 1)["candidates"][0]
    box = lambda c: sum(e["quantity"] for e in c["entries"] if e["name"].endswith(" ex"))   # noqa: E731
    assert box(strong) > box(mid)


def test_casual_has_no_rule_box():
    ex = [card("e", "Boss ex", 2, ("Basic", "ex"), ("Fire",), attacks=[atk(("Fire", "Fire", "Fire"), 110)])]
    plain = [big(f"p{i}", f"P{i}", 4, 100) for i in range(6)]
    assert not any(e["name"].endswith(" ex") for e in propose(ex + plain, "advanced", "casual", 1)["candidates"][0]["entries"])


# ---- M6 dual -----------------------------------------------------------------------------------------------------------------
from test_deck_proposals import multi_pool  # noqa: E402


def duals(**kw):
    out = dp.propose(multi_pool(), None, "advanced", "casual", 7, ev)
    return out, [c for c in out["candidates"] if c["archetype"] == "dual"]


def test_dual_with_too_few_hard_hitters_is_not_offered_and_says_why(monkeypatch):
    out, duo = duals()                                               # multi_pool has 5 copies of 100+ damage per type pair
    assert not duo
    assert any("Two-type engine candidate dropped" in n and f"{pm.DUAL_DMG}+" in n for n in out["notes"])
    monkeypatch.setattr(pm, "DUAL_HARD", 0)
    assert duals()[1]


def test_hard_hitters_counts_copies_with_a_100_attack():
    pool = [big("a", "Hard", 3, 120), big("b", "Soft", 4, 60)]
    c = cards(pool)
    assert dp.hard_hitters({"entries": [{**e, "quantity": e["quantity"]} for e in pool]}, c) == 3


def test_same_seed_same_deck():
    pool = [big(f"p{i}", f"P{i}", 4, 100 - i) for i in range(7)]
    a, b = (propose(pool, "advanced", "strong", 2, seed=2)["candidates"] for _ in range(2))
    assert [counts(c) for c in a] == [counts(c) for c in b]
