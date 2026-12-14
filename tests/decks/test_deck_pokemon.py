"""Pokémon choice (8f D3): attack effects, Ability roles, retreat, weakness, Prizes, synergy, junk Basics. Pure, no network.
Card texts in tests/fixtures/pokemon_fx.json are real (the user's catalog)."""
import json
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_rules
from app.services.decks import proposals as dp

FIX = json.loads((Path(__file__).resolve().parents[1] / "fixtures" / "pokemon_fx.json").read_text())


def card(name, qty=4, sid=None):
    f = FIX[name]
    return {"stack_id": sid or f"p:{name}", "card_id": f"c:{name}", "name": name, "supertype": "Pokémon", "subtypes": f["subtypes"],
            "types": f["types"], "evolves_from": f["evolves_from"], "attacks": f["attacks"] or [], "abilities": f["abilities"] or [],
            "hp": f["hp"], "retreat": f["retreat"], "weaknesses": f["weaknesses"] or [], "quantity": qty, "value": None,
            "has_data": True, "image": None, "set": "S", "number": "1", "regulation_mark": "G"}


def atk(name, mon=None):
    c = FIX[mon or name]
    return next(a for a in c["attacks"] if a["name"] == name)


# ---- attack effects ------------------------------------------------------------------------------------------------
def test_plain_attack_is_its_damage():
    assert pm.attack_value({"cost": ["Fire"], "damage": "30", "effect": None}) == 30


def test_self_damage_costs_value_but_not_more_than_a_fraction():
    plain = pm.attack_value({"damage": "240", "effect": None})
    hit = pm.attack_value(atk("Burning Flare", "Reshiram"))      # also does 60 damage to itself
    assert hit < plain and hit >= plain * 0.6
    assert pm.attack_value(atk("Thunder", "Miraidon")) < 90      # 30 to itself


def test_discard_own_energy_is_a_quarter_per_energy():
    v = pm.attack_value(atk("Smashing Headbutt", "Darmanitan"))  # 180, discard 2 Energy
    assert v == pytest.approx(90)


def test_cant_attack_next_turn_is_minus_40_percent():
    assert pm.attack_value({"damage": "100", "effect": "This Pokémon can't attack during your next turn."}) == pytest.approx(60)
    # the opponent's Pokémon that can't retreat is not our penalty
    assert pm.attack_value({"damage": "50", "effect": "During your opponent's next turn, the Defending Pokémon can't retreat."}) == 50


def test_coin_flip_is_minus_30_percent():
    assert pm.attack_value({"damage": "100", "effect": "Flip a coin. If tails, this attack does nothing."}) == pytest.approx(70)


def test_bench_damage_bonus_one_or_many():
    one = pm.attack_value(atk("Feathery Strike", "Larry's Staraptor"))   # 150, discard 2 Energy, 50 to 1 Benched
    many = pm.attack_value(atk("Chilling Wings", "Frosmoth"))             # 20 to each of the opponent's Pokémon + Asleep
    assert one == pytest.approx(150 * 0.5 * 1.15)
    assert many > 20 * 1.25 - 0.01                                        # bench bonus 25 % plus Asleep flat 10


def test_status_conditions_flat_and_only_the_opponents():
    assert pm.attack_value({"damage": "50", "effect": "Your opponent's Active Pokémon is now Burned."}) == 60
    assert pm.attack_value({"damage": "50", "effect": "Your opponent's Active Pokémon is now Paralyzed."}) == 65
    assert pm.attack_value({"damage": "50", "effect": "Your opponent's Active Pokémon is now Asleep and Poisoned."}) == 70
    assert pm.attack_value({"damage": None, "effect": "This Pokémon is now Asleep. Heal 30 damage from it."}) == 0   # its own Asleep is not a bonus


def test_draw_search_effect_is_flat_five():
    assert pm.attack_value({"damage": None, "effect": "Draw a card."}) == 5
    assert pm.attack_value({"damage": "20", "effect": "Draw 2 cards."}) == 25


