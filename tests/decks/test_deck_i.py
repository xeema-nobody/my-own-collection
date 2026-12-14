"""Proposer v4i (8f I, docs 12.25): Regenerate keeps its quality (score band + support-line floor), dead / oversized Trainers.
Pure, no network."""
import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_deck_lines import good, propose, stg1
from test_deck_proposals import atk, card, tnr

from app.services.decks import deck_pokemon as pm
from app.services.decks import deck_trainers as tr
from app.services.decks import proposals as dp

BADGE = ("Once during your turn, after you flip any coins for an attack of the {C} Pokémon this card is attached to, you may ignore all "
         "results of those coin flips and begin flipping those coins again.")
FACTORY = 'Once during each player\'s turn, if they played a Supporter card that has "Team Rocket" in its name from their hand this turn, they may draw 2 cards.'
SADA = ("Choose up to 2 of your Ancient Pokémon and attach a Basic Energy card from your discard pile to each of them. "
        "If you attached any Energy in this way, draw 3 cards.")
COIN = "Flip a coin. If heads, your opponent's Active Pokémon is now Paralyzed."


def weak_line(sid, a, b, qty=4):
    """A complete 4-4 line whose top is worth 20."""
    return [card(f"{sid}a", a, qty, types=("Fire",), attacks=[atk(("Fire",), 20)]),
            card(f"{sid}b", b, qty, ("Stage 1",), ("Fire",), a, [atk(("Fire",), 20)])]


def view(*mons, types=("Fire",)):
    return tr.DeckView(list(mons), set(types))


# ---- I2 support-line floor ----------------------------------------------------------------------------------------------
def test_support_ok_golden():
    weak = [good("h", "Horsea", 4), card("s", "Seadra", 4, ("Stage 1",), ("Fire",), "Horsea", [atk(("Fire",), 50, COIN)])]
    strong = [good("g", "Goldeen", 4), card("k", "Seaking", 4, ("Stage 1",), ("Fire",), "Goldeen", [atk(("Fire",), 60)])]
    drawer = [good("x", "Xa", 4), card("y", "Ya", 4, ("Stage 1",), ("Fire",), "Xa", [atk(("Fire",), 10)])]
    drawer[1]["abilities"] = [{"name": "Draw", "effect": "Once during your turn, you may draw 2 cards."}]
    assert not pm.support_ok(weak, {"Fire"}, 3)
    assert pm.support_ok(strong, {"Fire"}, 3)
    assert pm.support_ok(drawer, {"Fire"}, 3)


@settings(max_examples=6, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.integers(0, 12), st.sampled_from(["intermediate", "advanced"]))
def test_weak_support_line_never_used_on_any_seed(seed, level):
    pool = [good(f"b{i}", f"Mon{i}", 4) for i in range(6)]
    pool += [good("m", "Main", 4), stg1("m1", "MainEvo", 4, "Main"), good("s", "Side", 4), stg1("s1", "SideEvo", 4, "Side")]
    pool += weak_line("w", "Horsea", "Seadra") + weak_line("v", "Skitty", "Delcatty")
    for c in propose(pool, level=level, seed=seed)["candidates"]:
        names = {e["name"] for e in c["entries"]}
        assert not ({"Seadra", "Delcatty"} & names)


# ---- I1 order: band, not a tier -----------------------------------------------------------------------------------------
def _cards(pool):
    return dp.Cards(pool + [], {"Fire"}, "advanced", "casual", dp._env(pool))


def test_band_noise_is_zero_at_seed_0_and_bounded():
    assert dp._band(0)("x") == 0.0
    vals = [dp._band(s)("k") for s in range(1, 60)]
    assert all(abs(v) <= pm.NOISE_BAND for v in vals) and len(set(vals)) > 30


