"""Trainer relevance (8f D1): requires / targets / live targets, sizing, anti-synergy, ranking, left_out. Pure, no network.
Card texts in tests/fixtures/trainers.json are real (the user's catalog); Professor's Research and Iono are hand-written."""
import json
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.services.decks import deck_rules
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp

FIX = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "trainers.json").read_text())


def tcard(name, qty=4, sid=None):
    f = FIX[name]
    return {"stack_id": sid or f"t:{name}", "card_id": f"c:{name}", "name": name, "supertype": "Trainer", "subtypes": f["subtypes"],
            "trainer_type": f["trainer_type"], "effect_text": f["effect_text"], "types": [], "evolves_from": None, "attacks": [],
            "abilities": [], "quantity": qty, "value": None, "has_data": True, "image": None, "set": "S", "number": "9"}


def pk(name, qty=4, sub=("Basic",), types=("Water",), frm=None, hp=60, ab=(), retreat=1):
    return {"stack_id": f"p:{name}", "card_id": f"c:{name}", "name": name, "supertype": "Pokémon", "subtypes": list(sub), "types": list(types),
            "evolves_from": frm, "attacks": [{"name": "A", "cost": [types[0]], "damage": "30", "effect": None}], "abilities": [{"name": a} for a in ab],
            "quantity": qty, "value": None, "has_data": True, "image": None, "set": "S", "number": "1", "hp": str(hp),
            "regulation_mark": "G", "trainer_type": None, "effect_text": None, "retreat": retreat}


def view(*mons, types=("Water",)):
    return tr.DeckView(list(mons), set(types))


def live(name, v):
    return tr.live_targets(tcard(name), v)[0]


def why_dead(name, v):
    n, why = tr.live_targets(tcard(name), v)
    return why if n == 0 else None