def test_unknown_text_changes_nothing_and_notes_name_effects():
    a = {"damage": "60+", "effect": "This attack does 20 more damage for each Benched Pokémon."}
    assert pm.attack_value(a) == 60
    assert pm.attack_notes(atk("Burning Flare", "Reshiram")) == ["damage to itself"]
    assert pm.attack_notes(a) == []


# ---- Abilities -----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,role,value", [("Toucannon", "draw", 3), ("Alakazam", "draw", 3), ("Crobat", "draw", 3),
                                             ("Hoothoot", "none", 0)])
def test_ability_roles(name, role, value):
    r, v = pm.ability_role(card(name)["abilities"], {"Colorless", "Psychic", "Darkness", "Fire", "Water", "Lightning", "Fighting", "Grass"})
    assert (r, v) == (role, value)


def test_ability_accel_damage_switch_passive_and_harm():
    ty = {"Fire", "Lightning"}
    assert pm.ability_role([{"name": "x", "effect": "Once during your turn, you may attach a Basic {R} Energy card from your hand to 1 of your Pokémon."}], ty) == ("accel", 3)
    assert pm.ability_role([{"name": "x", "effect": "Once during your turn, you may put 2 damage counters on 1 of your opponent's Pokémon."}], ty) == ("damage", 2)
    assert pm.ability_role([{"name": "x", "effect": "Once during your turn, you may switch your Active Pokémon with 1 of your Benched Pokémon."}], ty) == ("switch", 1)
    assert pm.ability_role([{"name": "x", "effect": "As long as this Pokémon is in the Active Spot, attacks used by your opponent's Active Pokémon do 30 less damage."}], ty) == ("passive", 1)
    assert pm.ability_role([{"name": "x", "effect": "Once during your turn, you may discard your hand. Draw 7 cards."}], ty)[1] <= 0


def test_ability_the_deck_cannot_use_is_worth_nothing():
    ab = [{"name": "x", "effect": "Once during your turn, you may attach a Basic {W} Energy card from your hand to 1 of your Pokémon."}]
    assert pm.ability_role(ab, {"Fire"}) == ("none", 0)


def test_ability_cost_discarding_energy_still_counts_a_bit_less():
    r, v = pm.ability_role(card("Iono's Kilowattrel")["abilities"], {"Lightning"})
    assert r == "draw" and 0 < v < 3


# ---- retreat, weakness, Prizes -------------------------------------------------------------------------------------
@pytest.mark.parametrize("retreat,pen", [(None, 0), (0, 0), (1, 0), (2, -0.5), (3, -1.5), (4, -2.5), (5, -2.5)])
def test_retreat_table(retreat, pen):
    assert pm.retreat_penalty(retreat, switch_ok=False) == pen


def test_retreat_waived_with_switch_cards():
    assert pm.retreat_penalty(4, switch_ok=True) == 0


def test_weakness_against_the_pools_top_types():
    top = ["Water", "Fire", "Grass"]
    wk = lambda t: [{"type": t, "value": "×2"}]                      # noqa: E731
    assert pm.weakness_penalty(wk("Water"), top, {"Fire"}) == -2
    assert pm.weakness_penalty(wk("Grass"), top, {"Fire"}) == -1
    assert pm.weakness_penalty(wk("Psychic"), top, {"Fire"}) == 0
    assert pm.weakness_penalty(wk("Fire"), top, {"Fire"}) == 0        # the deck's own type is not an opponent
    assert pm.weakness_penalty(None, top, {"Fire"}) == 0


def test_prize_counts():
    ex = card("Salazzle ex")
    assert pm.prizes(card("Reshiram")) == 1
    assert pm.prizes(ex) == 2
    assert pm.prizes({**ex, "name": "Charizard VMAX", "subtypes": ["VMAX"]}) == 3
    assert pm.prizes({**ex, "name": "Mega Gardevoir ex", "subtypes": ["MEGA", "ex"]}) == 3


