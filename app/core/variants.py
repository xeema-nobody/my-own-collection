"""Variant vocabulary (one map, backend side; labels for the UI live in web/src/lib/variants.ts).

Canonical keys: normal, holofoil, reverseHolofoil, pokeBall, masterBall. Catalog sources sometimes
spell the reverse print `reverse` (TCGdex flag); `canonical()` folds that onto `reverseHolofoil`.
"""

NORMAL, HOLO, REVERSE, POKE_BALL, MASTER_BALL, ENERGY = "normal", "holofoil", "reverseHolofoil", "pokeBall", "masterBall", "energy"
LABELS = {NORMAL: "Normal", HOLO: "Holo", REVERSE: "Reverse Holo", POKE_BALL: "Poké Ball", MASTER_BALL: "Master Ball", ENERGY: "Energy"}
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
        "master ball": MASTER_BALL, "masterball": MASTER_BALL,
        # Ascended Heroes (me2pt5) titles: `Raichu [Ball] #56` (Poké Ball pattern), `Raichu [Energy] #56` (Energy pattern)
        "ball": POKE_BALL, "energy": ENERGY}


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


ORDER = (NORMAL, HOLO, REVERSE, POKE_BALL, MASTER_BALL, ENERGY)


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


# Sets that print Poké Ball / Master Ball reverse patterns of their base cards. PriceCharting-verified 2026-12-08 by sampling a
# common per recent set (sv3pt5 ... me6): only these three list `[Poke Ball]` / `[Master Ball]` prints. Add a set here when a new one
# appears (check with POST /api/cards/{id}/find-variants on a common). Keys are catalog set ids without the game prefix.
BALL_SETS = frozenset({"sv8pt5", "rsv10pt5", "zsv10pt5"})   # Prismatic Evolutions, White Flare, Black Bolt


def with_set_variants(catalog: list | None, set_id: str | None) -> list[str]:
    """Catalog variants plus Poké Ball / Master Ball for a card of a BALL_SETS set that has a reverse print (the patterns exist
    for those cards; ex / full-art cards without a reverse do not get them). Cards elsewhere are untouched."""
    base = list(catalog or [])
    if (set_id or "").split(":")[-1] not in BALL_SETS or REVERSE not in {canonical(v) for v in base}:
        return base
    return union(base, {POKE_BALL: None, MASTER_BALL: None})


# Ascended Heroes (me2pt5): its catalog source lists no variants at all, but PriceCharting (verified 2026-12-09 on Raichu #56) has a
# plain print plus `[Ball]` and `[Energy]` pattern prints for the commons / uncommons. Static default so they can be picked before
# "Find variants" has run; discovery from the search page (tags above) still adds whatever else exists.
PATTERN_SETS = {"me2pt5": ((POKE_BALL, ENERGY), frozenset({"Common", "Uncommon"}))}


def with_pattern_variants(catalog: list | None, set_id: str | None, rarity: str | None) -> list[str]:
    """Catalog variants plus the pattern prints of PATTERN_SETS for a card of that rarity (a card with no variants starts at `normal`)."""
    rule = PATTERN_SETS.get((set_id or "").split(":")[-1])
    if not rule or rarity not in rule[1]:
        return list(catalog or [])
    return union(list(catalog or []) or [NORMAL], {v: None for v in rule[0]})


def effective_variants(card: dict) -> list | None:
    """The prints a catalog card has: stored catalog variants + the ones found at price sources + static set patterns (BALL_SETS,
    PATTERN_SETS). None = the card carries no variants at all. Used by the card API and by valuation (a no-variant price slot
    is the base print's, so a pattern print must see the pattern list, not just the stored one)."""
    v = card.get("variants")
    if card.get("variants_found"):
        v = union(v, card["variants_found"])
    set_id = (card.get("set") or {}).get("id") or card.get("set_id")
    if v:
        v = with_set_variants(v, set_id)
    pat = with_pattern_variants(v, set_id, card.get("rarity"))
    return pat if (pat or v is not None) else None


# Words that name a print in a sold-listing title / search query (alt.xyz). `energy` alone is a card word, so it is only a print
# when it is followed by `pattern` / `reverse` or preceded by `reverse`.
SEARCH_WORDS = {REVERSE: "Reverse", POKE_BALL: "Reverse Poke Ball", MASTER_BALL: "Master Ball", ENERGY: "Reverse Energy"}
TITLE_PATTERNS = {
    MASTER_BALL: r"master\s?ball",
    POKE_BALL: r"(?:poke|pok\u00e9)\s?ball",
    ENERGY: r"energy\s+(?:pattern|reverse)|reverse\s+energy",
    REVERSE: r"reverse(?:\s+holo(?:foil)?)?",
}


def title_variant(title: str | None) -> str | None:
    """The print a sold-listing title names (`... Poke Ball Pattern ...` -> pokeBall), None for the base print. Ball / energy
    patterns win over a plain `Reverse` (`Reverse Poke Ball`)."""
    import re
    t = title or ""
    for v in (MASTER_BALL, POKE_BALL, ENERGY, REVERSE):
        if re.search(rf"\b(?:{TITLE_PATTERNS[v]})\b", t, re.I):
            return v
    return None


def row_variant_filter(selected: str | None) -> dict | None:
    """Mongo filter on a stored `variant` for the print selected on the card page: the base print takes rows with no variant or
    a base one (normal / holofoil), another print only its own rows (reverse is also stored as `reverse`). None = no filter."""
    if selected is None:
        return None
    v = canonical(selected)
    if v in BASE_PRINT:
        return {"$in": [None, NORMAL, HOLO]}
    return {"$in": [v, *[a for a, c in ALIASES.items() if c == v]]}
