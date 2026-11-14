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

## 10. Proposals v2 (approved 2026-11-14 with the defaults, BUILT 2026-11-14 as 8f B; deviations in 10.3)

### 10.1 What the real pool showed (2077 deck copies, 1037 stacks, deck data complete)
Water / intermediate / mid on the real pool gave three decks with the same four lines (Horsea 4, Seadra 3, Sneasel 4, Weavile 3), 32 Trainers, 14 energy (9 Water + 5 Darkness) and a 65% chance of a Basic in the opening 7. Causes, all in `deck_proposals.py`:
1. **Candidates are the same deck.** Every candidate adds the anchor line, then the other lines in one shared score order until 14 Pokémon; with 4 lines the set is identical, only the order (and the name) differs.
2. **Line score = copies + value + 2.** It rewards bulk and never looks at attacks, HP or reachable energy costs.
3. **Prints are picked by copy count, not by fit.** Sneasel / Weavile exist as Water and as Darkness prints; the builder took the Darkness ones, so a "Water" deck got 5 Darkness energy. Type matching is per name (any print), not per chosen card.
4. **Trainers are filler.** After the Pokémon, the remaining slots (minus 10-14 energy) are filled in kind order then name: 32 Trainers (range 20-26), including dead cards: Team Rocket's Giovanni x4 (needs Team Rocket's Pokémon), Mela (Fire), Tulip (Psychic), Fantina (Lost Zone), Tyme (a guessing game). No roles (draw, search, switch), no count of search for the evolution lines.
5. **Fixed shape.** Always 14 Pokémon, no ratio per archetype, no attack reachability, so only 8 Basics (65% Basic opening) still counted as "Playable".
6. **Missing lines are silent.** 32 evolved names have no pre-evolution in the pool (Masquerain without Surskit, Palafin without Finizen...); the user never learns they are one card away.
What already works and stays: evolution lines match by exact name across sets (Horsea from one set, Seadra from another), copies of one name can come from several prints (2 + 2), the 4-by-name limit counts all prints together, the 8b report and 8c odds as the final gate.

