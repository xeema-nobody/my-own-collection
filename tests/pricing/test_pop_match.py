from pathlib import Path

from app.providers.pop import cgc
from app.services.pricing.pop_match import match_rows

FX = Path(__file__).resolve().parents[1] / "fixtures" / "pop"
ROWS = cgc.parse_set_page((FX / "cgc_151_page8.html").read_text())["rows"]


def card(i, name, number, rarity=None):
    return {"_id": i, "name": name, "number": number, "rarity": rarity}


def test_base_print_by_rarity_not_the_metal_variant():
    m = match_rows(ROWS, [card("a", "Mew ex", "205", "Hyper Rare")])
    assert m["matched"]["a"]["pop"]["10"] == 1292 and m["unused_rows"] == 2


def test_without_rarity_the_special_print_is_excluded():
    m = match_rows(ROWS, [card("a", "Mew ex", "205")])
    assert m["matched"]["a"]["variant"] == "Hyper Rare Holo"


def test_lone_row_matches_and_number_and_name_must_both_match():
    m = match_rows(ROWS, [card("b", "Mew ex", "193"), card("c", "Mew ex", "206"), card("d", "Mewtwo ex", "193")])
    assert m["matched"]["b"]["pop"]["10"] == 671
    assert {x["id"]: x["reason"] for x in m["unmatched_cards"]} == {"c": "no row", "d": "no row"}


def test_only_special_print_row_is_not_taken():
    rows = [r for r in ROWS if "Gold Metal" in r["variant"]]
    m = match_rows(rows, [card("a", "Mew ex", "205", "Hyper Rare")])
    assert m["matched"] == {} and m["unmatched_cards"][0]["reason"] == "special print only"


def test_two_equal_rows_are_ambiguous_not_guessed():
    r = dict(ROWS[2])
    m = match_rows([r, dict(r)], [card("a", "Mew ex", "205", "Hyper Rare")])
    assert m["matched"] == {} and m["unmatched_cards"][0]["reason"] == "ambiguous"
