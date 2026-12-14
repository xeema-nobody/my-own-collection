"""MTG Commander report (docs/mtg-deck-rules.md sections 1-5): every error / warning, pure, fixture cards only."""
from app.services.mtg import mtg_card as m
from app.services.mtg import mtg_deck_rules as r
from tests.mtg_fx import card


def ent(name, qty=1, commander=False, **kw):
    return {**card(name), "stack_id": f"s-{name}", "card_id": f"mtg:{name}", "quantity": qty, "commander": commander,
            "value": None, "ownership": "selling", **kw}


def basic(name, qty):
    return {**m.basic_doc(name), "stack_id": None, "card_id": None, "quantity": qty, "commander": False, "virtual": True, "value": None}


def full_deck(commander="Jace, Vryn's Prodigy", extra=()):
    """A legal 100-card deck: commander + extras + Islands to fill."""
    es = [ent(commander, commander=True), *extra]
    es.append(basic("Island", 100 - sum(e["quantity"] for e in es)))
    return es


def codes(rep, kind):
    return [x["code"] for x in rep[kind]]


def test_legal_deck_is_ready():
    rep = r.analyse({}, full_deck(), power="mid")
    assert rep["counts"]["total"] == 100 and rep["ready"] and not rep["errors"]
    assert rep["identity"] == ["U"] and rep["commanders"] == ["Jace, Vryn's Prodigy // Jace, Telepath Unbound"]
    assert rep["counts"]["lands"] == 99


def test_size_is_an_error_under_and_over():
    rep = r.analyse({}, [ent("Jace, Vryn's Prodigy", commander=True), ent("Brainstorm")])
    assert "size" in codes(rep, "errors") and not rep["ready"] and "2 / 100" in rep["verdict"]
    assert "size" in codes(r.analyse({}, full_deck() + [ent("Brainstorm")]), "errors")


def test_commander_rules():
    assert "commander" in codes(r.analyse({}, [ent("Brainstorm")]), "errors")
    assert "commander" in codes(r.analyse({}, full_deck("Llanowar Elves")), "errors")
    assert "commander" in codes(r.analyse({}, full_deck("Elbrus, the Binding Blade")), "errors")   # back-face-only legend
    assert "commander" in codes(r.analyse({}, [ent("Agent of the Shadow Thieves", commander=True)]), "errors")


def test_pair_is_validated_as_one_rule():
    ok = [ent("Tymna the Weaver", commander=True), ent("Thrasios, Triton Hero", commander=True)]
    rep = r.analyse({}, ok + [basic("Swamp", 98)])
    assert "pair" not in codes(rep, "errors") and rep["identity"] == sorted(["W", "B", "G", "U"], key="WUBRG".index)
    bad = [ent("Tymna the Weaver", commander=True), ent("Pir, Imaginative Rascal", commander=True)]
    assert "pair" in codes(r.analyse({}, bad), "errors")
    three = ok + [ent("Rose Tyler", commander=True)]
    assert "pair" in codes(r.analyse({}, three), "errors")


def test_singleton_with_exemptions():
    es = full_deck(extra=[ent("Brainstorm", 2), ent("Relentless Rats", 40), ent("Seven Dwarves", 7), ent("Nazgûl", 10)])
    rep = r.analyse({}, es)
    bad = {x["name"] for x in rep["errors"] if x["code"] == "singleton"}
    assert bad == {"Brainstorm", "Nazgûl"}                      # Rats unlimited, Seven Dwarves 7 ok, Nazgûl 10 > 9
    two_stacks = [ent("Brainstorm", 1, stack_id="a"), ent("Brainstorm", 1, stack_id="b", variant="foil")]
    assert "singleton" in codes(r.analyse({}, full_deck(extra=two_stacks)), "errors")   # one oracle name across prints


