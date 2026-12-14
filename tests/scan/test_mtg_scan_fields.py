"""MTG collector number / set code parsers (pure text in, no OCR)."""
import pytest

from app.providers.ocr.fields import parse_mtg_number, parse_mtg_set_code


@pytest.mark.parametrize("text,want", [
    ("123/280", ("123", 280)),
    ("123 / 280 R", ("123", 280)),            # old frame with the total, rarity after it
    ("0123 R", ("123", None)),                # 2023+ frame: four digits, no total, rarity letter
    ("0007", ("7", None)),
    ("45", ("45", None)),
    ("101★", ("101★", None)),                 # promo / star suffix is part of the stored number
    ("R 0123", ("123", None)),
    ("  210 C  ", ("210", None)),
    ("12345", None),                          # five digits: not a collector number
    ("", None),
    ("EN", None),
])
def test_parse_mtg_number(text, want):
    assert parse_mtg_number(text) == want


@pytest.mark.parametrize("text,want", [
    ("M21 • EN", "M21"),
    ("M21 EN", "M21"),
    ("2X2 EN", "2X2"),                        # digit first
    ("MH3 • EN", "MH3"),
    ("M21EN", "M21"),                         # language code ran into the set code
    ("plst en", "PLST"),
    ("30A", "30A"),
    ("0123 R", None),                         # digits only is a number, not a set
    ("EN", None),
    ("R", None),
    ("", None),
    ("SNC • JA ✎ Artist Name", "SNC"),
])
def test_parse_mtg_set_code(text, want):
    assert parse_mtg_set_code(text) == want
