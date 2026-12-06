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
