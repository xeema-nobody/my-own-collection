"""MTG deck generator: deterministic by seed, soft role targets, power, lands, thin pool (pure, fixture cards)."""
from app.services.mtg import mtg_card as m
from app.services.mtg import mtg_deck as k
from app.services.mtg import mtg_proposals as p
from tests.mtg_fx import card

JACE = "Jace, Vryn's Prodigy"


def own(name, qty=1, unit=100, price=None, **over):
    c = {**card(name), **over}
    return {**c, "stack_id": f"s-{c['name']}", "card_id": f"mtg:{c['name']}", "quantity": qty, "unit": unit, "price": price if price is not None else unit}


def synth(i, base="Vampire Nighthawk", colour="U", **over):
    c = card(base)
    name = over.pop("name", f"{base} {i}")
    return {**c, "name": name, "color_identity": [colour] if colour else [], "faces": [], "stack_id": f"s-{name}", "card_id": f"mtg:{name}",
            "quantity": 1, "unit": 100 + i, "price": 100 + i, **over}


def blue_pool(n_creatures=60, n_ramp=14, n_draw=12, n_removal=10, n_sweep=4, n_tutor=5):
    pool = [own("Brainstorm"), own("Counterspell"), own("Rhystic Study"), own("Cyclonic Rift"), own("Sol Ring"),
            own("Command Tower"), own("Reliquary Tower"), own("Rogue's Passage"), own("Swords to Plowshares"), own("Demonic Tutor")]
    pool += [synth(i) for i in range(n_creatures)]
    pool += [synth(i, "Llanowar Elves", name=f"Ramp {i}") for i in range(n_ramp)]
    pool += [synth(i, "Rhystic Study", name=f"Draw {i}") for i in range(n_draw)]
    pool += [synth(i, "Counterspell", name=f"Counter {i}") for i in range(n_removal)]
    pool += [synth(i, "Wrath of God", name=f"Sweep {i}") for i in range(n_sweep)]
    pool += [synth(i, "Demonic Tutor", name=f"Tutor {i}") for i in range(n_tutor)]
    return pool


def names(c):
    return {e["name"] for e in c["entries"]}


def total(c):
    return sum(e["quantity"] for e in c["entries"])


def test_candidate_is_a_ready_100_card_deck():
    out = p.propose(blue_pool(), [own(JACE)], "mid", count=1)
    c = out["candidates"][0]
    assert total(c) == 100 and c["report"]["ready"] and not c["report"]["errors"]
    assert c["report"]["counts"]["lands"] == k.LAND_TARGET
    assert c["report"]["roles"]["ramp"] == 10 and c["report"]["roles"]["draw"] >= 10 and c["report"]["roles"]["sweeper"] == 3


def test_same_seed_same_deck_other_seed_other_cards():
    a = p.propose_one(blue_pool(), [own(JACE)], "mid", 5, 0)
    b = p.propose_one(blue_pool(), [own(JACE)], "mid", 5, 0)
    c = p.propose_one(blue_pool(), [own(JACE)], "mid", 6, 0)
    assert names(a) == names(b) and a["why"] == b["why"]
    assert names(a) != names(c)
    assert a["theme"] == c["theme"]                       # Regenerate: cards only, the theme is fixed
    plain = p.propose_one(blue_pool(), [own(JACE)], "mid", 0, 0)
    assert names(plain) == names(p.propose_one(blue_pool(), [own(JACE)], "mid", 0, 0))


def test_never_a_card_that_is_not_owned_or_outside_identity():
    pool = blue_pool()
    c = p.propose_one(pool, [own(JACE)], "mid", 0, 0)
    owned = {x["name"] for x in pool}
    virtual = {e["name"] for e in c["entries"] if e.get("virtual")}
    assert names(c) - virtual - {JACE + " // Jace, Telepath Unbound"} <= owned
    assert virtual <= {"Island"}
    assert "Demonic Tutor" not in names(c) and "Swords to Plowshares" not in names(c)
    assert c["outside"] == 2


def test_power_controls_tutors_and_fast_mana():
    casual = p.propose_one(blue_pool(), [own(JACE)], "casual", 0, 0)
    mid = p.propose_one(blue_pool(), [own(JACE)], "mid", 0, 0)
    strong = p.propose_one(blue_pool(), [own(JACE)], "strong", 0, 0)
    assert casual["report"]["roles"].get("tutor", 0) == 0 and "Sol Ring" not in names(casual)
    assert mid["report"]["roles"]["tutor"] == 2
    assert strong["report"]["roles"]["tutor"] == 4 and "Sol Ring" in names(strong)
    assert any(x["name"] == "Sol Ring" for x in casual["left_out"])