### 10.2 Rules for v2
- **Names:** evolution = exact `evolves_from` name chain. An owner-named Pokémon (Erika's Bellsprout, Team Rocket's Nidorino, Misty's Staryu) is a different name from the plain one: it needs its owner-named evolution, a plain Weepinbell cannot evolve from it, and the 4-copy limit counts them separately. Fossil pre-evolutions (Cranidos from a Fossil Item) are not treated as a Basic line (listed as a hint only).
- **Prints:** per name, rank the owned prints by fit (type = deck type, HP, best attack damage per energy, reachable cost, regulation mark, then more copies); use the best print first and top up with the others, so 2 + 2 of two prints is allowed when one print has fewer than the wanted copies. A print whose type is not the deck's type (or Colorless) is not used.
- **Types:** one energy type + Colorless. A second type only for mid / strong power, and only when the second type's cards form a complete line.
- **Lines:** a line is scored by completeness (4-3-2 / 3-2 / 4-3 / 4 Basics), its best attacker (damage per energy, cost <= 3 for beginner / intermediate), HP and abilities. Level caps stay (beginner Basics only, intermediate up to Stage 1, advanced Stage 2).
- **Archetypes** (the three candidates must differ by main line AND shape): *Evolution engine* (main line at full ratio + a support line, 12-16 Pokémon, 10-12 energy), *Basic beatdown* (6-8 cheap strong Basics, 12-14 energy, no Stage 2), *Balanced* (two lines of the theme, 13-15 Pokémon). A main line already used by an earlier candidate is skipped when another one exists.
- **Trainers:** 20-26, 1-4 copies each, never more distinct cards than needed. Roles read from `trainer_type` + `effect_text` (offline keywords): draw / supporter, search (Basic / Evolution / Energy), switch, recovery, energy acceleration, tool, stadium. Budget per role (about 6-8 draw+search, 2-4 switch, 2-4 recovery, 0-2 stadium, 0-2 tool); search for Evolutions only when the deck has evolution lines. **Dead-card filter:** a Trainer whose text needs something the deck lacks is not chosen (owner-name Pokémon, a specific energy type, Lost Zone count, a Rule Box, ...); a one-off niche card never fills a slot a role card could take.
- **Energy:** split by the chosen attackers' costs (as now), 10 / 12 / 14 chosen with the 8c odds; Basic opening must be >= 90% or the candidate adds Basics, otherwise it is dropped / flagged.
- **Why:** each candidate shows plain bullets ("Squirtle line 4-3-2, main attacker Blastoise 150 for 3 energy", "7 draw / search Trainers", "1 type: 12 Water energy") and a balance line (Pokémon / Trainer / Energy vs the ranges).
- **One card away:** lines the pool misses by one card are listed beside the candidates ("Masquerain needs Surskit") with an add-to-wishlist button; never used inside a candidate.
- **Scale:** index the pool once (O(n)), cap the lines considered (best 40), no database calls inside the builder; deterministic output.

### 10.3 As built (deviations from 10.2)
- **Code:** `services/deck_proposals.py` (lines, prints, archetypes, odds gate, why, hints) and `services/deck_trainers.py` (roles, dead-card filter, budgets). The report (8b) and odds (8c) stay the final judge; candidates are scored (ready, Basic opening >= 90%, odds, fewer warnings).
- **Second type:** NOT built; every proposal is mono type + Colorless (also for mid / strong). Add it only if the user asks.
- **Shapes:** Pokémon target 18 / 20 / 19 (evolution / beatdown / balanced), Trainers 20-26, energy 12-16, the rest of the 60 is energy. "Extra Basics" (+2 / +4) are tried when the opening odds are under 90%, never past 20 Pokémon, so a line-heavy deck can stay under the gate (14 Basics give about 86%, 16 about 90%): it is then still shown, with the odds in the verdict.
- **Cards used by an earlier candidate** are put last when filling the next one, so the three decks do not all share the same support cards (clashes are still listed).
- **Trainer roles** count real draw / search / switch / recovery / tool / stadium cards, including the filler picked by quality; unclassified Supporters are last.
- **Hints:** up to 10, most copies first, filtered to the theme type when the theme is a type; the page adds the missing card (newest English print) to the wishlist.

## 11. Proposals v3 (2026-11-15, from the user's check of v2 on real data; built on `feat/proposer-v3`)
User feedback: generation "sticks to one deck": almost always one colour, few evolutions, weak choice of how many Pokémon and which lines.
- **Types per candidate:** with no type theme (empty / name / keyword) the top 3 supplied types are all considered and candidates are spread across them (a plan on a type already used loses score); an explicit type theme stays mono.
- **Second type (reverses 10.3 "not built"):** a *Two-type engine* candidate uses type A + type B only when B has a complete evolution line (>= 2 stages, >= 2 copies of each); never at beginner level and never with an explicit type theme. Energy split by attack costs of both types.
- **Plans:** per type and archetype the top 2 main lines are plans; greedy pick by score minus penalties (same type -3, same archetype -2, same main root -10), so the 3-4 returned candidates differ in type, shape and main line.
- **Pokémon count** is not fixed: each archetype tries (count, extra Basics) options in preference order (evolution 16 / 18 / 14, beatdown 18 / 20 / 16, balanced 17 / 19, two-type 17 / 19) and stops at the first that is ready and has Basic opening >= 90%, else keeps the best by the v2 score.
- **Evolution engine** adds up to 3 evolution lines (main + 2 supports, different roots) before filling Basics.
- **Trainers:** the engine shape gets +2 search/draw slots (evolution search first); everything else as 10.2.
- **Variation:** `seed` (default 0 = no noise, deterministic). A seed > 0 adds a per-plan noise (up to 2 score points, derived from `seed` + plan key, so the same seed gives the same decks); the page's Regenerate button sends a new seed.
- **All cards view:** per candidate "See all cards" shows Pokémon, Trainer, Energy sections, one tile per distinct card with ×N; Basic energy tiles use the newest English Basic <Type> Energy image of the catalog (text tile when none).
