# Pokémon deck rules (Step 8)

Written with the user 2026-11-13. These are the rules the deck editor (8b) enforces and the playtest (8c) reuses. Casual decks: no rotation / regulation-mark check unless the user asks. Everything is offline (built-in rules + heuristics over catalog data, no external API).

Three severities: **error** (deck is not "ready"), **warning** (playable, but weak), **info** (advice, never "fix this").

## 1. Hard rules (errors)

| Rule | Detail |
| ---- | ------ |
| 60 cards | Cards + basic energy counts = 60. The editor lets the deck be saved at any size; the report says `47 / 60`. Only a 60-card deck is "ready" (needed by 8c and 8e). |
| Max 4 copies by name | Counted by **card name across all prints and sets** (4 Pikachu total, whatever the set). Basic energy is unlimited. |
| At least one Basic Pokémon | Otherwise the deck cannot start. |
| ACE SPEC | Max 1 ACE SPEC card in the whole deck (subtype `ACE SPEC`). |
| Radiant | Max 1 Radiant Pokémon in the whole deck (subtype `Radiant`). |
| Prism Star | Max 1 copy per name of any Prism Star card (subtype `Prism Star`). |
| Cards must exist | A deck lists only stacks that exist in Deck cards, within their quantity (see 3). |

"Name" for the 4-copy rule is the card name as printed; Pokémon with different names but the same species are different names. Trainers with the same name but different text (reprints) count as one name.

## 2. Evolution lines (warnings, soft)

- A line is matched **by name through `evolves_from`**, never by set: the Basic can come from set XXX, the Stage 1 from YYY, the Stage 2 from ZZZ. Cross-set lines are normal and count as one line.
- Flag (warning): a Stage 1 with no Pokémon of the card it evolves from in the deck; a Stage 2 with no Stage 1 (and no Basic of the line when the Stage 1 is missing).
- Info only: ratio hints (e.g. "3 Stage 2 but 2 Basics of the line"), and the "Rare Candy / Stage-skip" note. These never say "fix this".
- **Use the cards we have.** The goal is to use as many of the user's cards as possible, not to build the perfect deck. So: a missing line part is a warning, not an error; Rare Candy is not assumed to exist; Stage 1 / Stage 2 cards left unused simply show as "unused in this deck", not as a problem.

## 3. Cards from the inventory

- Only cards in Deck cards can go in a deck (energy excepted, see 4).
- **Reserved, not moved:** a deck lists `{stack, quantity}` entries. A stack with 4 copies can split across decks (3 in A, 1 in B). `free = quantity - reserved across all decks`; a deck cannot take more copies than are free (its own reservation excluded).
- Dissolving a deck frees its cards. A deck that is sold consumes them (8e).
- Reducing a stack's quantity below what decks reserve is refused.

## 4. Energy

- **Basic energy is virtual:** each deck declares a count per type (Grass, Fire, Water, Lightning, Psychic, Fighting, Darkness, Metal; Fairy / Dragon only for old cards). It is part of the 60.
- **Special Energy** is a normal card: it comes from the inventory (if scanned) and obeys the 4-copy rule.

## 5. Game basics (used by 8c, shown in the report)

- Opening hand: **7 cards**; **6 Prize cards** set aside after the hand.
- **Mulligan (official):** a hand with no Basic is shown, shuffled back, and a new 7 are drawn until there is a Basic. In a solo test the app only counts the mulligans (the opponent's extra draw is noted, not simulated).
- First turn: the player who goes first does not draw (8c follows this: turn 1 has no draw, **Next turn** draws from turn 2).
- Prize take, hand and bench limits are not enforced (the playtest lets you take a Prize or discard freely; no board, only the zones hand / deck / discard / prizes).
- **Opening odds (8c):** a Monte-Carlo run of simulated openings feeds the report. "Basic in opening hand" is measured on the first 7 cards, before any mulligan; "energy by turn 2" counts the final hand plus the one card drawn on turn 2 (Prizes set aside first); basic energy (virtual) and Energy cards both count. Thresholds: Basic < 80% warning, < 90% info; energy by turn 2 < 70% warning.

## 6. Cohesion report (8b)

Always: a plain verdict line, e.g. "Playable, beginner-friendly, 3 weak slots, missing a Stage 1".

1. **Rule violations** (section 1): errors.
2. **Type balance:** Pokémon / Trainer / Energy counts against heuristic ranges (about 12-20 Pokémon, 20-30 Trainers, 8-16 energy); warnings only.
3. **Energy vs attack costs:** energy types in the deck against the types the attacks need (colourless is flexible); warn when a Pokémon's attack type has no or too little energy. Needs `attacks.cost` from the catalog import.
4. **Dead / weak cards:** evolution without its line, Pokémon with no matching energy, duplicate Stadiums / Tools beyond a sensible count; listed as "weak slots".
5. **Fill with what we have:** by default the report only suggests **swaps from the free inventory** (e.g. "Add the free Charmeleon (Set YYY) to complete the line"). It never suggests buying. An optional "allow missing cards" switch adds a cheapest-fill list with a wishlist link; it is off by default.

## 7. Level and power (user-set, app suggests)

- **Level** (beginner / intermediate / advanced): suggested from complexity: Basics only and simple attacks = beginner; evolution lines and some abilities = intermediate; Stage 2 lines, several abilities / conditional text = advanced.
- **Power** (casual / mid / strong): suggested from the count of rule-box Pokémon (EX / V / VMAX / GX / ex) and the total card value.
- The app only suggests; the user's chosen values are stored and win.

## 8. Not enforced

Rotation / regulation marks, banned lists, tournament formats, deck-size variants (Standard 60 only). May be added later if the user asks.

## 9. Proposals (8d)

The app builds candidate decks from the **free** inventory cards; it only proposes, nothing is stored or reserved until the user accepts one.

- **Theme** (free text, optional): an energy type (`Fire`: Pokémon of that type, Colorless as support), a Pokémon name (`Charizard`: lines containing it) or a keyword on name / subtypes (`VMAX`). Empty = the best supplied type.
- **Level caps:** beginner = Basics only, no abilities; intermediate = up to Stage 1; advanced = Stage 2 allowed. **Power caps:** casual = no rule-box Pokémon; mid = at most 3; strong = unlimited and higher-value lines first.
- **Build:** a line needs its Basic in the pool; the anchor line first (candidate k anchors on the k-th best line, so candidates differ), then other lines of the theme up to about 14 Pokémon; Trainers by Supporter > Item > Tool > Stadium (Tool / Stadium max 2); all section 1 rules hold; the rest is basic energy split by the attack costs (min 4 per needed type). A thin pool just gets more energy and the report says so.
- **Energy count:** 10 / 12 / 14 are tried and scored with the 8c odds (Basic opening, energy by turn 2) and the report; the best one is kept.
- **Shared pool:** each candidate is built from the whole free pool, so two may want the same single copy; those stacks are listed as clashes. Accepting one reserves its copies, a later accept that no longer fits is refused (409) with the card named.