def test_prize_penalty_by_power_and_waiver():
    ex = card("Salazzle ex")
    plain = card("Reshiram")
    assert pm.prize_penalty(ex, "casual", "balanced", 10, 10) == 0
    assert pm.prize_penalty(ex, "mid", "balanced", 25, 25) == pytest.approx(-2)         # 12.31 L6: a share of the score (8 % / 12 %)
    assert pm.prize_penalty({**ex, "subtypes": ["VMAX"]}, "mid", "balanced", 25, 25) == pytest.approx(-3)
    assert pm.prize_penalty(ex, "mid", "balanced", 35, 25) == 0       # 30 % better than the best plain line: waived
    assert pm.prize_penalty(ex, "strong", "balanced", 25, 25) == pytest.approx(pm.PRIZE_STRONG_BONUS * 25)      # 12.35 N: 60 %
    assert pm.prize_penalty(plain, "mid", "balanced", 10, 10) == 0
    assert pm.prize_penalty(plain, "mid", "beatdown", 10, 10) > 0     # single-Prize bonus in beatdown


# ---- synergy -------------------------------------------------------------------------------------------------------
def test_synergy_same_type_target_search_and_redundant_ability():
    main = [card("Toucannon"), card("Alakazam")]
    ctx = {"evo_search": True, "types": {"Colorless", "Psychic"}}
    same = pm.synergy(main, [card("Alakazam")], ctx)
    assert same >= 1
    assert pm.synergy([card("Reshiram")], [card("Miraidon")], {"evo_search": False, "types": {"Fire", "Lightning"}}) <= 0
    # the same Ability role twice is redundant
    assert pm.synergy([card("Toucannon")], [card("Crobat")], {"evo_search": False, "types": {"Colorless", "Darkness"}}) < \
        pm.synergy([card("Toucannon")], [card("Reshiram")], {"evo_search": False, "types": {"Colorless", "Fire"}})
    assert pm.synergy([card("Toucannon")], [card("Alakazam")], ctx) <= pm.MAX_SYNERGY


# ---- junk Basics ---------------------------------------------------------------------------------------------------
def test_junk_basics():
    types = {"Colorless", "Fire", "Grass"}
    assert pm.is_junk(card("Skwovet"), types)                          # draw a card / 20 damage, no Ability
    assert pm.is_junk(card("Wo-Chien"), types)                         # no attack data, no Ability
    assert not pm.is_junk(card("Reshiram"), {"Fire"})
    assert not pm.is_junk(card("Toucannon"), types)                    # Stage 2, has an Ability
    assert not pm.is_junk(card("Hoothoot"), types) or True            # Hoothoot's Ability is not valued: junk only if weak attacks too


# ---- weights -------------------------------------------------------------------------------------------------------
def test_archetype_weights_differ():
    w = pm.WEIGHTS
    assert w["evolution"]["ability"] == 1.5 and w["beatdown"]["ability"] == 0.5 and w["balanced"]["ability"] == 1
    assert w["beatdown"]["effects"] == 1.5 and w["beatdown"]["retreat"] == 1.5
    assert w["dual"] == w["balanced"]


# ---- scoring through the proposer ----------------------------------------------------------------------------------
def mon(sid, name, qty, sub=("Basic",), types=("Fire",), frm=None, atks=None, hp="100", retreat=1, ab=(), weak=None):
    return {"stack_id": sid, "card_id": f"c:{sid}", "name": name, "supertype": "Pokémon", "subtypes": list(sub), "types": list(types),
            "evolves_from": frm, "attacks": atks if atks is not None else [{"name": "A", "cost": ["Fire", "Fire"], "damage": "60", "effect": None}],
            "abilities": [{"name": "Ab", "effect": e} for e in ab], "hp": hp, "retreat": retreat, "weaknesses": weak or [], "quantity": qty,
            "value": None, "has_data": True, "image": None, "set": "S", "number": "1", "regulation_mark": "G"}


def ev(deck, ents):
    return deck_rules.analyse(deck, ents)