WATER = [pk("Squirtle", 4, hp=60), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle", hp=90), pk("Blastoise", 2, ("Stage 2",), frm="Wartortle", hp=170)]


# ---- golden: requires / targets --------------------------------------------------------------------------------------
def test_rusted_shield_dead_without_zamazenta_v():
    assert "Zamazenta V" in why_dead("Rusted Shield", view(*WATER))


def test_rusted_shield_takes_at_most_one_copy_with_one_zamazenta_v():
    v = view(*WATER, pk("Zamazenta V", 1, ("Basic", "V"), ("Fighting",)), types=("Water", "Fighting"))
    assert live("Rusted Shield", v) == 1
    assert tr.max_copies(tcard("Rusted Shield"), v) == 1
    v2 = view(*WATER, pk("Zamazenta V", 2, ("Basic", "V"), ("Fighting",)), types=("Water", "Fighting"))
    assert tr.max_copies(tcard("Rusted Shield"), v2) == 2


@pytest.mark.parametrize("name,mon", [("Rusted Sword", "Zacian V"), ("Light Ball", "Pikachu ex")])
def test_named_holder_tools(name, mon):
    assert why_dead(name, view(*WATER))
    assert live(name, view(*WATER, pk(mon, 1, ("Basic",)))) == 1


def test_subtype_holder_tools_need_that_exact_subtype():
    v_only = view(*WATER, pk("Charizard V", 1, ("Basic", "V")))
    assert live("Box of Disaster", v_only) == 1
    assert why_dead("Farewell Bell", v_only)                       # VMAX needs a VMAX, a V is not enough
    assert live("Farewell Bell", view(*WATER, pk("Charizard VMAX", 1, ("VMAX",), frm="Charizard V"))) == 1


def test_moon_and_sun_badge_needs_an_espeon_or_umbreon_v():
    assert why_dead("Moon & Sun Badge", view(*WATER, pk("Charizard V", 1, ("Basic", "V"))))
    assert live("Moon & Sun Badge", view(*WATER, pk("Umbreon V", 1, ("Basic", "V")))) == 1


def test_mega_signal_needs_a_mega_ex():
    assert "Mega" in why_dead("Mega Signal", view(*WATER, pk("Charizard ex", 2, ("Basic", "ex"))))
    assert live("Mega Signal", view(*WATER, pk("Mega Gardevoir ex", 2, ("Basic", "ex", "MEGA")))) == 2


def test_rare_candy_needs_a_stage_2_and_scales_with_it():
    assert why_dead("Rare Candy", view(pk("Squirtle"), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle")))
    assert tr.max_copies(tcard("Rare Candy"), view(*WATER)) >= 1


def test_evolution_search_needs_evolutions_and_arezu_skips_rule_box():
    basics = view(pk("Squirtle"), pk("Psyduck"))
    assert why_dead("Jacq", basics) and why_dead("Arezu", basics) and why_dead("Timer Ball", basics)
    ex_evo = view(pk("Squirtle"), pk("Charizard ex", 2, ("Stage 2", "ex"), frm="Charmeleon"))
    assert why_dead("Arezu", ex_evo)                               # "that don't have a Rule Box"
    assert live("Jacq", ex_evo) == 2


def test_energy_and_type_cards_need_the_type():
    fire = view(pk("Charmander", 4, types=("Fire",)), types=("Fire",))
    assert why_dead("Electric Generator", fire) and why_dead("Misty's Vitality", fire)
    assert live("Electric Generator", view(pk("Pikachu", 4, types=("Lightning",)), types=("Lightning",))) >= 1


def test_owner_cards_need_that_owners_pokemon():
    assert "Team Rocket" in why_dead("Team Rocket's Giovanni", view(*WATER))
    assert live("Team Rocket's Giovanni", view(pk("Team Rocket's Ekans", 4))) >= 1


def test_lost_zone_guess_and_state_cards():
    assert why_dead("Tyme", view(*WATER))                           # a guessing game
    assert live("Mela", view(pk("Charmander", 4, types=("Fire",)), types=("Fire",))) >= 1   # timing: allowed, ranked low


def test_generic_cards_are_always_live():
    for n in ("Ultra Ball", "Great Ball", "Poké Pad", "Dusk Ball", "Switch", "Night Stretcher", "Boss's Orders", "Professor's Research"):
        assert live(n, view(*WATER)) >= 1, n


# ---- sizing -----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("low_hp_basics,expected", [(0, 0), (2, 0), (3, 1), (4, 2), (6, 3), (9, 3)])
def test_poffin_copies_follow_basics_with_70_hp_or_less(low_hp_basics, expected):
    mons = [pk("Squirtle", 1, hp=90)] + ([pk("Weedle", low_hp_basics, hp=50)] if low_hp_basics else [])
    n = tr.max_copies(tcard("Buddy-Buddy Poffin"), view(*mons))
    assert n == expected


def test_poffin_ignores_basics_over_70_hp():
    assert why_dead("Buddy-Buddy Poffin", view(pk("Squirtle", 4, hp=80), pk("Psyduck", 4, hp=90)))


# ---- anti-synergy -----------------------------------------------------------------------------------------------------
def test_gravity_mountain_dead_with_stage_2_live_without():
    assert "Stage 2" in why_dead("Gravity Mountain", view(*WATER))
    assert live("Gravity Mountain", view(pk("Squirtle"), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle"))) >= 1


def test_nighttime_mine_and_watchtower_hurt_their_own_deck():
    assert why_dead("Nighttime Mine", view(pk("Terapagos ex", 2, ("Basic", "ex", "Tera"))))
    assert live("Nighttime Mine", view(*WATER)) >= 1
    assert why_dead("Team Rocket's Watchtower", view(pk("Dunsparce", 4, types=("Colorless",), ab=("Run Away Draw",))))
    assert live("Team Rocket's Watchtower", view(*WATER)) >= 1


# ---- ranking ----------------------------------------------------------------------------------------------------------
def test_unconditional_cards_outrank_coin_and_conditional_ones():
    v = view(*WATER)
    s = lambda n: tr.score(tcard(n), v)                                         # noqa: E731
    assert s("Boss's Orders") > s("Pokémon Catcher")
    assert s("Professor's Research") > s("Katy") and s("Professor's Research") > s("Roxanne") and s("Professor's Research") > s("Ilima")
    assert s("Ultra Ball") > s("Timer Ball")


def test_weak_supporters_are_not_admitted():
    for n in ("Katy", "Roxanne", "Ilima", "Crushing Hammer"):
        assert tr.weak_reason(tcard(n), view(*WATER)), n
    assert tr.weak_reason(tcard("Boss's Orders"), view(*WATER)) is None


def test_copies_owned_only_break_ties():
    v = view(*WATER)
    pool = [tcard("Ultra Ball", 1), tcard("Great Ball", 4), tcard("Switch", 4), tcard("Boss's Orders", 1)]
    b = dp._Build("strong")
    tr.pick(b, pool, {"view": v, "plan": "evolution", "types": {"Water"}}, 20, "strong")
    assert b.names["Ultra Ball"] >= 1                                          # 1 owned copy still beats 4 copies of a weaker card


# ---- pick: left_out, thin pool, determinism ---------------------------------------------------------------------------
def pick(pool, v, budget=22, plan="evolution"):
    b = dp._Build("strong")
    out = tr.pick(b, pool, {"view": v, "plan": plan, "types": set(v.types)}, budget, "strong")
    return b, out


def test_pick_never_takes_a_dead_card_and_explains_it():
    pool = [tcard(n) for n in ("Rusted Shield", "Mega Signal", "Gravity Mountain", "Ultra Ball", "Great Ball", "Switch", "Boss's Orders", "Professor's Research", "Katy")]
    b, out = pick(pool, view(*WATER))
    assert not set(b.names) & {"Rusted Shield", "Mega Signal", "Gravity Mountain", "Katy"}
    why = {x["name"]: x["reason"] for x in out["left_out"]}
    assert "Zamazenta V" in why["Rusted Shield"] and "Mega" in why["Mega Signal"] and "Stage 2" in why["Gravity Mountain"] and "Katy" in why


def test_thin_pool_gives_fewer_trainers_not_junk():
    pool = [tcard("Ultra Ball", 4), tcard("Boss's Orders", 2), tcard("Rusted Shield", 4), tcard("Katy", 3)]
    b, out = pick(pool, view(*WATER), budget=22)
    n = sum(b.qty.values())
    assert n < 22 and set(b.names) == {"Ultra Ball", "Boss's Orders"}


def test_pick_is_deterministic():
    pool = [tcard(n, 3) for n in FIX if FIX[n]["trainer_type"] != "Tool"]
    a = pick(pool, view(*WATER))
    c = pick(list(reversed(pool)), view(*WATER))
    assert dict(a[0].names) == dict(c[0].names) and a[1]["left_out"] == c[1]["left_out"]


# ---- propose: no live_targets = 0, differing lists, thin line ---------------------------------------------------------
def ev(deck, ents):
    return deck_rules.analyse(deck, ents)


ALL_TRAINERS = [tcard(n, 3) for n in FIX]


def trainers_of(c):
    return [e for e in c["entries"] if e["supertype"] == "Trainer"]


def assert_caps(c):
    """Supporter total and the distinct-card caps of the candidate's plan (12.11)."""
    plan = tr.PLANS[tr.plan_for(c["archetype"])]
    sup = [e for e in trainers_of(c) if tr.kind(e) == "Supporter"]
    assert sum(e["quantity"] for e in sup) <= plan["supporters"]
    for pen, cap in tr.SUPPORTER_CAPS.items():
        assert sum(1 for e in sup if pen in tr.parse(e).penalties) <= cap, pen
    assert sum(e["quantity"] for e in trainers_of(c) if tr.kind(e) == "Item") <= tr.ITEM_MAX


def assert_all_live(c):
    mons = [e for e in c["entries"] if e["supertype"] == "Pokémon"]
    v = tr.DeckView(mons, set(c["deck"]["energy"]) | {t for m in mons for t in m["types"]})
    for e in trainers_of(c):
        assert tr.live_targets(e, v)[0] >= 1, e["name"]


def water_pool():
    return [pk("Squirtle", 4), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle", hp=90), pk("Blastoise", 3, ("Stage 2",), frm="Wartortle", hp=170),
            pk("Horsea", 4, hp=50), pk("Seadra", 3, ("Stage 1",), frm="Horsea", hp=90), pk("Psyduck", 4, hp=60), pk("Finneon", 4, hp=50)]


def test_no_candidate_has_a_dead_trainer_and_all_carry_left_out():
    out = dp.propose(water_pool() + ALL_TRAINERS, "Water", "advanced", "strong", 3, ev)
    assert out["candidates"]
    for c in out["candidates"]:
        assert_all_live(c)
        names = {e["name"] for e in trainers_of(c)}
        assert not names & {"Rusted Shield", "Mega Signal", "Tyme", "Team Rocket's Giovanni"}
        if any(e.get("subtypes") and "Stage 2" in e["subtypes"] for e in c["entries"]):
            assert "Gravity Mountain" not in names
        assert any(x["name"] == "Rusted Shield" for x in c["left_out"])
        assert all(set(x) == {"name", "reason"} for x in c["left_out"])


def test_thin_pool_candidate_says_so():
    pool = water_pool() + [tcard("Ultra Ball", 4), tcard("Boss's Orders", 2), tcard("Rusted Shield", 4)]
    c = dp.propose(pool, "Water", "advanced", "strong", 1, ev)["candidates"][0]
    n = sum(e["quantity"] for e in trainers_of(c))
    assert n < 20 and any(f"Only {n} Trainers had a use" in w for w in c["why"])
    assert sum(e["quantity"] for e in c["entries"]) + sum(c["deck"]["energy"].values()) == 60


def test_propose_is_deterministic():
    pool = water_pool() + ALL_TRAINERS
    a = dp.propose(pool, "Water", "advanced", "strong", 3, ev)
    b = dp.propose(list(pool), "Water", "advanced", "strong", 3, ev)
    key = lambda o: [(c["deck"]["name"], sorted((e["name"], e["quantity"]) for e in c["entries"]), c["left_out"]) for c in o["candidates"]]   # noqa: E731
    assert key(a) == key(b)


# ---- property: every Trainer of any returned deck has a live target ---------------------------------------------------
MON_POOL = [pk("Squirtle", 4), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle", hp=90), pk("Blastoise", 2, ("Stage 2",), frm="Wartortle", hp=170),
            pk("Weedle", 4, hp=50, types=("Grass",)), pk("Zamazenta V", 2, ("Basic", "V"), ("Fighting",), hp=220),
            pk("Charizard ex", 2, ("Stage 2", "ex"), ("Fire",), frm="Charmeleon", hp=330), pk("Charmander", 4, types=("Fire",), hp=70),
            pk("Charmeleon", 3, ("Stage 1",), ("Fire",), frm="Charmander", hp=90), pk("Pikachu ex", 2, ("Basic", "ex"), ("Lightning",), hp=200),
            pk("Mega Gardevoir ex", 1, ("Basic", "ex", "MEGA"), ("Psychic",), hp=330), pk("Psyduck", 4, hp=60),
            pk("Team Rocket's Ekans", 4, types=("Darkness",), hp=50)]


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(mons=st.lists(st.sampled_from(range(len(MON_POOL))), min_size=3, max_size=len(MON_POOL), unique=True),
       trainers=st.lists(st.sampled_from(sorted(FIX)), min_size=4, max_size=len(FIX), unique=True),
       theme=st.sampled_from(["Water", "Fire", "Lightning", None]), power=st.sampled_from(["casual", "mid", "strong"]))
def test_property_every_trainer_has_a_live_target(mons, trainers, theme, power):
    pool = [MON_POOL[i] for i in mons] + [tcard(n, 3) for n in trainers]
    for c in dp.propose(pool, theme, "advanced", power, 3, ev)["candidates"]:
        assert_all_live(c)
        assert_caps(c)


# ---- trainer_rules.json -----------------------------------------------------------------------------------------------
def test_rules_file_loads_and_is_valid():
    rules = tr.load_rules()
    assert "Gravity Mountain" in rules and all(isinstance(v, dict) for k, v in rules.items() if not k.startswith("_"))


@pytest.mark.parametrize("bad", [
    {"X": {"effects": {"teleport": 3}}},                 # unknown role
    {"X": {"requires": ["moon_phase"]}},                 # unknown predicate
    {"X": {"penalties": ["sulking"]}},                   # unknown penalty
    {"X": {"colour": "red"}},                            # unknown field
    {"X": {"anti": [{"if": "stage2"}]}},                 # anti needs a reason
])
def test_rules_validation_rejects_unknown_names(bad):
    with pytest.raises(ValueError):
        tr.validate_rules(bad)


# ---- D2: Supporter caps, archetype plans, draw quality (12.11) -------------------------------------------------------
def custom(name, text, k="Supporter", qty=3):
    return {**tcard("Boss's Orders", qty, sid=f"t:{name}"), "name": name, "card_id": f"c:{name}", "effect_text": text, "trainer_type": k, "subtypes": [k]}


def count_kind(b, pool, k):
    return sum(b.names[e["name"]] for e in pool if e["name"] in b.names and tr.kind(e) == k)


@pytest.mark.parametrize("name", ["Kamado", "Kofu", "Youngster", "Surfer", "Shauntal"])
def test_discard_hand_and_coin_supporters_are_weak(name):
    assert tr.weak_reason(tcard(name), view(*WATER)), name


def test_supporter_total_follows_the_plan():
    pool = [custom(f"S{i}", "Draw 3 cards.") for i in range(14)]
    for arch, n in (("evolution", 10), ("beatdown", 8), ("balanced", 9)):
        b, _ = pick(pool, view(*WATER), plan=arch)
        assert count_kind(b, pool, "Supporter") == n == tr.PLANS[arch]["supporters"], arch


def test_supporter_distinct_caps():
    pool = ([custom(f"Sh{i}", "Shuffle your hand into your deck. Then, draw 7 cards.") for i in range(4)]
            + [custom(f"En{i}", "Draw 7 cards. Your turn ends.") for i in range(3)]
            + [custom(f"Co{i}", "You can use this card only if you have no Pokémon Tool in play. Draw 7 cards.") for i in range(3)])
    b, _ = pick(pool, view(*WATER))
    got = lambda pre: sum(1 for n in b.names if n.startswith(pre))                # noqa: E731
    assert got("Sh") <= 2 and got("En") <= 1 and got("Co") <= 1


def test_unconditional_draw_comes_before_penalised_draw():
    pool = [custom("Plain", "Draw 3 cards."), custom("Shuf", "Shuffle your hand into your deck. Then, draw 7 cards.")]
    b, _ = pick(pool, view(*WATER), budget=3)
    assert b.names["Plain"] == 3 and "Shuf" not in b.names


def test_plans_differ_and_respect_ceilings():
    pool = [tcard(n, 3) for n in FIX if tr.parse(tcard(n)).known]
    roles = {}
    for arch in ("evolution", "beatdown", "balanced"):
        b, out = pick(pool, view(*WATER), plan=arch)
        for slot, cap in tr.PLANS[arch].items():
            if slot in ("supporters", "sup_core"):
                continue
            assert out["roles"][slot] <= cap, (arch, slot)
        roles[arch] = dict(b.names)
    assert roles["evolution"] != roles["beatdown"] and roles["beatdown"] != roles["balanced"]


def test_items_copies_best_search_four_others_two():
    pool = [tcard(n, 4) for n in ("Ultra Ball", "Great Ball", "Poké Pad", "Dusk Ball", "Switch", "Night Stretcher")]
    b, _ = pick(pool, view(*WATER))
    four = [n for n in b.names if b.names[n] == 4]
    assert len(four) == 1 and four[0] in ("Ultra Ball", "Dusk Ball", "Poké Pad")          # the best search (ties by name)
    assert all(b.names[n] <= 2 for n in b.names if n != four[0])
    assert sum(b.names.values()) <= tr.ITEM_MAX


@pytest.mark.parametrize("name", ["Rescue Board", "Air Balloon"])
def test_retreat_tools_need_a_pokemon_with_retreat_two(name):
    low = view(pk("A", 4, retreat=1), pk("B", 4, retreat=0))
    none = view(pk("A", 4, retreat=None))
    two = view(pk("A", 4, retreat=1), pk("Heavy", 1, retreat=2), pk("Heavier", 1, retreat=3))
    assert live(name, low) == 0 and "retreat cost of 2" in why_dead(name, low)
    assert live(name, none) == 0
    assert live(name, two) == 2
    assert tr.max_copies(tcard(name), two) == 2
    assert tr.max_copies(tcard(name), view(pk("Heavy", 1, retreat=2))) == 1


def test_trainer_hints_when_a_staple_is_missing_and_not_when_owned():
    pool = [tcard("Ultra Ball", 4), tcard("Switch", 4), tcard("Professor's Research", 3)]
    _, out = pick(pool, view(*WATER))
    assert {"name": "Boss's Orders", "needs": "Boss's Orders", "role": "gust", "kind": "trainer", "copies": 0, "type": None} in out["hints"]
    _, out = pick(pool + [tcard("Boss's Orders", 3)], view(*WATER))
    assert not any(h["name"] == "Boss's Orders" for h in out["hints"])
    assert out["hints"] == pick(pool + [tcard("Boss's Orders", 3)], view(*WATER))[1]["hints"]


def test_propose_trainer_hints_merge_with_pokemon_hints():
    pool = water_pool() + [tcard("Ultra Ball", 4), tcard("Switch", 4)]
    out = dp.propose(pool, "Water", "advanced", "strong", 3, ev)
    kinds = [h.get("kind") for h in out["hints"]]
    assert "trainer" in kinds and len({h["name"] for h in out["hints"]}) == len(out["hints"])


def test_three_candidates_have_different_trainer_shapes_and_caps():
    out = dp.propose(water_pool() + ALL_TRAINERS, "Water", "advanced", "strong", 3, ev)
    sets = [frozenset((e["name"], e["quantity"]) for e in trainers_of(c)) for c in out["candidates"]]
    assert len(set(sets)) == len(sets)
    for c in out["candidates"]:
        assert_caps(c)


# ---- 12.17 E: dead Trainers the real pool still admitted -----------------------------------------------------------------
TERA = [pk("Terapagos", 2, ("Basic", "Tera"), ("Colorless",))]


def test_area_zero_needs_two_tera_pokemon():
    assert "Tera" in why_dead("Area Zero Underdepths", view(*WATER))
    assert why_dead("Area Zero Underdepths", view(*WATER, pk("Terapagos", 1, ("Basic", "Tera"))))     # one copy is not a plan
    assert live("Area Zero Underdepths", view(*WATER, *TERA)) == 2


def test_dawn_needs_stage_1_and_stage_2_in_the_deck():
    assert why_dead("Dawn", view(pk("Squirtle", 4)))
    assert why_dead("Dawn", view(pk("Squirtle", 4), pk("Wartortle", 3, ("Stage 1",), frm="Squirtle")))        # no Stage 2
    assert live("Dawn", view(*WATER)) > 0


@pytest.mark.parametrize("name", ["Dizzying Valley", "Haban Berry", "Sacred Charm"])
def test_opponent_only_or_status_only_cards_are_dead(name):
    assert why_dead(name, view(*WATER))


def test_search_no_rule_box_counts_only_matching_pokemon():
    v = view(*WATER, pk("Charizard ex", 2, ("Basic", "ex"), ("Water",)))
    assert live("Poké Pad", v) == sum(m["quantity"] for m in WATER)
    assert live("Paldean Student", v) == sum(m["quantity"] for m in WATER)

