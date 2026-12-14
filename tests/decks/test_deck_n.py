"""Proposer v4n (8f N, docs 12.35): plain Basics under 70 damage capped at 2, strong bonus 0.60. Pure, no network."""
from test_deck_lines import propose
from test_deck_m import big, cards

from app.services.decks import deck_pokemon as pm
from app.services.decks import proposals as dp


def test_constants():
    assert pm.PLAIN_MIN == 70 and pm.PRIZE_STRONG_BONUS == 0.60
    assert dp.SHORT_P_MAX == 26 and dp.REPAIR_MAX_P == 22 and dp.POKEMON_MAX == 20      # a Pokémon cap would push energy over 16 (12.35)


def test_sixty_and_sixty_five_damage_basics_are_capped_at_two():
    c = cards([big("a", "Shay", 4, 60), big("b", "Pin", 4, 65), big("c", "Real", 4, 70)] + [big(f"p{i}", f"P{i}", 4, 90) for i in range(4)])
    assert c.plain_cap("shay") == 2 and c.plain_cap("pin") == 2 and c.plain_cap("real") == 4


def test_a_seventy_damage_basic_is_solid():
    c = cards([big("a", "Real", 4, 70)] + [big(f"p{i}", f"P{i}", 4, 90) for i in range(4)])
    assert c.solid("real")


def test_strong_bonus_is_sixty_percent():
    ex = {"name": "A ex", "subtypes": ["Basic", "ex"]}
    assert pm.prize_penalty(ex, "strong", "balanced", 25, 25) == 25 * 0.60


def test_energy_never_above_sixteen_on_a_thin_trainer_pool():
    pool = [big(f"p{i}", f"P{i}", 4, 90 - i) for i in range(8)]
    for cd in propose(pool, "advanced", "strong", 3)["candidates"]:
        assert sum(cd["deck"]["energy"].values()) + sum(e["quantity"] for e in cd["entries"] if e["supertype"] == "Energy") <= dp.ENERGY_MAX + 4


def test_same_seed_same_deck():
    pool = [big(f"p{i}", f"P{i}", 4, 90) for i in range(8)]
    a, b = propose(pool, "advanced", "mid", 3), propose(pool, "advanced", "mid", 3)
    assert [c["entries"] for c in a["candidates"]] == [c["entries"] for c in b["candidates"]]


def test_weak_last_resort_goes_past_the_g4_caps():
    c = cards([big(f"w{i}", f"W{i}", 4, 60) for i in range(3)] + [big(f"r{i}", f"R{i}", 4, 90) for i in range(4)])      # 16 good copies: not a thin pool, the 60s are weak
    b = dp._Build("casual")
    assert dp._fill_weak(b, c, 12) == pm.WEAK_MAX
    b2 = dp._Build("casual")
    assert dp._fill_weak(b2, c, 12, last_resort=True) == 12


def test_energy_stays_within_the_short_trainer_tolerance_with_capped_basics():
    pool = [big(f"p{i}", f"P{i}", 4, 60) for i in range(8)]          # under PLAIN_MIN: capped at 2 copies, thin Trainers
    for level in ("beginner", "advanced"):
        for cd in propose(pool, level, "casual", 3)["candidates"]:
            assert sum(cd["deck"]["energy"].values()) + sum(e["quantity"] for e in cd["entries"] if e["supertype"] == "Energy") <= dp.ENERGY_MAX + 4      # 26 Pokémon at most and 10 live Trainers: the same tolerance as test_deck_l; before the fix this deck had 28
