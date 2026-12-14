"""Constants of the MTG Commander deck builder (Step 9d). Agreed with the user 2026-11-26 (docs/mtg-deck-rules.md
section 10); tuned only with the user."""

DECK_SIZE = 100
LAND_TARGET = 37                 # 36-38 is fine
LAND_USUAL = (36, 38)
LAND_WARN = (34, 40)             # below / above = warning, never an error
MDFC_LAND = 0.5                  # a modal spell // land counts half a land
ROLE_TARGETS = {"ramp": 10, "draw": 10, "removal": 8, "sweeper": 3}   # soft targets, same for every power
TUTORS = {"casual": (0, 0), "mid": (1, 2), "strong": (3, 4)}          # (min, max) tutor slots by power
THEME_WEIGHT = 1.5               # an on-theme card scores this much times a plain role card
PRICE_CASUAL_BELOW = 0.60        # casual prefers the cheapest 60 % of the pool, strong the top 40 %, mid is neutral
PRICE_STRONG_ABOVE = 0.60
UTILITY_CAP = 3                  # colourless utility nonbasics when the pips are tight
UTILITY_CAP_LOOSE = 5            # when they are not
TIGHT_COLOURS = 3                # tight = this many identity colours or more ...
TIGHT_PIPS = 40                  # ... or this many coloured pips in the deck
POWERS = ("casual", "mid", "strong")
PRICE_BONUS = 0.15               # power nudge from the price band (casual cheap half, strong expensive part)
CMC_PENALTY = 0.04               # per mana value above 3, so the curve is not top-heavy
FAST_MANA_BONUS = 0.30           # strong prefers fast mana and tutors
NOISE = 0.15                     # seed > 0 (Regenerate) swaps near-equal cards: score x (1 +- NOISE)