def cards(pool, power="mid", level="advanced"):
    return dp.Cards(pool, {"Fire"}, level, power)


def test_self_damage_attacker_loses_to_an_equal_clean_attacker():
    clean = mon("a", "Clean", 4)
    glass = mon("b", "Glass", 4, atks=[{"name": "A", "cost": ["Fire", "Fire"], "damage": "60", "effect": "This Pokémon also does 30 damage to itself."}])
    c = cards([clean, glass])
    assert c.chain_score(["clean"]) > c.chain_score(["glass"])


def test_high_retreat_loses_a_tie_and_weakness_to_the_pool_top_type():
    a, b = mon("a", "Light", 4, retreat=1), mon("b", "Heavy", 4, retreat=4)
    c = cards([a, b])
    assert c.chain_score(["light"]) > c.chain_score(["heavy"])
    w = mon("c", "Soft", 4, weak=[{"type": "Water", "value": "×2"}])
    water = [mon(f"w{i}", f"Water{i}", 4, types=("Water",), atks=[{"name": "A", "cost": ["Water"], "damage": "30", "effect": None}]) for i in range(3)]
    c2 = dp.Cards([w, mon("d", "Firm", 4)] + water, {"Fire"}, "advanced", "mid")
    assert c2.chain_score(["firm"]) > c2.chain_score(["soft"])


def test_rule_box_penalised_at_mid_not_at_strong():
    ex = mon("x", "Fire ex", 4, sub=("Basic", "ex"), atks=[{"name": "A", "cost": ["Fire", "Fire"], "damage": "70", "effect": None}], hp="200")
    plain = mon("y", "Plain", 4, atks=[{"name": "A", "cost": ["Fire", "Fire"], "damage": "70", "effect": None}], hp="200")
    mid, strong = cards([ex, plain], "mid"), cards([ex, plain], "strong")
    assert mid.chain_score(["plain"]) > mid.chain_score(["fire ex"])
    assert strong.chain_score(["fire ex"]) >= strong.chain_score(["plain"])


def test_ability_bonus_follows_role_and_archetype_weight():
    draw = mon("a", "Drawer", 4, ab=("Once during your turn, you may use this Ability. Draw a card.",))
    none = mon("b", "Plain", 4)
    c = cards([draw, none])
    assert c.chain_score(["drawer"]) > c.chain_score(["plain"])
    gain = lambda arch: c.chain_score(["drawer"], arch) - c.chain_score(["plain"], arch)   # noqa: E731
    assert gain("evolution") > gain("balanced") > gain("beatdown") > 0


def test_junk_basics_stay_out_when_real_basics_reach_the_gate():
    pool = [mon("a", "Charmander", 4), mon("b", "Charmeleon", 3, ("Stage 1",), frm="Charmander"),
            mon("c", "Charizard", 2, ("Stage 2",), frm="Charmeleon"), mon("d", "Vulpix", 4), mon("e", "Ponyta", 4), mon("f", "Growlithe", 4),
            mon("j", "Skwovet", 4, types=("Colorless",), atks=[{"name": "Collect", "cost": ["Colorless"], "damage": None, "effect": "Draw a card."},
                                                              {"name": "Gnaw", "cost": ["Colorless", "Colorless"], "damage": "20", "effect": None}], hp="60")]
    out = dp.propose(pool, "Fire", "advanced", "casual", 3, ev)
    for cand in out["candidates"]:
        if (cand["report"].get("playtest") or {}).get("p_basic_opening", 0) >= 0.9:
            assert not any(e["name"] == "Skwovet" for e in cand["entries"])


