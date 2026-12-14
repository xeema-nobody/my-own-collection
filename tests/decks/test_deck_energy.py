"""Special Energy + acceleration (8f D4, rules 12.15). Pure, no network. Energy texts: tests/fixtures/special_energy.json
(hand-written, see its _note); accel Trainer texts are real (tests/fixtures/trainers.json)."""
import json
from pathlib import Path

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from app.services.decks import deck_energy as de
from app.services.decks import deck_rules
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp

HERE = Path(__file__).resolve().parents[1] / "fixtures"
FX = json.loads((HERE / "special_energy.json").read_text())
TR = json.loads((HERE / "trainers.json").read_text())


def en(name, qty=2, sid=None):
    f = FX[name]
    return {"stack_id": sid or f"e:{name}", "card_id": f"c:{name}", "name": name, "supertype": "Energy", "subtypes": f["subtypes"],
            "types": f["types"], "effect_text": f["effect_text"], "evolves_from": None, "attacks": [], "abilities": [], "quantity": qty,
            "value": None, "has_data": True, "image": None, "set": "S", "number": "5"}


def mon(sid, name, qty, sub=("Basic",), types=("Fire",), frm=None, cost=("Fire",), damage="40"):
    return {"stack_id": sid, "card_id": f"c:{sid}", "name": name, "supertype": "Pokémon", "subtypes": list(sub), "types": list(types),
            "evolves_from": frm, "attacks": [{"name": "A", "cost": list(cost), "damage": damage, "effect": None}], "abilities": [],
            "quantity": qty, "value": None, "has_data": True, "image": None, "set": "S", "number": "1", "hp": "70", "retreat": 1}


def trainer(name, qty=4):
    f = TR[name]
    return {"stack_id": f"t:{name}", "card_id": f"c:{name}", "name": name, "supertype": "Trainer", "subtypes": f["subtypes"],
            "trainer_type": f["trainer_type"], "effect_text": f["effect_text"], "types": [], "evolves_from": None, "attacks": [],
            "abilities": [], "quantity": qty, "value": None, "has_data": True, "image": None, "set": "S", "number": "9"}


def view(*mons, types=("Fire",)):
    return tr.DeckView([{**m, "quantity": m.get("quantity", 4)} for m in mons], set(types))


def ev(deck, ents):
    return deck_rules.analyse(deck, ents)


# ---- reading ------------------------------------------------------------------------------------------------------
def test_parse_provides_units_rainbow_and_restriction():
    d = de.parse(en("Double Turbo Energy"))
    assert d.known and d.units == ("Colorless", "Colorless") and not d.rainbow and d.harm is None and d.restriction is None
    assert de.parse(en("Jet Energy")).units == ("Colorless",)
    p = de.parse(en("Prism Energy"))
    assert p.rainbow and p.restriction == "basic"
    assert de.parse(en("Legacy Energy")).rainbow
    assert de.parse(en("Growing Grass Energy")).units == ("Grass",)


def test_real_texts_word_types_owner_only_combo_and_beneficial_damage_counters():
    assert de.parse(en("Gift Energy")).units == ("Colorless",)
    assert de.parse(en("Wash Water Energy")).units == ("Water",)
    tr_ = de.parse(en("Team Rocket's Energy"))
    assert set(tr_.units) == {"Psychic", "Darkness"} and tr_.restriction == "owner:Team Rocket"
    ok, why = de.live(en("Team Rocket's Energy"), view(mon("a", "Cubone", 4, types=("Psychic",), cost=("Psychic",)), types=("Psychic",)))
    assert not ok and "Team Rocket" in why
    assert de.parse(en("Spiky Energy")).harm is None        # the damage counters go on the ATTACKER
    assert de.parse(en("Boomerang Energy")).units == ("Colorless",)


def test_type_falls_back_to_the_card_types_when_text_names_no_energy():
    e = {**en("Wash Water Energy"), "effect_text": "Heal 10 damage from the Pokémon this card is attached to."}
    assert de.parse(e).units == ("Water",)


def test_harmful_clause_and_no_text():
    assert de.parse(en("Burden Energy")).harm
    assert de.parse(en("Double Turbo Energy")).harm is None        # "20 less damage" is a cost the user accepts
    assert not de.parse(en("No Text Energy")).known
    ok, why = de.live(en("No Text Energy"), view(mon("a", "A", 4)))
    assert not ok and "no card text yet" in why


def test_override_replaces_any_field_and_rules_are_validated():
    e = en("Burden Energy")
    r = de.parse(e, {"Burden Energy": {"harm": None}})
    assert r.harm is None and r.units == ("Colorless", "Colorless")
    for bad in ({"X": {"nope": 1}}, {"X": {"provides": ["Plasma"]}}, {"X": {"restriction": "flying"}}):
        with pytest.raises(ValueError):
            de.validate_rules(bad)
    assert de.load_rules() is not None


