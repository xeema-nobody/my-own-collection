from pathlib import Path

from app.providers.pop import psa
from app.providers.price.match import norm
from app.services.pricing.pop_match import match_rows

FX = Path(__file__).resolve().parents[1] / "fixtures" / "pop"
rd = lambda n: (FX / n).read_text()


def test_set_page_plain_grades_total_and_variants():
    rows = psa.parse_set_page(rd("psa_set_mew_en_151.html"))["rows"]
    assert [(r["number"], r["variant"]) for r in rows] == [
        ("1", ""), ("1", "Best Buy Exclusive"), ("1", "Reverse Holo"), ("193", "Ultra Rare"), ("205", "Hyper Rare")]
    mew = rows[-1]
    assert mew["name"] == "Mew EX" and mew["total"] == 21292 and mew["auth"] == 1
    assert (mew["pop"]["10"], mew["pop"]["9"], mew["pop"]["8"], mew["pop"]["1"]) == (6116, 10422, 3821, 2)
    assert mew["half"] == {"1.5": 0} and set(mew["pop"]) == {str(g) for g in range(1, 11)}
    assert sum(mew["pop"].values()) + mew["auth"] == mew["total"]     # the + / Q lines are not added to a grade


def test_set_page_rows_match_our_cards_and_skip_special_prints():
    rows = psa.parse_set_page(rd("psa_set_mew_en_151.html"))["rows"]
    cards = [{"_id": "a", "name": "Mew ex", "number": "205", "rarity": "Hyper Rare"},
             {"_id": "b", "name": "Bulbasaur", "number": "1", "rarity": "Common"}]
    m = match_rows(rows, cards)["matched"]
    assert m["a"]["pop"]["10"] == 6116 and m["b"]["pop"]["10"] == 64     # the plain Bulbasaur, not Reverse / Best Buy


def test_never_raises():
    for bad in ("", None, "<html></html>", "<table id='tablePSA'><tbody><tr><td>x</td></tr></tbody></table>"):
        assert psa.parse_set_page(bad) == {"rows": []}
        assert psa.parse_years(bad) == [] and psa.parse_year_sets(bad) == []


def test_years_and_year_sets():
    years = psa.parse_years(rd("psa_category_tcg.html"))
    assert years[1] == {"year": "2023", "url": "https://www.psacard.com/pop/tcg-cards/2023/227655"}
    sets = psa.parse_year_sets(rd("psa_year_2023.html"))
    assert [s["name"] for s in sets][-1] == "Pokemon Mew EN-151" and sets[-1]["total"] == 860432
    assert sets[-1]["url"] == "https://www.psacard.com/pop/tcg-cards/2023/pokemon-mew-en-151/249030"


def test_find_sets_english_only_by_code_and_or_name():
    sets = psa.parse_year_sets(rd("psa_year_2023.html"))
    hit = psa.find_sets(sets, "Scarlet & Violet 151", "MEW", norm)
    assert [s["name"] for s in hit] == ["Pokemon Mew EN-151"]
    assert psa.find_sets(sets, "Obsidian Flames", "OBF", norm) == []     # only French / German rows: nothing guessed
    assert psa.english_set_code("Pokemon French Obf FR-Obsidian Flames") is None
    assert psa.english_set_code("Pokemon Japanese Sv2a-Pokemon Card 151") is None


def test_valid_set_url():
    assert psa.valid_set_url("https://www.psacard.com/pop/tcg-cards/2023/pokemon-mew-en-151/249030")
    assert not psa.valid_set_url("https://evil.example/pop/tcg-cards/2023/x/1")
    assert not psa.valid_set_url("http://www.psacard.com/pop/tcg-cards/2023/x/1")