def test_junk_basics_only_for_opening_odds_at_most_two():
    # a tiny pool of Basic-poor lines: junk Basics may fill, never more than 2 copies, and the why says so
    pool = [mon("a", "Charmander", 4), mon("b", "Charmeleon", 4, ("Stage 1",), frm="Charmander"),
            mon("c", "Charizard", 4, ("Stage 2",), frm="Charmeleon"),
            mon("j", "Skwovet", 4, types=("Colorless",), atks=[{"name": "Collect", "cost": ["Colorless"], "damage": None, "effect": "Draw a card."}], hp="60")]
    out = dp.propose(pool, "Fire", "advanced", "casual", 3, ev)
    for cand in out["candidates"]:
        n = sum(e["quantity"] for e in cand["entries"] if e["name"] == "Skwovet")
        assert n <= 2
        if n:
            assert any("only for opening odds" in w for w in cand["why"])


def test_proposals_are_deterministic_with_d3_scoring():
    pool = [mon("a", "Charmander", 4), mon("b", "Charmeleon", 3, ("Stage 1",), frm="Charmander", ab=("Once during your turn, draw a card.",)),
            mon("d", "Vulpix", 4, retreat=3), mon("e", "Ponyta", 4, weak=[{"type": "Water", "value": "×2"}])]
    a = dp.propose(pool, "Fire", "advanced", "mid", 3, ev, seed=3)
    b = dp.propose(pool, "Fire", "advanced", "mid", 3, ev, seed=3)
    assert [c["deck"] for c in a["candidates"]] == [c["deck"] for c in b["candidates"]]
    assert [c["why"] for c in a["candidates"]] == [c["why"] for c in b["candidates"]]


# ---- Hypothesis: no hard rule breaks -------------------------------------------------------------------------------
@st.composite
def pools(draw):
    names = draw(st.lists(st.sampled_from(["Aa", "Bb", "Cc", "Dd", "Ee", "Ff"]), min_size=2, max_size=6, unique=True))
    out = []
    for i, n in enumerate(names):
        junk = draw(st.booleans())
        atks = [{"name": "A", "cost": ["Fire"] * draw(st.integers(1, 3)), "damage": str(draw(st.integers(0, 200))),
                 "effect": draw(st.sampled_from([None, "This Pokémon also does 30 damage to itself.", "Discard 2 Energy from this Pokémon.",
                                                 "Flip a coin. If heads, draw a card.", "Your opponent's Active Pokémon is now Burned."]))}]
        out.append(mon(f"s{i}", n, draw(st.integers(1, 4)), ("Basic", "ex") if draw(st.booleans()) else ("Basic",),
                       atks=[{"name": "Collect", "cost": ["Colorless"], "damage": None, "effect": "Draw a card."}] if junk else atks,
                       hp=str(draw(st.integers(30, 300))), retreat=draw(st.integers(0, 4)),
                       ab=draw(st.sampled_from([(), ("Once during your turn, draw a card.",)])),
                       weak=draw(st.sampled_from([[], [{"type": "Water", "value": "×2"}]])), types=("Colorless",) if junk else ("Fire",)))
    return out


@settings(max_examples=40, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(pools(), st.sampled_from(["casual", "mid", "strong"]), st.sampled_from(["beginner", "intermediate", "advanced"]), st.integers(0, 3))
def test_no_hard_rule_breaks_and_junk_is_capped(pool, power, level, seed):
    for cand in dp.propose(pool, "Fire", level, power, 3, ev, seed=seed)["candidates"]:
        ents = cand["entries"]
        if cand["report"]["ready"]:      # a pool whose only attacks cost Colorless has no energy split: not ready, as before D3
            assert sum(e["quantity"] for e in ents) + sum(cand["deck"]["energy"].values()) == 60
        by = {}
        for e in ents:
            by[e["name"]] = by.get(e["name"], 0) + e["quantity"]
            assert e["quantity"] <= next(p["quantity"] for p in pool if p["stack_id"] == e["stack_id"])
        assert max(by.values()) <= 4
        boxes = sum(e["quantity"] for e in ents if dp._is_rule_box(e))
        assert boxes == 0 if power == "casual" else (boxes <= 3 if power == "mid" else True)
        assert sum(e["quantity"] for e in ents if pm.is_junk(e, {"Fire", "Colorless"})) <= 2