def test_colour_identity_and_basics():
    rep = r.analyse({}, full_deck(extra=[ent("Swords to Plowshares"), ent("Counterspell"), ent("Command Tower")]))
    bad = [x["name"] for x in rep["errors"] if x["code"] == "identity"]
    assert bad == ["Swords to Plowshares"]                      # white card under a blue commander; colourless Command Tower ok
    assert "identity" in codes(r.analyse({}, full_deck(extra=[basic("Forest", 3)])), "errors")
    assert "identity" not in codes(r.analyse({}, full_deck(extra=[basic("Wastes", 3)])), "errors")   # Wastes always allowed


def test_colourless_commander_only_wastes():
    rep = r.analyse({}, [ent("Kozilek, Butcher of Truth", commander=True), basic("Wastes", 99)])
    assert rep["ready"] and rep["identity"] == [] and rep["pips"] == {}
    assert "identity" in codes(r.analyse({}, [ent("Kozilek, Butcher of Truth", commander=True), basic("Island", 99)]), "errors")


def test_missing_stack_is_an_owned_error():
    rep = r.analyse({}, full_deck(), missing=2)
    assert "owned" in codes(rep, "errors")


def test_land_count_weights_mdfc_and_warns():
    es = [ent("Jace, Vryn's Prodigy", commander=True), ent("Agadeem's Awakening"), ent("Command Tower"), basic("Island", 97)]
    # Agadeem is black: outside the identity, but the land weight is what is asserted
    rep = r.analyse({}, es)
    assert rep["counts"]["lands"] == 98.5
    spells = [ent(n) for n in ("Brainstorm", "Counterspell", "Rhystic Study", "Cyclonic Rift")]
    many = r.analyse({}, [ent("Jace, Vryn's Prodigy", commander=True), *spells, basic("Island", 95)])
    assert "lands" in codes(many, "warnings")                   # 95 lands: above 40
    assert "lands" in codes(r.analyse({}, full_deck()), "warnings")   # 99 lands is far above 40
    fine = r.analyse({}, [ent("Jace, Vryn's Prodigy", commander=True), *[{**ent("Brainstorm"), "name": f"Spell {i}", "stack_id": f"x{i}"} for i in range(63)], basic("Island", 36)])
    assert "lands" not in codes(fine, "warnings") and fine["counts"]["lands"] == 36


def test_utility_lands_capped_when_pips_tight():
    es = [ent("Tymna the Weaver", commander=True), ent("Thrasios, Triton Hero", commander=True),
          ent("Reliquary Tower"), ent("Rogue's Passage"), basic("Island", 20), basic("Swamp", 20)]
    assert "utility" not in codes(r.analyse({}, es), "warnings")
    es.append(ent("Command Tower"))   # fixing, never counted as utility
    assert "utility" not in codes(r.analyse({}, es), "warnings")
    over = [ent("Tymna the Weaver", commander=True), ent("Thrasios, Triton Hero", commander=True)] + [
        {**ent("Reliquary Tower"), "name": f"Utility {i}", "stack_id": f"u{i}"} for i in range(4)] + [basic("Island", 60)]
    assert "utility" in codes(r.analyse({}, over), "warnings")  # 4 > 3 with 4 colours


def test_report_counts_roles_curve_pips():
    es = full_deck(extra=[ent("Brainstorm"), ent("Counterspell"), ent("Cyclonic Rift"), ent("Rhystic Study"), ent("Sol Ring")])
    rep = r.analyse({}, es)
    assert rep["roles"]["draw"] == 2 and rep["roles"]["removal"] == 1 and rep["roles"]["sweeper"] == 1 and rep["roles"]["ramp"] == 1
    assert rep["curve"][1] == 2 and rep["curve"][2] == 2 and rep["curve"][3] == 1 and len(rep["curve"]) == 8
    assert rep["pips"] == {"U": 6}
    assert any(t["role"] == "ramp" and t["have"] == 1 and t["target"] == 10 for t in rep["targets"])


def test_missing_colour_source_warns():
    es = [ent("Tymna the Weaver", commander=True), ent("Wrath of God"), basic("Swamp", 98)]
    rep = r.analyse({}, es)
    assert any(x["code"] == "source" and x.get("colour") == "W" for x in rep["warnings"])