# ---- dead / live -------------------------------------------------------------------------------------------------
def test_live_checks_types_restriction_harm_and_colorless_costs():
    fire = view(mon("a", "Charmander", 4))
    assert de.live(en("Wash Water Energy"), fire)[0] is False
    assert "Water" in de.live(en("Wash Water Energy"), fire)[1] and "Fire" in de.live(en("Wash Water Energy"), fire)[1]
    assert de.live(en("Double Turbo Energy"), fire)[0] is False                      # no Colorless cost in the deck
    assert de.live(en("Double Turbo Energy"), view(mon("b", "Rattata", 4, types=("Colorless",), cost=("Colorless", "Colorless"))))[0] is True
    assert de.live(en("Legacy Energy"), fire)[0] is True
    assert de.live(en("Burden Energy"), view(mon("b", "Rattata", 4, cost=("Colorless",))))[0] is False
    stage2 = view(mon("c", "Charizard", 3, ("Stage 2",), frm="Charmeleon"))
    ok, why = de.live(en("Prism Energy"), stage2)
    assert not ok and "Basic" in why


# ---- acceleration ------------------------------------------------------------------------------------------------
def test_accel_types_read_from_real_texts():
    assert de.accel_types(trainer("Electric Generator")) == {"Lightning"}
    assert de.accel_types(trainer("Misty's Vitality")) == {"Water"}
    assert de.accel_types(trainer("Mela")) == {"Fire"}
    assert de.accel_types({"effect_text": "Attach a Basic Energy card from your discard pile to 1 of your Pokémon."}) is None


def test_accel_floor_message_and_pass():
    gen = trainer("Electric Generator")
    why = de.accel_reason(gen, {"Lightning": 5, "Fire": 9})
    assert why == "needs 8 Basic Lightning energy, the deck has 5"
    assert de.accel_reason(gen, {"Lightning": 8}) is None
    assert de.accel_reason({"effect_text": "Attach a Basic Energy card from your discard pile."}, {}) is None   # any type


def test_accel_cut_one_per_card_max_two_never_below_ten():
    pool = [trainer("Electric Generator", 1), trainer("Misty's Vitality", 4)]
    v = view(mon("a", "Pika", 4, types=("Lightning",), cost=("Lightning",)), types=("Lightning",))
    assert de.accel_cut(pool, v, {"Lightning": 12}, "beatdown", 14) == 1        # Generator only: Misty's needs Water
    assert de.accel_cut(pool, v, {"Lightning": 12}, "beatdown", 10) == 0        # already at the minimum
    assert de.accel_cut(pool, v, {"Lightning": 5}, "beatdown", 14) == 0         # floor not met
    assert de.accel_cut([], v, {"Lightning": 12}, "beatdown", 14) == 0
    assert de.accel_cut([trainer("Electric Generator", 4)], v, {"Lightning": 12}, "beatdown", 14) == 2        # 4 copies: capped at 2
    assert de.accel_cut([trainer("Electric Generator", 4)], v, {"Lightning": 12}, "evolution", 14) == 1       # the plan has 1 accel slot


def test_pick_leaves_out_accel_without_floor():
    from app.services.decks.proposals import _Build
    v = view(mon("a", "Pika", 4, types=("Lightning",), cost=("Lightning",)), types=("Lightning",))
    b = _Build("casual")
    check = lambda e: de.accel_reason(e, {"Lightning": 5})                      # noqa: E731
    out = tr.pick(b, [trainer("Electric Generator")], {"view": v, "plan": "beatdown", "accel_check": check}, 8, "casual")
    assert "Electric Generator" not in b.names
    assert any(x["name"] == "Electric Generator" and "needs 8 Basic Lightning energy" in x["reason"] for x in out["left_out"])


# ---- sizing -------------------------------------------------------------------------------------------------------
def test_size_credit_floor_and_total():
    out = de.size({"Fire": 10, "Water": 4}, 10, {"Fire": 4}, {})
    assert out == {"Fire": 6, "Water": 4} and sum(out.values()) == 10
    out = de.size({"Fire": 8, "Water": 6}, 14, {}, {"Water": 8})
    assert out["Water"] >= 8 and out["Fire"] >= 4 and sum(out.values()) == 14
    out = de.size({"Fire": 12}, 12, {"Fire": 12}, {})
    assert sum(out.values()) == 12                                               # total is kept, credit never empties the deck's type


