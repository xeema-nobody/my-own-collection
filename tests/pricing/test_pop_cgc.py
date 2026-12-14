from pathlib import Path

from app.providers.pop import cgc
from app.providers.pop.base import card_number, to_int

FX = Path(__file__).resolve().parents[1] / "fixtures" / "pop"


def test_card_number_and_to_int():
    assert card_number("205/165") == "205" and card_number("SWSH135") == "SWSH135" and card_number("007") == "7"
    assert card_number("") == "" and card_number(None) == ""
    assert to_int("1,292") == 1292 and to_int("") == 0 and to_int(None) == 0


def test_set_page_rows_plain_10_is_gem_mint_only():
    rows = cgc.parse_set_page((FX / "cgc_151_page8.html").read_text())["rows"]
    assert [r["number"] for r in rows] == ["193", "205", "205"]
    hyper = rows[2]
    assert hyper["name"] == "Mew ex" and hyper["variant"] == "Hyper Rare Holo" and hyper["year"] == "2023"
    assert hyper["pop"]["10"] == 1292 and hyper["pop"]["9"] == 1440 and hyper["pop"]["8"] == 183
    assert hyper["top"] == {"perfect": 0, "pristine": 172}
    assert hyper["half"]["9.5"] == 476 and hyper["total"] == 4165
    assert set(hyper["pop"]) == {str(g) for g in range(1, 11)}
    assert rows[1]["variant"].startswith("Gold Metal")


def test_set_page_without_tables_is_empty_never_raises():
    assert cgc.parse_set_page("<html>nothing</html>") == {"rows": []}
    assert cgc.parse_set_page("") == {"rows": []}
    assert cgc.parse_set_page(None) == {"rows": []}


def test_parse_links_lists_sets_with_code_and_language():
    links = cgc.parse_links((FX / "cgc_series_sv.html").read_text())
    assert len(links) == 4  # count links dropped
    mew = next(l for l in links if l["set"]["code"] == "MEW" and l["set"]["lang"] == "EN")
    assert mew["id"] == "19754" and mew["set"]["name"] == "Scarlet & Violet 151"
    assert mew["url"] == ("https://www.cgccards.com/population-report/tcg/pok%C3%A9mon/2/scarlet-and-violet/842/"
                          "scarlet-and-violet-151-mew-en/19754/")
