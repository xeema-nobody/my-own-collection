"""Parse the raw text of the fixed card regions (collector number, set code, HP). Pure functions, no OCR here."""
import re

LANG_CODES = {"EN", "DE", "FR", "IT", "ES", "PT", "NL", "JP", "JA", "KO"}
NUMBER_RE = re.compile(r"(\d{1,3})\s*/\s*(\d{2,3})")
SET_RE = re.compile(r"[A-Z]{2,5}")


def parse_number(text: str) -> tuple[str, int] | None:
    """("127", 182) from "127/182" (also "127 / 182"). A slash read as a digit ("1271182") is recovered when the
    shape is unambiguous (3 digits, the slash read as 1, 3 digits). Collector numbers never start the total with 0."""
    m = NUMBER_RE.search(text)
    if m:
        return m.group(1).lstrip("0") or "0", int(m.group(2))
    digits = re.sub(r"\D", "", text)
    if len(digits) == 7 and digits[3] == "1":
        return digits[:3].lstrip("0") or "0", int(digits[4:])
    return None


def parse_set_code(text: str) -> str | None:
    """First 2-5 letter upper-case word that is not a language code ("PAR EN" -> "PAR")."""
    for w in SET_RE.findall(text.upper()):
        if w not in LANG_CODES:
            if len(w) > 3 and w[-2:] in LANG_CODES:  # "PAREN": the language code ran into the set code
                w = w[:-2]
            return w
    return None


def parse_hp(text: str) -> int | None:
    m = re.search(r"\d{2,3}", text)
    if not m:
        return None
    v = int(m.group())
    return v if 10 <= v <= 400 and v % 10 == 0 else None


# --- Magic: The Gathering ---------------------------------------------------------------------------------------
MTG_LANG_CODES = LANG_CODES | {"RU", "ZH", "ZHS", "ZHT", "PH"}
MTG_NUMBER_RE = re.compile(r"(\d{1,4})\s*/\s*(\d{1,4})")
MTG_SOLO_RE = re.compile(r"(?<!\d)(\d{1,4})(★?)(?!\d)")
MTG_SET_RE = re.compile(r"[A-Z0-9]{3,5}")


def parse_mtg_number(text: str) -> tuple[str, int | None] | None:
    """(collector number, printed total or None) from the number line of a Magic card: "123/280" (old frames),
    "0123 R" (2023+ frames print four digits and no total), "101★". Leading zeros are dropped, the star stays (the
    catalog keeps it). A rarity letter beside the number is ignored; five or more digits are not a number."""
    m = MTG_NUMBER_RE.search(text)
    if m:
        return m.group(1).lstrip("0") or "0", int(m.group(2))
    m = MTG_SOLO_RE.search(text)
    if m:
        return (m.group(1).lstrip("0") or "0") + m.group(2), None
    return None


def parse_mtg_set_code(text: str) -> str | None:
    """Scryfall set code from the line under the number ("M21 • EN", "2X2 EN", "MH3EN"): the first 3-5 character
    word with a letter that is not a language code. Digits are allowed (M21, 2X2, 30A); a bare number is not a set."""
    for w in MTG_SET_RE.findall(re.sub(r"[^A-Za-z0-9]+", " ", text).upper()):
        if w in MTG_LANG_CODES:
            continue
        for lang in sorted(MTG_LANG_CODES, key=len, reverse=True):  # "M21EN": the language ran into the code
            if len(w) >= len(lang) + 3 and w.endswith(lang):
                w = w[: -len(lang)]
                break
        if any(ch.isalpha() for ch in w):
            return w
    return None
