# MTG deck rules (Step 9d)

Written with the user 2026-11-24 (answers to the open questions) and amended 2026-11-26 after a review of the first draft (marked *review* below), **before any code**. Scope of 9d: Commander only. Same three severities as `pokemon-deck-rules.md`: **error** (deck is not "ready"), **warning** (playable, but weak), **info** (advice). Everything is offline: built-in rules + heuristics over catalog data, no external API, no AI classification. Casual play: no ban list, no legality display (Scryfall `legalities` is not stored and not needed).

**Multi-face cards:** the top-level `type_line` of a double-faced card is Scryfall's `A // B` string. Every rule that reads a type or text (commander eligibility, Land, role, tribal) reads the **faces** (`faces[0]` for the front, each face's own `type_line` for Land / MDFC checks) and never assumes which face is the land. Colour identity is the card's own field.

Data already in the catalog (`app/providers/catalog/scryfall.py`): `color_identity`, `keywords`, `oracle_text` (all faces joined), `type_line`, `mana_cost`, `cmc`, `layout`, per-face `faces`. No re-import is needed for 9d.

## 1. Hard rules (errors)

| Rule | Detail |
| ---- | ------ |
| 100 cards | Commander(s) + 99 (or 98 with two partners) = exactly 100, basic lands included. Under or over is an error. The editor saves a deck at any size; the report says `83 / 100`. Only 100 with no other error is "ready". |
| Singleton | One copy per **oracle name** across all prints, foils and languages. Exempt: basic lands (Plains, Island, Swamp, Mountain, Forest, Wastes, and the Snow-Covered ones) cards whose text says a deck can have any number of cards named it (Relentless Rats, Shadowborn Apostle, Persistent Petitioners, Rat Colony, Dragon's Approach, Slime Against Humanity, Hare Apparent, ...), read from oracle text ("any number of cards named"), and *review* capped cards read from "up to <N> cards named" (Seven Dwarves 7, Nazgûl 9): copies up to N are fine, N+1 is an error. Not a hard-coded list; `mtg_rules.json` can add a cap for a card the text read misses. |
| Colour identity | Every card's Scryfall `color_identity` must be a subset of the commander's identity (union of both for a pair). Colourless is always allowed. |
| Commander | At least one eligible commander (section 2). |
| Owned | Every non-basic card in the deck is an owned stack (section 4). |

## 2. Commander eligibility

A card can lead a deck when:

- its type line has **Legendary** and **Creature**, or
- it is a **Planeswalker** whose oracle text says it can be your commander, or
- it is a Legendary Vehicle / Spacecraft with a power and toughness (the current rule); only if the catalog type line shows it, else not offered.

Pairs (*review*, strict, validated as one rule on the pair so picking the second card first cannot save a bad pair as "ready"):

- **Partner** pairs only with another plain Partner (not with "Partner with").
- **Partner with <name>** pairs only with the named card.
- **Friends forever** pairs only with another Friends forever.
- **Doctor's companion** pairs only with a commander whose creature types include Time Lord and Doctor.
- **Choose a Background** pairs only with a Legendary Background enchantment.

A second commander is picked from the cards that legally pair with the first (and the first from those that pair with a chosen second). The deck then has 98 other cards. The identity is the union of both.

The commander picker lists only eligible cards the user owns, with their colour identity. A DFC commander is judged by `faces[0]` (Legendary and Creature on the front face; a back-face-only legend is not eligible), identity from the card field.

## 3. Colour identity and the pool

Source: Scryfall `color_identity` (covers hybrid, symbols in rules text, back faces). The pool for a commander is every owned card whose identity is a subset: for a Black / White commander, black, white, black-white and colourless cards. No card outside the identity is offered, not even as a hint.

Basic land names and what they are (*review*): Plains W, Island U, Swamp B, Mountain R, Forest G, Wastes colourless, and the six Snow-Covered ones (the five coloured + Snow-Covered Wastes) with the same colour as their type. A basic whose colour is outside the identity is an error. Wastes (and Snow-Covered Wastes) is colourless and always allowed. **Colourless commander** (identity empty): only Wastes basics; the pip split has zero coloured pips, so every basic slot is Wastes (no division by zero), and a coloured basic is an error.

## 4. Inventory and reservation (shared with Pokémon)

- A deck slot is filled by **name**: any owned print, foil or language. Which physical stack is chosen follows the Pokémon rule (cheapest / duplicate-first so the user keeps the pretty copy; reservation per stack).
- Pool = stacks of the **Deck cards** kind; a per-request toggle adds **Singles**. **Sealed** and **Slabs** are never used. Stacks reserved by another deck are not offered (shared reservation with the existing deck inventory). *review:* a deck's own reservations do not count as "reserved by another deck" when that deck is edited or regenerated (`deck_cards.reserved_map(exclude_deck=...)` already does this). The **Owned** error fires only when a non-basic card is added by hand or pasted without an owned stack; the generator only picks owned cards.
- Tokens, emblems and art cards never appear (the catalog already leaves them out).
- Double-faced, modal and split cards are one card with the full name `A // B`. A pasted or searched name matches either face.

## 5. Lands

- **Basic lands are free fill**: no ownership needed. Owned basics are used first so the user sees them reserved; the rest are virtual counts (`basic_fill` per type, like Pokémon basic energy).
- The report counts lands (any card with Land in its type line, MDFC lands count as half a land) and shows `37 lands`. Target 36-38 for a 100 card deck: below 34 or above 40 is a warning, nothing is an error.
- Nonbasic lands are judged by colour identity only. **No mana-production parsing in 9d** (fixing quality, Command Tower, fetches, tri-lands): out of scope.
- *review:* a nonbasic is weighed by how many of the commander's identity colours it carries in its own `color_identity` (a land with no identity, e.g. Reliquary Tower or Rogue's Passage, is a colourless utility land). Colourless utility lands are capped (number to agree, section 10) when the pips are tight, so they cannot crowd out coloured sources. Nonbasics in identity are taken in that order, then basics fill the rest by the pip split.

