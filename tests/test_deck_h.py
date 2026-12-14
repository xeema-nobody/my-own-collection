"""Proposer v4h (8f H, docs 12.23): Repel print 2, Prize search, own-Bench damage, "can't use", energy to hand, odds note.
Pure, no network."""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_deck_lines import good, propose
from test_deck_proposals import tnr

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp

REPEL1 = "Switch out your opponent's Active Pokémon to the Bench. (Your opponent chooses the new Active Pokémon.)"
REPEL2 = "Your opponent switches their Active Pokémon with 1 of their Benched Pokémon."
HEAVY = ("Look at your face-down Prize cards. You may reveal a Basic Pokémon you find there, put it into your hand, and put this Hisuian "
         "Heavy Ball in its place as a face-down Prize card. (If you don't reveal a Basic Pokémon, put this card in the discard pile.) "
         "Then, shuffle your face-down Prize cards.")
BENCH = "This attack also does 30 damage to each of your Benched Pokémon. (Don't apply Weakness and Resistance for Benched Pokémon.)"


def val(dmg, effect=None, cost=("Fire",)):
    return pm.attack_value({"cost": list(cost), "damage": str(dmg), "effect": effect})


# ---- H1 / H2 Trainers ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text", [REPEL1, REPEL2])
def test_both_repel_prints_are_low_value_disruption(text):
    fx = tr.parse(tnr("r", "Repel", 1, text, "Item")).fx
    assert fx == {"disruption": pytest.approx(0.5)}


def test_gust_and_real_disruption_unchanged():
    assert tr.parse(tnr("b", "Boss", 1, "Switch in 1 of your opponent's Benched Pokémon to the Active Spot.")).fx.get("gust")
    assert tr.parse(tnr("c", "Crush", 1, "Discard an Energy from 1 of your opponent's Pokémon.", "Item")).fx.get("disruption") == 3.0


def test_prize_search_is_weak():
    e = tnr("h", "Hisuian Heavy Ball", 2, HEAVY, "Item")
    r = tr.parse(e)
    assert "recover" not in r.fx and "prize" in r.penalties
    assert tr.weak_reason(e, tr.DeckView([good("m", "Mon", 4)], {"Fire"})) == "weak: depends on the Prize count"


@settings(max_examples=8, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.sampled_from(["beginner", "intermediate"]), st.integers(0, 3))
def test_no_deck_takes_a_weak_trainer_print(level, seed):
    pool = [good(f"b{i}", f"Mon{i}", 4) for i in range(6)] + [tnr("r1", "Repel", 1, REPEL2, "Item"), tnr("h", "Hisuian Heavy Ball", 2, HEAVY, "Item")]
    for c in propose(pool, level=level, seed=seed)["candidates"]:
        assert not any(e["name"] == "Hisuian Heavy Ball" for e in c["entries"])


# ---- H3 own-Bench damage ------------------------------------------------------------------------------------------------
def test_bench_damage_to_own_pokemon_costs_value():
    assert val(140, BENCH, ("Colorless",)) == pytest.approx(110)
    assert val(130, BENCH) == pytest.approx(100)
    assert val(20, BENCH) == pytest.approx(20 - min(30, 0.4 * 20))        # capped at 40 % of the damage


def test_bench_damage_is_noted_and_other_bench_text_is_not():
    assert "damages your own Bench" in pm.attack_notes({"damage": "140", "effect": BENCH})
    assert val(60, "This attack also does 30 damage to 1 of your opponent's Benched Pokémon.") == pytest.approx(60 * pm.BENCH_ONE)
    assert val(60, "This attack also does 30 damage to 1 of your Benched Pokémon.") == 60       # one optional target: not covered


# ---- H4 can't use -------------------------------------------------------------------------------------------------------
def test_cant_use_named_attack_is_070():
    assert val(130, "During your next turn, this Pokémon can't use Frosty Typhoon.") == pytest.approx(130 * pm.CANT_NAMED)


@pytest.mark.parametrize("text", ["During your next turn, this Pokémon can't use attacks.", "This Pokémon can't attack next turn."])
def test_cant_use_attacks_is_060(text):
    assert val(250, text) == pytest.approx(250 * pm.CANT_ATTACK)


def test_cant_use_does_not_touch_the_opponent_text():
    assert val(60, "During your opponent's next turn, the Defending Pokémon can't use attacks.") == 60


# ---- H5 energy back to hand ---------------------------------------------------------------------------------------------
def test_energy_put_back_into_hand_counts_like_discard():
    assert val(130, "Put 2 {R} Energy attached to this Pokémon into your hand.") == pytest.approx(130 * 0.5)
    assert val(120, "Put an Energy attached to this Pokémon into your hand.") == pytest.approx(120 * 0.75)
    assert val(160, "Put 2 Energy attached to this Pokémon into your hand.") == pytest.approx(160 * 0.5)
    assert val(0, "Put up to 2 basic Energy cards from your discard pile into your hand.") == 0


def test_plain_attacks_unchanged():
    assert val(100) == 100 and val(90, "Flip a coin. If heads, this attack does 30 more damage.") == pytest.approx(90 * pm.COIN)


# ---- H6 odds note -------------------------------------------------------------------------------------------------------
def test_odds_note_never_reads_90_below_the_gate():
    assert dp.odds_note(0.896) == "Basic opening 89% (target 90%): too few Basics for these lines"
    assert dp.odds_note(0.88) == "Basic opening 88% (target 90%): too few Basics for these lines"
    assert dp.odds_note(0.90) is None and dp.odds_note(None) is None
