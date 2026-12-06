"""Pick the right product for a card among search hits. Pure scoring, no I/O."""
import re
import unicodedata

from app.providers.price.base import Candidate

ACCEPT_SCORE = 0.8      # top candidate must reach this ...
ACCEPT_MARGIN = 0.15    # ... and beat the runner-up by this much, else the user confirms
VARIANT_PENALTY = 0.3   # '[Metal]', '[Jumbo]', '(Reverse Holo)'... when the card name has none
STOP = {"pokemon", "tcg", "card", "cards", "the", "of", "and", "set", "scarlet", "violet",
        "sword", "shield", "sun", "moon", "japanese"}


# sub-set labels shops drop ('Celebrations: Classic Collection' is filed under 'Pokemon Celebrations')
SET_NOISE = {"classic", "collection"}

LANG_WORDS = {"japanese": "ja", "korean": "ko", "chinese": "zh", "german": "de", "french": "fr",
              "italian": "it", "spanish": "es", "portuguese": "pt"}


def language_of(text: str) -> str:
    """Language named in a set/product label ('Pokemon Korean Scarlet & Violet 151' -> 'ko'); else 'en'."""
    return next((c for w, c in LANG_WORDS.items() if w in norm(text).split()), "en")


STAR = "\u2605"    # pokemontcg marks vintage Gold Star prints with a trailing star in the name


def search_name(name: str) -> str:
    """Name as sites write it: 'Umbreon \u2605' -> 'Umbreon Gold Star'."""
    return re.sub(r"\s+", " ", name.replace(STAR, " Gold Star ")).strip()


def norm(s: str | None) -> str:
    s = unicodedata.normalize("NFKD", (s or "").replace(STAR, " gold star ")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9 ]+", " ", s)).strip()


# promo number families: 'SWSH135' is promo no. 135, which shops often write as plain '135' or file under a reprint set
PROMO_PREFIXES = ("swsh", "sm", "xy", "bw", "dp", "hgss", "svp")


def promo_number(n: str | None) -> tuple[str, str] | None:
    """('swsh', '135') for 'SWSH135'; None for ordinary numbers."""
    m = re.fullmatch(r"([a-z]+)(\d+)", norm_number(n))
    return (m.group(1), m.group(2)) if m and m.group(1) in PROMO_PREFIXES else None


def same_number(card_number: str | None, shop_number: str | None) -> bool:
    """Equal numbers, or a promo code against its bare digits ('SWSH135' vs '135')."""
    a, b = norm_number(card_number), norm_number(shop_number)
    if a == b:
        return True
    pa, pb = promo_number(a), promo_number(b)
    return bool((pa and b == pa[1]) or (pb and a == pb[1]))


def norm_number(n: str | None) -> str:
    n = (n or "").split("/")[0].strip().lower()
    m = re.fullmatch(r"([a-z]*)0*(\d+)([a-z]*)", n)
    return f"{m.group(1)}{m.group(2)}{m.group(3)}" if m else n


def _tokens(s: str) -> set[str]:
    return {t for t in norm(s).split() if t not in STOP}


def strip_variant(name: str) -> tuple[str, bool]:
    """('Mew Ex [Metal]') -> ('mew ex', True)"""
    base = re.sub(r"[\[(][^\])]*[\])]", " ", name)
    return norm(base), base.strip() != name.strip()


def _core(name: str) -> tuple[str, bool]:
    """(base name without the star marker, has a real variant tag). '[Gold Star]' is not a variant:
    PriceCharting writes 'Umbreon [Gold Star]' for one print and plain 'Umbreon' for another."""
    base, has_variant = strip_variant(re.sub(r"\[\s*gold star\s*\]", " ", name, flags=re.I).replace(STAR, " "))
    return re.sub(r"\bgold star\b", " ", base).strip(), has_variant


EXTRA_PENALTY = 0.2     # per product word the shop adds that our entry does not have ('Case', 'Half', 'Display')


def score_sealed(card: dict, cand: Candidate) -> float:
    """0..1 for a sealed product: every word of our entry (set + type) must be in the hit's title / set label;
    words the hit adds on top ('Booster Box Case') cost a little, so a plain exact title wins and ties go to the user."""
    if cand.language != (card.get("language") or "en"):
        return 0.0
    want = _tokens(card["name"])
    have = _tokens(f"{cand.title} {cand.set_name}")
    if not want:
        return 0.0
    hit = len(want & have) / len(want)
    if hit < 1.0:
        return 0.0
    return round(max(1.0 - EXTRA_PENALTY * len(have - want), 0.0), 3)


def score(card: dict, cand: Candidate, ignore_variant: bool = False) -> float:
    """0..1. Number, base name and language must match, else 0; set overlap decides the rest.
    `ignore_variant` = score the print behind a variant tag as if it had none (variant discovery, Step 16B)."""
    if card.get("kind") == "sealed":
        return score_sealed(card, cand)
    if norm_number(cand.number) != norm_number(card.get("number")):
        return 0.0
    if cand.language != (card.get("language") or "en"):
        return 0.0
    card_base, card_has_variant = _core(card["name"])
    cand_base, cand_has_variant = _core(cand.name)
    promo = promo_number(card.get("number")) is not None
    # PriceCharting drops the '.X' of 'Zacian LV.X' ('Zacian LV'); only trusted together with a promo number
    if cand_base != card_base and not (promo and card_base == f"{cand_base} x" and cand_base.endswith(" lv")):
        return 0.0
    want = _tokens((card.get("set") or {}).get("name") or "")
    want = (want - SET_NOISE) or want
    have = _tokens(cand.set_name)
    set_part = len(want & have) / len(want) if want else 0.5
    if promo:       # promo numbers are unique; shops file reprints under another set (SWSH135 under Celebrations)
        set_part = max(set_part, 0.5)
    s = 0.6 + 0.4 * set_part
    if cand_has_variant and not card_has_variant and not ignore_variant:
        s -= VARIANT_PENALTY
    return round(max(s, 0.0), 3)


def rank(card: dict, cands: list[Candidate]) -> list[Candidate]:
    for c in cands:
        c.score = score(card, c)
    return sorted((c for c in cands if c.score > 0), key=lambda c: c.score, reverse=True)


def pick(card: dict, cands: list[Candidate]) -> tuple[Candidate | None, list[Candidate]]:
    """(accepted, ranked). accepted is None when empty or ambiguous: caller returns needs_match."""
    ranked = rank(card, cands)
    if not ranked or ranked[0].score < ACCEPT_SCORE:
        return None, ranked
    if len(ranked) > 1 and ranked[0].score - ranked[1].score < ACCEPT_MARGIN:
        return None, ranked
    return ranked[0], ranked


def variant_candidates(card: dict, cands: list[Candidate]) -> dict[str, str]:
    """`{variant: url}` of the Reverse / Poke Ball / Master Ball prints of this card among the search hits: same number, base
    name, language and set as an accepted base match, carrying a known variant tag. The base match itself still refuses
    tagged hits (penalty), so a tag never becomes the base print."""
    from app.services.variants import tag_variant
    out: dict[str, str] = {}
    for c in cands:
        v = tag_variant(c.name)
        if v and v not in out and score(card, c, ignore_variant=True) >= ACCEPT_SCORE:
            out[v] = c.url
    return out