## 6. Reading a card (generator input)

Role buckets from type line + oracle text keywords, plus a hand-checked override file `app/services/mtg_rules.json` (same idea as `trainer_rules.json`). An unknown or text-less card gets no role (left out of role slots, only used as a last filler).

| Role | Read from |
| ---- | --------- |
| Land | type line |
| Ramp | extra mana or lands in play: "add {" or "add one / two / three mana" **in the effect** (after the colon or in a triggered / resolving clause, not in a cost before the colon), "search your library for a ... land card ... put it onto the battlefield", "put a land card ... onto the battlefield", mana rocks (non-land that adds mana). **Not ramp:** a tutor that puts the land into hand (Expedition Map, Sylvan Scrying; fixing / selection, tagged `land fetch`), cost reduction ("spells you cast cost {1} less"), tax or punisher triggers on other players' taps, lands themselves (Land is read first). |
| Draw | "draw a card", "draw N cards", Impulse-style "exile ... you may play", Rhystic-style triggers |
| Removal | "destroy target", "exile target", "deals N damage to target", "return target ... to its owner's hand" (tempo, weaker). **Counterspells** ("counter target spell / ability") are sub-tag `counter` of Removal, shown separately in the report. |
| Sweeper | "destroy all", "exile all", "each creature", "deals N damage to each", "all creatures get -N/-N". **Read before Removal** so a board wipe never counts as single-target removal (Cyclonic Rift is a mass bounce: Sweeper, tempo). |
| Tutor | "search your library for a" any card type or "a card with ...", excluding "basic land" / land searches (those are Ramp or `land fetch`). |
| Recursion | "return ... from your graveyard" |
| Protection | hexproof / indestructible / "protection from" granted, counterspells that save |
| Win-con | big finishers by power, "you win the game", infect, extra combat / turn |
| Creature / Artifact / Enchantment / Instant / Sorcery / Planeswalker | type line (shape of the deck) |

Theme of the commander: keyword overlap between the commander's oracle text + keywords and the pool (tokens, +1/+1 counters, graveyard, artifacts, enchantments, spells matter, lifegain, sacrifice, tribal). Cards that share the theme score higher; the top theme is named in the why-list. Overrides can force a role, mark a card dead or add a theme tag. *review:*

- **Tribal** reads the creature subtypes of the commander's front-face `type_line` (Vampire, Elf, Goblin, Dragon, ...) and matches them against the creature types in the pool, not only oracle text.
- **Negated clauses do not count** as a theme ("Opponents can't gain life" is not lifegain; "your opponents' graveyards" is not self-graveyard). Text read ignores clauses with can't / opponents / each opponent unless the override file says otherwise.
- **Tie between themes:** the theme with the highest total score of pool cards wins; a still tied pick follows a fixed order (tribal, counters, tokens, sacrifice, graveyard, artifacts, enchantments, spells, lifegain). Same inputs, same theme.

## 7. Generation

Flow: user picks a commander (and optional partner), power level, the Singles toggle, a seed. The app builds 1 to 3 candidates (same Regenerate / seed idea as Pokémon: same seed = same deck).

1. Pool = section 3 + section 4.
2. Slot template for 100 (**starting numbers, ask before code**): 1 commander, 36-37 lands, 10 ramp, 10 draw, 8 removal, 3 sweepers, 2-4 tutors (strong only), rest theme / creatures / win-cons. *review:* these are **soft targets** (weights), not walls. A strong on-theme card may take a slot a role card would have had, and a thin pool leaves a target unmet. The why-list always reports a missed target and the reason (`ramp 7 / 10: better theme cards took the slots` or `: not enough owned ramp`).
3. Fill roles by score (role value, theme match, cmc: curve not top-heavy, price for power), then fill the remaining slots by theme score. A card never fills two role slots (a draw-ramp card counts once for its best role, listed in the why-list).
4. Lands: nonbasics in identity first, then basics split by the colour pips of the chosen non-land cards.
5. **Power** (casual / mid / strong, user-set, default mid; no official brackets): strong prefers tutors, fast mana and higher-value cards owned; casual leaves out tutors / fast mana and prefers cheaper cards; mid is between. Derived from price and role mix, no extra data. *review:* price is a rough proxy for power, not a gameplay rating, so it reads one consistent field: the lowest non-foil market price of the name across owned prints (prices drift and vary by print; the value is only compared inside one pool, never shown as power). Missing price = `None`, never 0, and a card with no price is neutral.
6. A candidate that misses role targets with owned cards says so and is still shown (never an empty answer).
7. The why-list names the commander theme, the role counts, the land count, the curve and what was left out. Pokémon ideas that carry over: one-card-away hints, `Not used and why`.