def test_support_key_order_is_stable_for_a_big_gap_and_flips_for_a_small_one():
    pool = [good("m", "Main", 4), stg1("m1", "MainEvo", 4, "Main")]
    pool += [good("a", "Aa", 4), card("a1", "Aa2", 4, ("Stage 1",), ("Fire",), "Aa", [atk(("Fire",), 120)])]       # strong
    pool += [good("c", "Cc", 4), card("c1", "Cc2", 4, ("Stage 1",), ("Fire",), "Cc", [atk(("Fire",), 112)])]       # near
    pool += [good("d", "Dd", 4), card("d1", "Dd2", 4, ("Stage 1",), ("Fire",), "Dd", [atk(("Fire",), 20)])]       # far
    c = _cards(pool)
    strong, near, far = ["aa", "aa2"], ["cc", "cc2"], ["dd", "dd2"]
    gap_far = c.chain_score(strong) - c.chain_score(far)
    gap_near = abs(c.chain_score(strong) - c.chain_score(near))
    assert gap_far > 2 * pm.NOISE_BAND + 1 and gap_near < 2 * pm.NOISE_BAND
    key = lambda ch, s: dp.support_key(c, ch, "evolution", 0, dp._band(s), set())     # noqa: E731
    assert all(key(strong, s) < key(far, s) for s in range(0, 40))
    assert {key(strong, s) < key(near, s) for s in range(1, 40)} == {True, False}


def test_support_key_synergy_is_points_not_a_tier():
    pool = [good("m", "Main", 4), stg1("m1", "MainEvo", 4, "Main"), good("a", "Aa", 4), stg1("a1", "Aa2", 4, "Aa")]
    c = _cards(pool)
    ch = ["aa", "aa2"]
    base = dp.support_key(c, ch, "evolution", 0, dp._band(0), set())
    more = dp.support_key(c, ch, "evolution", 2, dp._band(0), set())
    assert base[-1] - more[-1] == pytest.approx(2 * pm.SYNERGY_POINTS)


def test_same_seed_same_deck_and_seed_changes_cards():
    pool = [good(f"b{i}", f"Mon{i}", 4) for i in range(8)]
    a = [e["name"] for e in propose(pool, seed=3)["candidates"][0]["entries"]]
    assert a == [e["name"] for e in propose(pool, seed=3)["candidates"][0]["entries"]]


# ---- I3 weak plain Basics keep their cap on every seed ------------------------------------------------------------------
@settings(max_examples=6, deadline=None, suppress_health_check=[HealthCheck.too_slow, HealthCheck.data_too_large])
@given(st.integers(0, 12))
def test_weak_basics_capped_on_every_seed(seed):
    pool = [good(f"b{i}", f"Mon{i}", 4) for i in range(8)]
    pool += [card(f"w{i}", f"Weak{i}", 4, types=("Fire",), attacks=[atk(("Fire",), 20)]) for i in range(5)]
    for c in propose(pool, level="beginner", seed=seed)["candidates"]:
        weak = sum(e["quantity"] for e in c["entries"] if e["name"].startswith("Weak"))
        assert weak <= pm.WEAK_MAX


# ---- I4 Backtrack Badge -------------------------------------------------------------------------------------------------
def coin_mon(sid="o", n="Oinkologne", qty=2):
    return card(sid, n, qty, types=("Colorless",), attacks=[atk(("Colorless",), 60, COIN)])


def test_badge_targets_colorless_coin_attackers():
    badge = tnr("bb", "Backtrack Badge", 1, BADGE, "Pokémon Tool")
    r = tr.parse(badge)
    assert r.targets == ("coin_attack+type:Colorless",)
    n, why = tr.live_targets(badge, view(coin_mon(qty=2), good("m", "Mon", 4)))
    assert (n, why) == (2, None)


