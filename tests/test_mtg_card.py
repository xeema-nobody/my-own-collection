"""MTG card reader (docs/mtg-deck-rules.md): faces, commander eligibility, pairs, singleton caps, roles, themes."""
import pytest

from app.services import mtg_card as m
from tests.mtg_fx import card


def role(name):
    return m.read_roles(card(name))["role"]


def tags(name):
    return m.read_roles(card(name))["tags"]


def test_faces_read_each_face_not_the_joined_type_line():
    jace = card("Jace, Vryn's Prodigy")
    assert [f["type_line"] for f in m.faces(jace)] == ["Legendary Creature — Human Wizard", "Legendary Planeswalker — Jace"]
    assert m.front_types(jace) == {"Legendary", "Creature"} and m.front_subtypes(jace) == ["Human", "Wizard"]
    assert m.faces(card("Sol Ring"))[0]["type_line"] == "Artifact"


def test_land_weight_modal_dfc_counts_half():
    assert m.land_weight(card("Command Tower")) == 1
    assert m.land_weight(card("Agadeem's Awakening")) == 0.5     # spell // land
    assert m.land_weight(card("Blightstep Pathway")) == 1        # land // land
    assert m.land_weight(card("Sol Ring")) == 0
    assert m.land_weight(card("Jace, Vryn's Prodigy")) == 0


def test_basics_and_colours():
    for n, col in (("Plains", ["W"]), ("Island", ["U"]), ("Swamp", ["B"]), ("Mountain", ["R"]), ("Forest", ["G"]), ("Wastes", []), ("Snow-Covered Island", ["U"])):
        assert m.is_basic(card(n)) and m.basic_colours(card(n)) == col
    assert not m.is_basic(card("Command Tower")) and not m.is_basic(card("Watery Grave"))
    assert m.basic_colours({"name": "Snow-Covered Wastes"}) == []


def test_singleton_caps_read_from_text():
    assert m.copy_cap(card("Forest")) == m.UNLIMITED
    assert m.copy_cap(card("Relentless Rats")) == m.UNLIMITED
    assert m.copy_cap(card("Seven Dwarves")) == 7
    assert m.copy_cap(card("Nazgûl")) == 9
    assert m.copy_cap(card("Sol Ring")) == 1
    assert m.copy_cap(card("Sol Ring"), {"Sol Ring": 3}) == 3     # override file adds a cap the text read misses


def test_commander_eligibility_reads_the_front_face():
    assert m.commander_eligible(card("Jace, Vryn's Prodigy"))          # legendary creature on the front
    assert m.commander_eligible(card("Tymna the Weaver"))
    assert m.commander_eligible(card("Teferi, Temporal Archmage"))     # planeswalker that says so
    assert m.commander_eligible(card("Kozilek, Butcher of Truth"))
    assert not m.commander_eligible(card("Elbrus, the Binding Blade"))  # legend only on the back face
    assert not m.commander_eligible(card("Llanowar Elves"))
    assert not m.commander_eligible(card("Agent of the Shadow Thieves"))  # a Background is a partner, never leads alone
    assert not m.commander_eligible({**card("Sol Ring"), "type_line": "Legendary Vehicle"})  # no P/T in the catalog -> not offered
    assert m.commander_eligible({**card("Sol Ring"), "type_line": "Legendary Artifact — Vehicle", "power": "3", "toughness": "3"})


def test_pairs_are_strict():
    tymna, thras = card("Tymna the Weaver"), card("Thrasios, Triton Hero")
    pir, toothy = card("Pir, Imaginative Rascal"), card("Toothy, Imaginary Friend")
    assert m.can_pair(tymna, thras) and m.can_pair(thras, tymna)
    assert not m.can_pair(tymna, pir)                      # plain Partner never pairs with Partner with
    assert not m.can_pair(thras, toothy)
    assert m.can_pair(pir, toothy) and m.can_pair(toothy, pir)
    assert not m.can_pair(pir, thras)
    assert m.can_pair(card("Friend Alpha"), card("Friend Beta"))
    assert not m.can_pair(card("Friend Alpha"), tymna)
    assert m.can_pair(card("Rose Tyler"), card("The Tenth Doctor"))
    assert not m.can_pair(card("Rose Tyler"), tymna)
    assert not m.can_pair(card("Rose Tyler"), card("Llanowar Elves"))
    assert m.can_pair(card("Wyll, Blade of Frontiers"), card("Agent of the Shadow Thieves"))
    assert m.can_pair(card("Agent of the Shadow Thieves"), card("Wyll, Blade of Frontiers"))
    assert not m.can_pair(card("Tymna the Weaver"), card("Agent of the Shadow Thieves"))
    assert not m.can_pair(tymna, tymna)