def test_price_band_nudges_casual_cheap_and_strong_expensive():
    pool = [synth(i, "Counterspell", name=f"Rem {i}", unit=100 * (i + 1), price=100 * (i + 1)) for i in range(20)]
    cheap = p.propose_one(pool, [own(JACE)], "casual", 0, 0)
    dear = p.propose_one(pool, [own(JACE)], "strong", 0, 0)
    assert "Rem 0" in names(cheap) and "Rem 19" in names(dear)
    unpriced = [synth(i, "Counterspell", name=f"Rem {i}", unit=None, price=None) for i in range(10)]
    assert total(p.propose_one(unpriced, [own(JACE)], "casual", 0, 0)) == 100      # no price is neutral, never 0


def test_theme_beats_a_plain_role_card_and_is_named():
    edgar = own("Edgar Markov", unit=500)
    pool = [synth(i, "Vampire Nighthawk", colour="B", name=f"Vamp {i}") for i in range(20)] + [synth(i, "Llanowar Elves", colour="B", name=f"Plain {i}") for i in range(30)]
    pool += [synth(i, "Bloodghast", colour="B", name=f"Ghost {i}", oracle_text="Return it from your graveyard.", faces=[]) for i in range(5)]
    c = p.propose_one(pool, [{**edgar, "color_identity": ["B"]}], "mid", 0, 0)
    assert c["theme"] == "tribal" and c["tribes"] == ["Vampire", "Knight"]
    assert sum(1 for n in names(c) if n.startswith("Vamp ")) == 20            # every on-theme creature made it
    assert any("Theme: tribal" in w for w in c["why"])


def test_soft_role_targets_report_the_miss():
    c = p.propose_one(blue_pool(n_ramp=3), [own(JACE)], "mid", 0, 0)
    assert any(w.startswith("ramp") and "not enough owned ramp" in w for w in c["why"]) or any(s["role"] == "ramp" for s in c["shortfalls"])
    s = next(s for s in c["shortfalls"] if s["role"] == "ramp")
    assert s["have"] < 10 and s["reason"] == "not enough owned ramp" and c["missing"] >= 10 - s["have"]
    assert total(c) == 100                                                    # still a full deck, never empty


def test_thin_pool_fills_with_basics_and_says_so():
    c = p.propose_one([own("Brainstorm"), own("Counterspell")], [own(JACE)], "mid", 0, 0)
    assert total(c) == 100 and c["gap"] > 0 and c["missing"] >= c["gap"]
    assert any("slots missing" in w for w in c["why"])
    assert {e["name"] for e in c["entries"] if e.get("virtual")} == {"Island"}


def test_colourless_commander_gets_wastes_only():
    pool = [synth(i, "Sol Ring", colour="", name=f"Rock {i}") for i in range(30)] + [own("Reliquary Tower"), own("Command Tower"), own("Brainstorm")]
    c = p.propose_one(pool, [own("Kozilek, Butcher of Truth")], "mid", 0, 0)
    assert total(c) == 100 and c["report"]["ready"]
    virt = {e["name"] for e in c["entries"] if e.get("virtual")}
    assert virt == {"Wastes"} and "Brainstorm" not in names(c)
    assert "Command Tower" not in names(c)                                    # fixing for no colours is dead weight
    assert c["report"]["pips"] == {}


def test_basics_follow_the_pip_split_and_owned_basics_come_first():
    tymna, thras = own("Tymna the Weaver"), own("Thrasios, Triton Hero")
    pool = [synth(i, "Counterspell", colour="U", name=f"Blue {i}") for i in range(20)] + [synth(i, "Vampire Nighthawk", colour="B", name=f"Black {i}") for i in range(5)]
    pool.append(own("Island", qty=4, unit=5))
    c = p.propose_one(pool, [tymna, thras], "mid", 0, 0)
    basics = {e["name"]: e["quantity"] for e in c["entries"] if m.is_basic(e)}
    assert basics.get("Island", 0) > basics.get("Swamp", 0)                   # blue pips dominate
    owned = [e for e in c["entries"] if e["name"] == "Island" and not e.get("virtual")]
    assert owned and owned[0]["quantity"] == 4 and owned[0]["stack_id"] == "s-Island"
    assert c["report"]["identity"] == ["W", "U", "B", "G"]


def test_utility_lands_capped_when_tight():
    pool = blue_pool() + [synth(i, "Reliquary Tower", colour="", name=f"Util {i}") for i in range(8)]
    c = p.propose_one(pool, [own("Tymna the Weaver"), own("Thrasios, Triton Hero")], "mid", 0, 0)
    assert c["report"]["counts"]["utility_lands"] <= k.UTILITY_CAP


def test_modal_land_counts_half():
    pool = blue_pool() + [own("Blightstep Pathway", colour_identity=["U"])]
    c = p.propose_one(pool, [own(JACE)], "mid", 0, 0)
    assert total(c) == 100 and c["report"]["counts"]["lands"] <= k.LAND_TARGET + 1


def test_count_gives_distinct_candidates():
    out = p.propose(blue_pool(), [own(JACE)], "mid", count=3, seed=0)
    sigs = {tuple(sorted(names(c))) for c in out["candidates"]}
    assert len(sigs) == len(out["candidates"]) >= 2