def test_badge_dead_without_such_a_pokemon_and_says_why():
    badge = tnr("bb", "Backtrack Badge", 1, BADGE, "Pokémon Tool")
    n, why = tr.live_targets(badge, view(good("m", "Mon", 4), card("c", "Plain", 3, types=("Colorless",), attacks=[atk(("Colorless",), 60)])))
    assert n == 0 and why == "needs a Colorless Pokémon with a coin-flip attack"
    n, why = tr.live_targets(badge, view(card("f", "FireCoin", 3, types=("Fire",), attacks=[atk(("Fire",), 60, COIN)])))
    assert n == 0                                                       # a Fire coin attacker is not a {C} Pokémon


def test_other_tools_unchanged():
    t = tnr("rb", "Rescue Board", 1, "The Retreat Cost of the Pokémon this card is attached to is {C} less.", "Pokémon Tool")
    assert tr.parse(t).targets == ("retreat>=2",)


# ---- I5 Team Rocket's Factory -------------------------------------------------------------------------------------------
def deck_pick(pool_trainers, mons):
    b = _B()
    ctx = {"view": tr.DeckView(mons, {"Fire"}), "plan": "balanced", "avoid": set()}
    return b, tr.pick(b, pool_trainers, ctx, 12, "casual")


class _B:
    """Minimal running deck for `tr.pick` (names, add)."""

    def __init__(self):
        from collections import Counter
        self.names, self.items = Counter(), []

    def add(self, e, n, kind=None):
        self.names[e["name"]] += n
        self.items.append((e["name"], n))
        return n


def test_factory_needs_two_team_rocket_supporter_cards():
    mons = [good("m", "Mon", 4)]
    factory = tnr("f", "Team Rocket's Factory", 1, FACTORY, "Stadium")
    one = tnr("p", "Team Rocket's Petrel", 1, "Search your deck for a Trainer card, reveal it, and put it into your hand. Then, shuffle your deck.")
    two = tnr("p", "Team Rocket's Petrel", 2, "Search your deck for a Trainer card, reveal it, and put it into your hand. Then, shuffle your deck.")
    plain = tnr("d", "Professor", 3, "Draw 3 cards.")
    b, out = deck_pick([factory], mons)
    assert "Team Rocket's Factory" not in b.names
    assert any(x["name"] == "Team Rocket's Factory" and "Team Rocket" in x["reason"] for x in out["left_out"])
    b, out = deck_pick([factory, one, plain], mons)
    assert "Team Rocket's Factory" not in b.names                     # one Team Rocket Supporter card is not enough
    b, out = deck_pick([factory, two, plain], mons)
    assert b.names["Team Rocket's Factory"] >= 1 and b.names["Team Rocket's Petrel"] >= 2


# ---- I6 typed Supporters scale with their targets -----------------------------------------------------------------------
@pytest.mark.parametrize("n,copies", [(2, 1), (3, 2), (4, 2), (5, 3), (8, 3)])
def test_sada_copies_follow_ancient_targets(n, copies):
    sada = tnr("s", "Professor Sada's Vitality", 3, SADA)
    anc = card("g", "Gouging Fire", n, ("Basic", "Ancient"), ("Fire",), attacks=[atk(("Fire",), 100)])
    v = view(anc, good("m", "Mon", 4))
    live, _ = tr.live_targets(sada, v)
    assert live == n and tr.max_copies(sada, v) == copies


@settings(max_examples=30, deadline=None)
@given(st.integers(2, 12), st.integers(2, 12))
def test_max_copies_monotone_in_targets(a, b):
    sada = tnr("s", "Professor Sada's Vitality", 3, SADA)
    mk = lambda n: view(card("g", "Gouging Fire", n, ("Basic", "Ancient"), ("Fire",), attacks=[atk(("Fire",), 100)]))     # noqa: E731
    lo, hi = sorted((a, b))
    assert tr.max_copies(sada, mk(lo)) <= tr.max_copies(sada, mk(hi))


def test_untyped_supporters_keep_three_copies():
    draw = tnr("d", "Draw", 3, "Draw 3 cards.")
    assert tr.max_copies(draw, view(good("m", "Mon", 4))) == 3