def test_credit_counts_each_provided_type_and_rainbow():
    sp = [{**en("Growing Grass Energy"), "quantity": 2}, {**en("Legacy Energy"), "quantity": 1}, {**en("Double Turbo Energy"), "quantity": 3}]
    assert de.credit(sp, {"Grass", "Fire"}) == {"Grass": 3, "Fire": 1}


# ---- proposals ------------------------------------------------------------------------------------------------------
BASE = [mon("a", "Charmander", 4), mon("b", "Charmeleon", 3, ("Stage 1",), frm="Charmander"), mon("c", "Charizard", 2, ("Stage 2",), frm="Charmeleon"),
        mon("d", "Vulpix", 4), mon("e", "Rattata", 4, types=("Colorless",), cost=("Colorless", "Colorless")),
        trainer("Electric Generator", 4)]
SPECIAL = [en("Double Turbo Energy", 4), en("Wash Water Energy", 2), en("Burden Energy", 2), en("Legacy Energy", 1), en("No Text Energy", 1)]


def run(pool, special=True, seed=0, level="advanced", power="casual", count=3):
    return dp.propose(pool, "Fire", level, power, count, ev, seed, special)


def test_special_energy_joins_with_limits_and_dead_ones_are_explained():
    out = run(BASE + SPECIAL)
    ceil = {"evolution": 4, "balanced": 6, "beatdown": 8}
    assert out["candidates"]
    for c in out["candidates"]:
        sp = [e for e in c["entries"] if e["supertype"] == "Energy"]
        names = {e["name"] for e in sp}
        assert not names & {"Wash Water Energy", "Burden Energy", "No Text Energy"}
        assert sum(e["quantity"] for e in sp) <= ceil.get(c["archetype"], 6)
        assert max((e["quantity"] for e in sp), default=0) <= 4
        assert sum(e["quantity"] for e in sp if "ACE SPEC" in e["subtypes"]) <= 1
        assert c["report"]["counts"]["total"] == 60 and not c["report"]["errors"], c["report"]["verdict"]
        reasons = {x["name"]: x["reason"] for x in c["left_out"]}
        assert "Wash Water Energy" in reasons and "Burden Energy" in reasons and "No Text Energy" in reasons
    assert any(e["name"] == "Double Turbo Energy" for c in out["candidates"] for e in c["entries"])


def test_flag_off_equals_a_pool_without_special_energy():
    a = run(BASE + SPECIAL, special=False)
    b = run(BASE)
    assert [c["deck"] for c in a["candidates"]] == [c["deck"] for c in b["candidates"]]
    assert not any(e["supertype"] == "Energy" for c in a["candidates"] for e in c["entries"])


def test_accel_left_out_without_its_type_and_deterministic():
    out = run(BASE + SPECIAL)
    for c in out["candidates"]:
        assert "Electric Generator" not in {e["name"] for e in c["entries"]}        # a Fire deck has no Lightning to accelerate
    again = run(BASE + SPECIAL)
    assert [c["deck"] for c in out["candidates"]] == [c["deck"] for c in again["candidates"]]
    assert [c["entries"] for c in out["candidates"]] == [c["entries"] for c in again["candidates"]]


def test_why_names_special_energy():
    c = run(BASE + SPECIAL)["candidates"][0]
    if any(e["supertype"] == "Energy" for e in c["entries"]):
        assert any("Special Energy" in w for w in c["why"])


@settings(max_examples=25, deadline=None, suppress_health_check=[HealthCheck.too_slow])
@given(st.lists(st.tuples(st.sampled_from([n for n in FX if not n.startswith("_")]), st.integers(1, 6)), max_size=8),
       st.sampled_from(["casual", "mid", "strong"]), st.integers(0, 3))
def test_property_special_energy_never_breaks_a_rule(picks, power, seed):
    special = [en(n, q, sid=f"e{i}") for i, (n, q) in enumerate(picks)]
    out = run(BASE + special, power=power, seed=seed)
    for c in out["candidates"]:
        ents = c["entries"]
        by_name: dict[str, int] = {}
        for e in ents:
            by_name[e["name"]] = by_name.get(e["name"], 0) + e["quantity"]
        assert all(q <= 4 for q in by_name.values())
        sp = [e for e in ents if e["supertype"] == "Energy"]
        assert sum(e["quantity"] for e in sp if "ACE SPEC" in e["subtypes"]) <= 1
        assert sum(e["quantity"] for e in sp) <= 8
        energy_total = sum(c["deck"]["energy"].values()) + sum(e["quantity"] for e in sp)
        assert energy_total >= 10
        if sum(e["quantity"] for e in ents if e["supertype"] != "Energy") >= 44:
            assert energy_total <= 16
        assert not [x for x in c["report"]["errors"]], c["report"]["errors"]