Constants live in `app/services/mtg/mtg_deck.py` / `mtg_proposals.py` (to be created) and are tuned only with the user; the numbers agreed in section 10 are the starting values.

## 8. Thin pool

If the owned in-identity pool cannot reach 100 real cards: fill with free basics (never beyond what the colour-pip split asks for), report `N slots missing` (cards that should have come from roles, not basics), and show **one-card-away hints** (owned-less cards that would fill the weakest role) with an add-to-wishlist button, as in Pokémon. A non-owned card is never put in the deck.

## 9. Not enforced / not built in 9d

- 60-card casual and Limited 40 (later slice).
- Banned list, Game Changers, official Commander Brackets 1-5, Scryfall legalities.
- Mana-production parsing and fixing quality; a mana-base optimiser.
- EDHREC or any external popularity data.
- Companions (Lurrus etc.) and a sideboard; Commander damage / combo detection.
- Deck-vs-deck battle simulation (parked).
- MTG playtest / opening hands (the Pokémon 8c playtest stays Pokémon-only until asked).

## 10. Agreed numbers and fixtures (decided with the user 2026-11-26, before any code)

| Item | Agreed |
| ---- | ------ |
| Lands | Target **37** (36-38 is fine). MDFC land counts **0.5**. Warning below 34 or above 40, never an error. Same for every power level. |
| Role counts (soft targets, every power) | ramp 10, draw 10, removal 8, sweeper 3. **Tutors by power: casual 0, mid 1-2, strong 3-4.** Rest = theme cards / creatures / win-cons. |
| Theme weight | A theme match **beats** a plain role card: an on-theme card scores about **1.5x** a plain role card, so role slots fill from on-theme cards first and plain role cards after. A missed role target is still reported in the why-list. |
| Price bands | **Relative to the pool, no fixed euros**: casual prefers the cheapest 60 % of the in-identity pool, strong prefers the top 40 %, mid is neutral. Price = lowest non-foil market price of the name across owned prints; a card with no price is neutral (`None`, never 0). |
| Regenerate | **Cards only, theme fixed**: the seed changes which near-equal cards are picked; the commander theme is the same every time (same inputs, same theme, section 6). |
| Colourless utility nonbasic lands | Capped at **3** when the pips are tight (3+ colours or heavy pips); see section 5 for the weighing. |
| Charts | Mana **curve** (cmc 0..7+) and **colour pip balance** are in 9d, as simple bar rows in the report. |
| 9d scope | Everything in one slice: rules + validator + manual editor + generator with why-list + wishlist hints. Lives on the game-aware `/decks` page. |
| Sell-leftover flow | Parked (own slice, see below). |

Test fixtures (*review*, `tests/fixtures/`, no live network): a DFC commander, a partner pair, a Partner-with pair, Seven Dwarves, Relentless Rats, Cyclonic Rift, Cultivate, Expedition Map, Command Tower, Reliquary Tower, a colourless commander, a back-face-only legend. They are written first and the parser is built against them.

UI (decided with the user 2026-11-26): `/decks` is game-aware (Magic shows Commander decks, same page and nav); commander picker = searchable list of eligible owned cards (image, name, colour identity, copies; partner as a second step showing only legal pairs); deck page = cards grouped by role / type with qty +/- and an add-card picker (pool in identity) beside a report panel (errors / warnings / info, counts, curve + pip bars, value); generate = pick commander -> options (power, Singles toggle, seed) -> up to 3 candidates with why-list, hints (wishlist button), Regenerate (new seed) and Accept.

**Sell-leftover flow ideas (parked for its own slice, not 9d):** for a 100-card Commander deck listing: commander(s) with an identity label, card count split basic / nonbasic, estimated value, a highlights list of the top 5-8 cards by value, a clean `1 Sol Ring` text list for the listing, optional notes for sleeves / condition / missing cards.

## 11. As built (2026-11-26, `feat/mtg-deck-builder`)

Deviations from sections 1-8 are listed in `decisions.md` "MTG 9d: built decisions": Singles toggle built 2026-11-27 (`decisions.md` "MTG 9d Singles"), strict role-first slots, `fixing` lands (Command Tower) outside the utility cap, no Vehicle commanders (no P/T stored), scoring nudges that still need the user's numbers (`PRICE_BONUS`, `CMC_PENALTY`, `FAST_MANA_BONUS`, `NOISE`, the "tight" definition). Fixtures: `tests/fixtures/scryfall/commander_cards.json` (49 cards incl. every tricky case of section 10) read through `tests/mtg_fx.py`.

