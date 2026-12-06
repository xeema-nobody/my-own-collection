"""Variant vocabulary (one map, backend side; labels for the UI live in web/src/lib/variants.ts).

Canonical keys: normal, holofoil, reverseHolofoil, pokeBall, masterBall. Catalog sources sometimes
spell the reverse print `reverse` (TCGdex flag); `canonical()` folds that onto `reverseHolofoil`.
"""

NORMAL, HOLO, REVERSE, POKE_BALL, MASTER_BALL = "normal", "holofoil", "reverseHolofoil", "pokeBall", "masterBall"
LABELS = {NORMAL: "Normal", HOLO: "Holo", REVERSE: "Reverse Holo", POKE_BALL: "Poké Ball", MASTER_BALL: "Master Ball"}
ALIASES = {"reverse": REVERSE}
# A source slot without a variant (`_`) describes the base print: these variants may use it unflagged.
BASE_PRINT = {None, NORMAL, HOLO}


def canonical(variant: str | None) -> str | None:
    return ALIASES.get(variant, variant) if variant else None


def is_base_print(variant: str | None, card_variants: list | None = None) -> bool:
    """True when a no-variant price slot is a valid price for this copy: base print, or a card with at most one variant."""
    return canonical(variant) in BASE_PRINT or len(card_variants or []) <= 1


# PriceCharting tags a print in the title: `Lampent [Reverse] #17`, `[Poke Ball]`, `[Master Ball]` (verified live 2026-12-06 on
# White Flare, Black Bolt, Prismatic Evolutions). Other tags (`[Poster Holo]`, `[Cosmos Holo]`, `[Metal]`) are different prints, not ours.
TAGS = {"reverse": REVERSE, "reverse holo": REVERSE, "reverse holofoil": REVERSE, "poke ball": POKE_BALL, "pokeball": POKE_BALL,
        "master ball": MASTER_BALL, "masterball": MASTER_BALL}


def tag_variant(title: str | None) -> str | None:
    """`Lampent [Master Ball]` -> masterBall; no tag or an unknown tag -> None."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", title or "").encode("ascii", "ignore").decode().lower()
    for tag in re.findall(r"[\[(]([^\])]*)[\])]", t):
        v = TAGS.get(re.sub(r"\s+", " ", tag).strip())
        if v:
            return v
    return None


def label(variant: str | None) -> str:
    return LABELS.get(canonical(variant) or "", variant or "Normal")


ORDER = (NORMAL, HOLO, REVERSE, POKE_BALL, MASTER_BALL)


def union(catalog: list | None, found: dict | None) -> list[str]:
    """Variants to offer for a card: the catalog's, plus the ones discovered from price sources (`variants_found`), never an
    invented per-set list. A card with no catalog variants but a found one also keeps `normal` (the base print)."""
    base = list(catalog or [])
    extra = [v for v in (found or {}) if v not in base]
    if not extra:
        return base
    if not base:
        base = [NORMAL]
    return sorted(dict.fromkeys(base + extra), key=lambda v: (ORDER.index(v) if v in ORDER else len(ORDER), v))