def test_roles_match_the_rules_doc():
    assert role("Cyclonic Rift") == "sweeper"           # mass bounce is a Sweeper, never single-target removal
    assert role("Wrath of God") == "sweeper"
    assert role("Swords to Plowshares") == "removal"
    assert "counter" in tags("Counterspell") and role("Counterspell") == "removal"
    assert role("Cultivate") == "ramp"                  # puts a land onto the battlefield
    assert role("Sol Ring") == "ramp"
    assert role("Llanowar Elves") == "ramp"
    assert role("Expedition Map") is None and "land fetch" in tags("Expedition Map")   # land to hand = fixing, not ramp, not tutor
    assert role("Demonic Tutor") == "tutor"
    assert role("Rhystic Study") == "draw" and role("Brainstorm") == "draw"
    assert role("Regrowth") == "recursion" and role("Heroic Intervention") == "protection"
    assert role("Craterhoof Behemoth") == "wincon"
    assert role("Command Tower") == "land" and role("Agadeem's Awakening") == "recursion"
    assert role("Vampire Nighthawk") is None            # plain creature: no role slot, shape of the deck only
    assert m.card_kind(card("Vampire Nighthawk")) == "creature" and m.card_kind(card("Rhystic Study")) == "enchantment"
    assert m.card_kind(card("Jace, Vryn's Prodigy")) == "creature"


def test_role_overrides_force_dead_and_theme():
    c = card("Vampire Nighthawk")
    ov = {"cards": {"Vampire Nighthawk": {"role": "removal"}}}
    assert m.read_roles(c, ov)["role"] == "removal"
    assert m.read_roles(c, {"cards": {"Vampire Nighthawk": {"dead": True}}})["dead"] is True
    assert "tokens" in m.theme_tags(c, {"cards": {"Vampire Nighthawk": {"theme": ["tokens"]}}})


def test_theme_tags_ignore_negated_clauses():
    assert "lifegain" in m.theme_tags(card("Vampire Nighthawk"))
    assert "lifegain" not in m.theme_tags(card("Skullcrack"))           # "Players can't gain life"
    assert "lifegain" not in m.theme_tags(card("Sulfuric Vortex"))      # "Opponents can't gain life" / "gains no life"
    assert "graveyard" in m.theme_tags(card("Bloodghast"))
    assert "tokens" in m.theme_tags(card("Edgar Markov"))


def test_tribal_reads_front_face_subtypes():
    edgar = card("Edgar Markov")
    assert m.tribes(edgar) == ["Vampire", "Knight"]
    assert m.tribal_match(card("Vampire Nighthawk"), ["Vampire"])
    assert m.tribal_match(card("Bloodghast"), ["Vampire"])
    assert not m.tribal_match(card("Llanowar Elves"), ["Vampire"])
    assert m.tribes(card("Elbrus, the Binding Blade")) == []   # not a creature on the front


def test_pips_and_curve():
    assert m.pips(card("Tymna the Weaver")) == {"W": 1, "B": 1}
    assert m.pips(card("Wrath of God")) == {"W": 2}
    assert m.pips(card("Jace, Vryn's Prodigy")) == {"U": 1}     # front-face cost
    assert m.cmc_bucket(card("Craterhoof Behemoth")) == 7 and m.cmc_bucket(card("Sol Ring")) == 1


def test_utility_land_vs_fixing():
    assert m.land_class(card("Reliquary Tower"), ["U"]) == "utility"
    assert m.land_class(card("Rogue's Passage"), ["U"]) == "utility"
    assert m.land_class(card("Command Tower"), ["U"]) == "fixing"     # says "color identity": fixes, no mana parsing
    assert m.land_class(card("Watery Grave"), ["U", "B"]) == "coloured"
    assert m.land_class(card("Watery Grave"), ["U"]) == "outside"      # carries a colour not in the identity
    assert m.land_class(card("Forest"), ["G"]) == "basic"
