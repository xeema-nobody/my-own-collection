"""Pure rule checks for the deck report (docs/pokemon-deck-rules.md)."""
from app.services.decks.deck_rules import analyse


def e(name, qty=1, st="Pokémon", sub=("Basic",), frm=None, atk=(), data=True, value=None, ab=()):
    return {"card_id": f"c:{name}", "name": name, "supertype": st, "subtypes": list(sub), "types": [], "evolves_from": frm,
            "attacks": [{"name": "A", "cost": list(c)} for c in atk], "abilities": [{"name": a} for a in ab],
            "quantity": qty, "value": value, "has_data": data}


def codes(rep, kind):
    return {m["code"] for m in rep[kind]}


def test_size_copies_and_basic_errors():
    rep = analyse({"energy": {"Fire": 12}}, [e("Pikachu", 3), e("Pikachu", 2), e("Potion", 1, "Trainer", ())])
    assert {"size", "copies"} <= codes(rep, "errors") and not rep["ready"]
    assert rep["verdict"].startswith("Not ready")


def test_basic_energy_unlimited_and_no_basic_pokemon():
    rep = analyse({"energy": {"Fire": 20}}, [e("Charmeleon", 2, sub=("Stage 1",), frm="Charmander")])
    assert "no_basic" in codes(rep, "errors") and "copies" not in codes(rep, "errors")
    rep = analyse({}, [e("Fire Energy", 9, "Energy", ("Basic",))])
    assert "copies" not in codes(rep, "errors")  # a basic energy card is exempt


def test_ace_spec_radiant_prism_one_copy():
    rep = analyse({}, [e("Ace A", 1, "Trainer", ("ACE SPEC",)), e("Ace B", 1, "Trainer", ("ACE SPEC",)),
                       e("Rad X", 1, sub=("Basic", "Radiant")), e("Rad Y", 1, sub=("Basic", "Radiant")),
                       e("Prism", 2, "Trainer", ("Prism Star",))])
    assert [m["subtype"] for m in rep["errors"] if m["code"] == "one_copy" and "subtype" in m] == ["ACE SPEC", "Radiant"]
    assert any(m.get("name") == "Prism" for m in rep["errors"])


def test_cross_set_line_and_missing_stage1_is_warning_not_error():
    ok = analyse({}, [e("Charmander"), e("Charmeleon", sub=("Stage 1",), frm="Charmander"),
                      e("Charizard", sub=("Stage 2",), frm="Charmeleon")])
    assert not ok["warnings"] or "line_gap" not in codes(ok, "warnings")
    gap = analyse({}, [e("Charmander"), e("Charizard", sub=("Stage 2",), frm="Charmeleon")])
    assert "line_gap" in codes(gap, "warnings") and "line_gap" not in codes(gap, "errors")
    assert gap["weak"] == [{"name": "Charizard", "why": "missing Charmeleon"}]


def test_rare_candy_downgrades_to_info():
    rep = analyse({}, [e("Charmander"), e("Charizard", sub=("Stage 2",), frm="Charmeleon"), e("Rare Candy", 1, "Trainer", ())])
    assert "line_candy" in codes(rep, "info") and "line_gap" not in codes(rep, "warnings")


def test_missing_catalog_data_skips_checks_and_says_so():
    rep = analyse({}, [e("Charizard", sub=("Stage 2",), frm=None, data=False)])
    assert "catalog_gap" in codes(rep, "info") and "line_gap" not in codes(rep, "warnings")


def test_energy_vs_attack_cost():
    mon = e("Charmander", atk=[["Fire", "Colorless"]])
    assert "energy_missing" in codes(analyse({"energy": {"Water": 10}}, [mon]), "warnings")
    low = analyse({"energy": {"Fire": 2}}, [mon])
    assert "energy_low" in codes(low, "info") and "energy_missing" not in codes(low, "warnings")
    assert not codes(analyse({"energy": {"Fire": 8}}, [mon]), "info") & {"energy_low", "energy_missing"}


def test_ready_60_card_deck_and_suggestions_come_from_free_pool_only():
    deck = [e("Charmander", 4), e("Charizard", 2, sub=("Stage 2",), frm="Charmeleon", value=300)] + \
           [e(f"T{i}", 4, "Trainer", ()) for i in range(6)]
    pool = [{**e("Charmeleon"), "quantity": 2}, {**e("Squirtle"), "quantity": 1}]
    rep = analyse({"energy": {"Fire": 24}}, deck, pool)
    assert rep["counts"]["total"] == 54
    assert [s["name"] for s in rep["suggestions"]] == ["Charmeleon"] and rep["suggestions"][0]["free"] == 2


def test_level_and_power_suggestions():
    assert analyse({}, [e("A")])["suggested_level"] == "beginner"
    assert analyse({}, [e("B", sub=("Stage 2",), frm="A")])["suggested_level"] == "advanced"
    assert analyse({}, [e("A", 3, sub=("Basic", "V"))])["suggested_power"] == "mid"
    assert analyse({}, [e("A", 6, sub=("Basic", "V"))])["suggested_power"] == "strong"
