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

## 12. Proposals v4 (2026-11-15; D1 BUILT 2026-11-15 on `feat/proposer-v4a`, D2 BUILT 2026-11-15 on `feat/proposer-v4b` (12.11, 12.12), D3 BUILT 2026-11-15 on `feat/proposer-v4c` (12.13, 12.14), D4 BUILT 2026-11-15 on `feat/proposer-v4d` (12.15, 12.16), E BUILT 2026-11-16 on `feat/proposer-v4e` (12.17, 12.18), F BUILT 2026-11-16 on `feat/proposer-v4f` (12.19, 12.20), G BUILT 2026-11-16 on `feat/proposer-v4g` (12.21, 12.22), H BUILT 2026-11-16 on `feat/proposer-v4h` (12.23, 12.24), I BUILT 2026-11-17 on `feat/proposer-v4i` (12.25, 12.26), J BUILT 2026-11-17 on `feat/proposer-v4j` (12.27, 12.28))
Trigger: real proposals (intermediate / mid and advanced / strong on the real pool) had `Rusted Shield` x2 in all six decks with no Zamazenta V, `Mega Signal` x4 without a Mega ex, the same 26 Trainers in every candidate, 12 mostly weak Supporters (Katy, Roxanne, Ilima, Kamado...), no Boss's Orders and a self-harming Stadium (Gravity Mountain with Stage 2 lines). User answers: better parser + a curated override file (no AI), best cards available (never dead filler), play style derived from the archetype, all four areas in slices D1 to D4. This section is D1 in detail (built, see 12.10); D2 to D4 are outlined and get their own detail with the user before they are built.

### 12.1 Slices
- **D1 Trainer relevance:** requirements, live targets, anti-synergy, ranking by usefulness, "left out and why".
- **D2 Archetype plans and draw quality:** per-shape Trainer budgets, Supporter caps, unconditional draw first.
- **D3 Pokémon choice:** attack effects, Abilities, retreat / weakness / Prize cost, lines that share a plan, no junk Basics.
- **D4 Special Energy and acceleration:** owned Special Energy, accel cards, energy count sized around them.

### 12.2 Reading a Trainer (D1)
Each Trainer is parsed from `effect_text` into three parts; a curated file `app/services/trainer_rules.json` (keyed by exact card name, hand-checked) overrides the parser where the text is ambiguous.
- **requires** (the deck must contain it, else the card is dead and never chosen):
  - a named Pokémon: "The **Zamazenta V** this card is attached to", "Pikachu ex", "Zacian V", "'Espeon' or 'Umbreon' in its name", "Hisuian" in the name;
  - a subtype: Pokémon V / VSTAR / VMAX / ex / Mega / Tera / Ancient / Future / Radiant (VMAX needs a VMAX, a V is not enough);
  - an owner: Team Rocket's / N's / Marnie's / Arven's / Hop's... Pokémon (all of the owner's Pokémon needed for an "all in play" card such as Anthea & Concordia);
  - a type: `{F} Pokémon`, `{W} Energy`, "Dragon Pokémon" as a target (an attack bonus against a type is a bonus, not a requirement);
  - a stage / kind: Evolution, Stage 2 (Rare Candy), Basic with 70 HP or less (Buddy-Buddy Poffin), Fossil Pokémon (Fossil Items), a Pokémon without a Rule Box;
  - a zone or state the deck cannot produce on purpose: Lost Zone count, "Wyndon Stadium in play", "Prize cards remaining" counts, "your Pokémon were Knocked Out last turn" (timing cards stay allowed but ranked low, see 12.4).
- **targets:** the Pokémon the card acts on (the holder of a Tool, the Pokémon searched or healed). Targets are resolved against the deck's Pokémon: `live_targets` = number of copies that match. `live_targets = 0` = dead.
- **effect:** roles with a value: draw, search_pokemon / search_evo / search_energy / search_trainer, switch (own), gust (Boss's Orders type), recover, accel, heal, tool, stadium, damage_boost, disruption, setup (Rare Candy, evolution search).

### 12.3 Live use and sizing (D1)
- **Tools:** a Tool needs a live holder: either generic (Rescue Board, Air Balloon, Defiance Vest: any Pokémon) or its named / subtype / type target present. A generic Tool is only worth a slot when the deck has an attacker or a Pokémon that needs the effect (retreat tools for 2+ energy retreat Pokémon). A Tool never takes more copies than it has live targets (Rusted Shield with 0 Zamazenta V = 0 copies; with 1 copy of Zamazenta V = 1 copy).
- **Search cards scale with their targets:** Poffin counts the deck's Basics with 70 HP or less (< 4 = at most 1 copy; >= 6 = up to 3); Arezu / Jacq / Brock's Scouting / Timer Ball count Evolutions (no Rule Box for Arezu); Rare Candy needs a Stage 2 line and counts its Stage 2 copies; Mega Signal needs a Mega ex; Fossil Items need their evolution; "Search for a Supporter / Trainer" cards need that many support targets; Great Ball / Ultra Ball / Poké Pad / Dusk Ball are generic and always live.
- **Energy cards and accel:** `search_energy` / `accel` for a type need that type; Electric Generator needs {L} Pokémon, Misty's Vitality needs {W}, Melony needs {W} + V.
- **Stadiums:** a Stadium is live when it helps (its target or effect applies to the deck) and not when it hurts the deck.

### 12.4 Anti-synergy, rank and ties (D1)
- **Hurts the deck itself (dead or heavy penalty):**
  - Gravity Mountain (-30 HP to every Stage 2, yours too) when the deck has Stage 2 Pokémon;
  - Nighttime Mine when the deck has Tera Pokémon; Team Rocket's Watchtower when {C} Pokémon with Abilities are in the deck;
  - Dark Bell and Lake Acuity style symmetric effects when the deck's own colours are the target;
  - Repel / Crushing Hammer / Pokémon Catcher are coin or one-sided disruption: allowed, ranked below equivalent unconditional cards (Boss's Orders beats Pokémon Catcher and Shauntal).
- **Rank by value, not by copies owned:** rank = role value + live-target bonus + archetype fit (12.5, D2) - penalties for coin flips, guesses, "ends your turn", opponent-prize conditions and own-prize conditions. Copies owned only break exact ties.
- **Never filler:** a card is added only if it has a live role. Leftover slots go to the best remaining live cards; if fewer than 20 Trainers have a live role the deck gets fewer Trainers and the difference goes to Basics / energy (never to junk), and the candidate says so ("only 14 Trainers had a use in this deck").
- **Pool-size honesty:** what was left out and why is returned per candidate (`left_out: [{name, reason}]`), shown in the page as "Not used and why" (examples: "Rusted Shield: needs Zamazenta V", "Mega Signal: needs a Mega Evolution ex", "Gravity Mountain: hurts your Stage 2 lines").

### 12.5 Trainer plan per archetype and draw quality (D2, outline; agreed numbers in 12.11)
| Archetype | Core (draw / search) | Gust | Switch | Accel / recovery | Tool / stadium |
| --- | --- | --- | --- | --- | --- |
| Evolution engine | 9-11 incl. Evolution search, Rare Candy when a Stage 2 line exists | 1-2 | 2-3 | 1-2 | 1-2 live tools, 0-1 stadium |
| Basic beatdown | 7-9 incl. Basic search | 2 | 2 | accel 2-4, energy recovery 1-2 | damage-boost Tools / Items on the main attacker |
| Balanced / two-type | 8-10 | 1-2 | 2-3 | 1-2 | 1-2 |
- **Supporters:** 8-10 total (the game allows one per turn). At most 2 "shuffle hand" draws, at most 1 turn-ending one (Katy, Kamado), at most 1 conditional one (Roxanne, Acerola's Mischief, Mela, Team Rocket's Archer); coin-flip or guess cards only as a last resort.
- **Unconditional draw first:** Professor's Research, Lillie's Determination / Lillie, Iono-type shuffle draws, Arven-type search; Items 14-18 (Ultra Ball, Great Ball, Poffin, Night Stretcher, Switch...), 3-4 copies of the best search, 1-2 of the rest.
- **Candidates differ by shape**, so the three decks stop sharing one Trainer list.

### 12.6 Pokémon choice (D3, outline)
Count attack effect text (self-damage, discard energy, "can't attack next turn", bench damage, status), Abilities (draw, accel, damage) with a value, retreat cost, weakness against the deck's likely opponents (the common types in the pool as a proxy), Prize liability (ex / V / VMAX gives 2 / 3 Prizes: fine for power mid / strong, penalised at casual), and line synergy (lines of the same type, shared support cards, shared evolution search). A Basic with no useful attack or Ability is not filler (Skwovet x4, Wo-Chien) unless the deck needs Basics for the opening odds, and then the best Basics by role are used.

### 12.7 Special Energy and acceleration (D4, outline)
Owned Special Energy cards join the energy pool (Double Turbo, Jet, Mist, Boomerang-type); a type that is accelerated (Electric Generator, Misty's Vitality, Melony, Professor Sada's Vitality, N's PP Up) needs enough of that Basic energy and fewer copies overall; Basic energy count stays 10-16 total including Special Energy. Special Energy with a harmful clause for the deck is dead (e.g. "Prism" types the deck does not have).

### 12.8 Tests and data (D1)
- Real-card fixtures from the user's pool under `tests/fixtures/trainers.json` (name, kind, `effect_text`), including: Rusted Shield, Rusted Sword, Light Ball, Moon & Sun Badge, Farewell Bell, Box of Disaster, Mega Signal, Poffin, Arezu, Jacq, Rare Candy, Gravity Mountain, Nighttime Mine, Team Rocket's Watchtower, Katy, Roxanne, Ilima, Tyme, Pokémon Catcher, Crushing Hammer, Electric Generator.
- Golden tests: Rusted Shield with no Zamazenta V is dead; with 1 Zamazenta V it takes at most 1 copy; Mega Signal needs a Mega ex; Gravity Mountain dead with Stage 2 lines; Poffin copies follow the count of low-HP Basics; no candidate contains a card with `live_targets = 0`; a thin pool yields fewer Trainers with the explanatory line; same input = same output.
- Property test (Hypothesis): for any deck the proposer returns, every Trainer has at least one live target.
- The curated file is data-only (JSON), validated on load (unknown role names fail the test suite).

### 12.9 Not changed
Hard rules (section 1), the 8b report, the 8c odds gate (Basic opening >= 90%), seeds and Regenerate, the "see all cards" view, one-card-away hints. Hints get a second kind in D2: "add Boss's Orders / Ultra Ball" when the pool lacks a role the archetype wants (wishlist button, like the Pokémon hints).

### 12.10 D1 as built (deviations from 12.2-12.8)
- **Code:** `services/deck_trainers.py` (parser, `DeckView`, `live_targets`, `max_copies`, `score`, `pick`) + `services/trainer_rules.json` (hand-checked overrides: Gravity Mountain, Nighttime Mine, Team Rocket's Watchtower, Moon & Sun Badge, Buddy-Buddy Poffin, Rare Candy, Iono, Professor's Research, Team Rocket's Transceiver; any field given replaces the parser's). Predicates are short strings (`named:Zamazenta V`, `sub:V`, `mega_ex`, `basic_hp<=70`, `stage2`, `evolution+no_rule_box`, `owner:Team Rocket`, `type:Fire`...), validated on load: an unknown field / role / predicate / penalty raises `ValueError` (`validate_rules`, tested).
- **Rank:** best core role (draw capped at 7, evolution search 5, search 4, Rare Candy 5) + a fifth of the other roles + 0.1 per live target (narrow cards) - penalties (coin 3, ends turn 6, conditional 5, timing 3, Prize-count 3, shuffle hand 1; a coin-flip draw is halved). Copies owned only break ties. A card scoring under 1.0 is **weak** and never admitted (Katy, Roxanne, Ilima, Crushing Hammer, Jubilife Village, Lumiose City); this replaces "last resort" for those. Boss's Orders beats Pokémon Catcher / Shauntal by score.
- **Cards with no `effect_text` are left out** ("no card text yet", with the Settings > Catalog > Deck data hint): their use is unknown, and an unverifiable card is not a live one. A pool with no deck data therefore gets few Trainers.
- **New role budget `gust` (2 slots)** so Boss's Orders type cards take their own slot instead of competing with draw.
- **Variety:** Trainers an earlier candidate used rank 0.5 lower (never admits a dead card), so the three lists differ (Jaccard about 0.4-0.5 on the real pool).
- **Thin pool:** fewer Trainers; the rest of the 60 goes to Basic energy; the `why` list says "Only N Trainers had a use in this deck".
- **Not built (stays for D2/D3):** retreat-cost aware tools (the deck entries carry no retreat data, so Rescue Board / Air Balloon count as generic tools); Supporter caps and draw-quality ordering (12.5): weak-but-live Supporters (Kamado, Kofu, Youngster, Surfer, Shauntal) can still fill a slot; Lake Acuity style symmetric effects.
- **Tests:** `tests/test_deck_trainers.py` (golden cards from `tests/fixtures/trainers.json`, real texts; Professor's Research and Iono hand-written), Hypothesis property test, rules-file validation. `hypothesis` is a dev dependency (`pyproject.toml`, and in the pytest command in CLAUDE.md).
- **UI:** each candidate has a collapsible "Not used and why (N)" list (`left_out: [{name, reason}]`).

### 12.11 D2 rules, agreed with the user (2026-11-15, before any code)
- **Supporters:** total 8-10 per deck (Evolution engine 10, Basic beatdown 8, Balanced 9; a ceiling, a thin pool gets fewer, never filler). Hard caps inside `pick`: at most 2 shuffle-hand draws, 1 turn-ending, 1 conditional. Coin-flip and guess cards stay out (weak / dead as in D1). Copies per name stay 3 (4 for the best search Item).
- **Per-archetype budgets (ceilings, midpoint of 12.5):**
  | Archetype | core (draw / search / setup) | gust | switch | accel | recover | tool | stadium |
  | --- | --- | --- | --- | --- | --- | --- | --- |
  | Evolution engine | 10 (+ Rare Candy / evolution search inside it) | 2 | 3 | 1 | 1 | 2 | 1 |
  | Basic beatdown | 8 (Basic search inside it) | 2 | 2 | 3 | 2 | 2 (damage boost first) | 0 |
  | Balanced / two-type | 9 | 2 | 3 | 1 | 1 | 2 | 1 |
  `heal` keeps 1 slot. The candidate's shape picks the table row, so the three candidates stop sharing one Trainer list.
- **Unconditional draw first:** within the core budget, rank puts unconditional draw (Professor's Research, Lillie's Determination, Iono-type) and Arven-type search ahead of anything with a penalty. Items 14-18 overall; the best search Item (Ultra Ball / Poffin / Night Stretcher class by score) up to 4 copies, other cards 1-2 unless their role is core.
- **Discard-hand draws are weak:** new penalty `discard_hand` (draw that discards the hand or pays with it: Kamado, Kofu, Youngster, Surfer, Shauntal) so they fall under the 1.0 floor and appear in "Not used and why". One curated override per card where the parser cannot see it.
- **Retreat data:** deck entries carry `retreat` (cost count) so Rescue Board / Air Balloon-type Tools are live only with Pokémon of retreat 2 or more, and take copies = number of such Pokémon (max 2); with none they are left out ("no Pokémon with a retreat cost of 2 or more").
- **Hints (second kind):** when a role budget the archetype wants (core / gust / switch) ends with empty slots and the catalog holds a known staple the user does not own (Boss's Orders, Ultra Ball, Switch, Nest Ball...), the candidate returns a hint `{kind: "trainer", name, role}` and the page shows it with the wishlist button, like the Pokémon one-card-away hints.
- **Tests:** golden per archetype budget (each row's ceilings respected, rows differ), Supporter caps, discard-hand cards left out, retreat tools, determinism (same seed = same output), Hypothesis property: no deck breaks the Supporter / budget caps and every Trainer keeps a live target.
- **Not in D2:** Pokémon choice (D3), Special Energy and acceleration sizing (D4).

### 12.12 D2 as built (deviations from 12.11)
- **Code:** `deck_trainers.PLANS` (per archetype, `plan_for`: the two-type engine plans as balanced), `SUPPORTER_CAPS`, `ITEM_MAX`, `STAPLES`, `role_hints`; `pick` reads `ctx["plan"]` (no more `core_bonus` / `has_evo`). Deck entries carry `retreat` (`decks._entry`).
- **Caps count distinct cards:** at most 2 different shuffle-hand Supporters, 1 turn-ending, 1 conditional (3 copies each stay allowed, so 3 Iono is fine). Supporter total 10 / 8 / 9 counts copies.
- **Reserved draw Supporters (`sup_core` 4 / 3 / 4):** draw / search Supporters are placed first so Items never crowd them out of the core slots.
- **Spill:** role slots are ceilings, but when they leave Trainer slots empty and live cards remain, the best remaining live cards fill them (reported as "other"), caps still apply. Without it a Basic-heavy pool with few gust / accel cards went to 30 energy. A pool with too few live cards still gets fewer Trainers ("Only N Trainers").
- **Items:** 2 copies each, 4 for the best search Item (ties by name), sizing cards by their targets (Poffin), 18 Item cards at most. The 14-18 floor is not enforced (the real pool lands at 14-17).
- **Weak:** `discard_hand` penalty (6): "discard the other cards" (Kamado), "on the bottom of your deck" (Kofu), a shuffle-hand draw of 5 or fewer (Youngster); curated overrides for Surfer (switch + draw to 5) and Shauntal (coin: half a gust, half a switch). Real pool: Amarys, Kamado, Kofu, Youngster, Surfer, Shauntal are in "Not used and why".
- **Retreat tools:** parsed target `retreat>=2` (no `retreat` data = 0, so the tool is left out: "needs a Pokémon with a retreat cost of 2 or more"); copies = number of such Pokémon, 2 at most.
- **Hints:** `kind: "pokemon" | "trainer"`; trainer hints `{kind, name, needs, role, copies: 0}` for a staple (Boss's Orders gust, Professor's Research and Ultra Ball core, Switch switch) the pool lacks while its role slot ends unfilled; merged by name over the candidates; the page shows "No X in your pool (gust slot empty)" with the wishlist button.
- **Beatdown:** a Tool / Item with a damage-boost effect ranks +1.
- **Tests:** `test_deck_trainers.py` +16 (plans, caps, weak Supporters, reserved Supporters, Items, retreat, hints, Hypothesis caps), `Kamado / Kofu / Youngster / Surfer / Shauntal` real texts in `tests/fixtures/trainers.json`; vitest +1.

### 12.13 D3 rules, agreed with the user (2026-11-15, before any code; replaces the 12.6 outline)
All numbers below are the starting values; they live in one constants block and are tuned only with the user. Pokémon choice only reorders and scores lines and Basics; hard rules (section 1), level / power caps and the 8c gate stay as they are.
- **Attack value** = damage per energy of the best castable attack (as today) after effect adjustments, read from `attacks[].effect` text: self-damage -(damage / 3, capped); discard own energy -25 % per energy discarded; "can't attack next turn" -40 %; coin-flip damage -30 %; bench damage +15 % (+25 % when it hits 2 or more Pokémon); Special Condition (Poisoned / Burned / Paralyzed / Asleep) +10 flat per condition (Paralyzed +15); draw / search effect +5. Unknown text = no adjustment. The why-list names the effect that mattered.
- **Abilities with a value** (flat bonus on the line score, only when the deck can use it): draw / search +3, energy acceleration +3, damage (bench or on use) +2, switch / heal +1, passive stat boost +1; a harmful clause (discard hand, damage counters on itself) 0 or -1. Replaces today's flat +1 for any Ability. Two lines with the same Ability role: the second gets -1 (redundant).
- **Retreat** (Pokémon that start or are likely active): 0-1 free, 2 -0.5, 3 -1.5, 4 or more -2.5; waived when the deck holds 3 or more switch cards.
- **Weakness** (proxy for opponents): -1 when the card's weakness type is among the top 3 types by owned Pokémon in the pool, -2 when it is the top 1; ignored for types the deck itself plays. Needs `weaknesses` on deck entries (`decks._entry`). Retreat and weakness only break close calls; they never exclude a card.
- **Prize liability:** casual has none (caps already exclude rule boxes). mid: -2 per 2-Prize rule-box line, -3 for a 3-Prize line, waived when the line beats the best non-rule-box line by 30 % or more in score; strong: no penalty, rule-box lines +1. A single-Prize cheap Basic attacker gets a small bonus in beatdown at any power.
- **Line synergy** (support lines against the main line, max +3 per line, only reorders support lines, never replaces the main line): same energy type +1; shares a live Trainer target (same owner / sub-type / named target of a chosen Trainer) +1; shares an evolution-search path (both lines evolve and the deck has Rare Candy / evolution search) +1; same Ability role -1.
- **Junk Basics** (no castable useful attack and no valued Ability: Skwovet, Wo-Chien): never a line, never filler. Allowed only when the Basic opening stays under 90 % after every real Basic is used, at most 2 copies in total, ranked by Ability value, then cheap retreat, then HP. The why-list says "only for opening odds".
- **8c odds gate:** unchanged order, the (Pokémon count, extra Basics) options are tried as in v3 and the first ready candidate with Basic opening >= 90 % wins. Extra Basics are picked by the D3 role score (not raw damage per energy), junk Basics last. If no option reaches 90 % the best by the v2 score is kept, as today.
- **Per archetype weights:** Evolution engine: Abilities x1.5, synergy on, retreat x1. Basic beatdown: attack effects x1.5, retreat x1.5, single-Prize bonus on, Abilities x0.5. Balanced / two-type: all x1.
- **Tests:** golden per rule (effect text, Ability role, retreat, weakness, Prize, synergy, junk Basic), determinism (same seed = same output), Hypothesis: no hard rule breaks and junk Basics never exceed 2 copies.
- **Not in D3:** Special Energy and acceleration sizing (D4).

### 12.14 D3 as built (deviations from 12.13)
- **Code:** `services/deck_pokemon.py` (constants block, `attack_value`, `attack_notes`, `ability_role`, `retreat_penalty`, `weakness_penalty`, `prizes`, `prize_penalty`, `synergy`, `is_junk`, `WEIGHTS`); `deck_proposals.Cards` takes `env` (`_env(pool)`: 3 or more switch cards in the pool waive retreat, evolution search lifts synergy), derives `top_types` (3 most common types of the owned Pokémon) and `junk`; `chain_score(chain, arch)` replaces the old "+1 any Ability"; `decks._entry` carries `weaknesses`.
- **Text-only attacks:** `attack_value` alone counts them 0 before effects; the proposer floors them at 10 (`floor_text`) as before, so a draw-only attack is worth 15.
- **Order of effects:** discard, "can't attack", bench multipliers, then status / draw flat, then self-damage, then the coin factor over the whole value. Effects weight `w` blends plain damage and adjusted damage (beatdown 1.5).
- **Ability roles:** read from `effect`; an Ability citing an energy symbol the deck does not play is worth 0; a cost ("must discard", "in order to use") lowers the value by 1; text the parser does not know is worth 0 (not the old +1).
- **Junk Basic** (`is_junk`): terminal Basic (nothing in the pool evolves from it), no valued Ability, best attack worth 20 or less in total and 10 or less per energy, or no attack text at all; a card with no deck data, or an attack with no damage and no text, is unknown, not junk. Per name: one good print makes the name a real Pokémon. Junk never joins a line or the extra Basics; `propose` retries the best option with 2 (then 1) junk Basics only when the 90 % gate failed, and keeps the retry when its report scores higher. The why-list says "Junk Basics only for opening odds".
- **Synergy** reorders support lines only (stable sort key after the avoid flag); it never changes the main line. "Same type" counts a Colorless card as matching.
- **Why-list:** attack effect notes, Ability role, weakness ("weak to Water, a common type in your pool"), retreat cost.
- **Tests:** `tests/test_deck_pokemon.py` (golden per rule from real texts in `tests/fixtures/pokemon_fx.json`, scoring through `Cards`, junk, determinism, Hypothesis: hard rules hold and junk is at most 2).

### 12.15 D4 rules, agreed with the user (2026-11-15, before any code; replaces the 12.7 outline)
Numbers are starting values in one constants block, tuned only with the user. Hard rules (section 1), the 8c gate and D1-D3 scoring stay as they are. Real pool at agreement time: 10 Special Energy names / 13 copies (Boomerang, Gift, Growing Grass, Prism, Rocky Fighting, Shadowy Darkness, Spiky, Team Rocket's, Telepathic Psychic, Wash Water), no Double Turbo / Jet; their `effect_text` was empty in the deck-cards list, so the Settings > Catalog > Deck data backfill may be needed first.
- **Reading a Special Energy:** a parser over `effect_text` gives `provides` (list of types; Colorless count; "all types"), `restriction` (type / stage / rule box / owner), `harm` (damage counters on the holder, discard on attach, self-damage, "can't ..."). A hand-checked `app/services/energy_rules.json` (like `trainer_rules.json`) replaces any field it gives, validated on load (unknown field / type / restriction raises `ValueError`, tested). A card with no `effect_text` is left out ("no card text yet"), as for Trainers.
- **Counting:** one Special Energy is ONE card for the 8c "energy by turn 2" odds and for the 10-16 energy total. For the split it adds 1 to every type it provides; a Colorless-only card covers Colorless costs and fills no coloured cost; a 2-Colorless card (Double Turbo) counts 2 Colorless toward attack costs but is still one card.
- **Dead / left out** (reason in "Not used and why"): provides only types the deck has no use for; a restriction no Pokémon of the deck meets (Prism); a harmful clause the deck has no use for (damage counters on the holder, discard on attach). A harmful card is never assumed useful, so Spiky stays out unless an override says otherwise.
- **Acceleration cards** (Electric Generator, Misty's Vitality, Melony, Professor Sada's Vitality, N's PP Up): live only with at least **8 Basic energy of the accelerated type** (N's PP Up: any type). Under 8: left out with "needs 8 Basic Lightning, deck has 5" (and the split is raised toward 8 only if it still fits 10-16). Each live accel card lowers the total energy by 1, at most 2 fewer, never below 10. D2 `accel` role budgets stay as ceilings.
- **Totals and copies:** total energy (Basic + Special) 10-16. Special Energy max 4 per name, ACE SPEC Energy 1, copies owned limit the count. At least 4 Basic of every type the deck's attacks need; Special never replaces the last 4.
- **Per archetype (Special Energy total ceiling):** Evolution engine 4, Balanced / two-type 6, Basic beatdown 8 (fast, colourless-cost shape).
- **UI / Settings / why-list:** Special Energy entries appear in the candidate card list with the energy image; the why-list says "N Special Energy: names" and names live accel cards with their type floor; "Not used and why" lists left-out Special Energy and accel cards. Settings gets a switch "Use Special Energy in proposals" (default ON). No new endpoint.
- **Tests:** golden per rule from real texts (`tests/fixtures/special_energy.json`), counting for odds and split, accel floor and total, per-archetype ceilings, determinism (same seed = same output), Hypothesis: no hard rule breaks, Special per name at most 4, ACE SPEC at most 1, total energy 10-16.
- **Not in D4:** MTG, pricing, new endpoints.

### 12.16 D4 as built (deviations from 12.15)
- **Code:** `services/deck_energy.py` (parser `parse`, `live`, `pick_special`, `credit`, `size`, `accel_types`, `accel_reason`, `accel_cut`, constants block) + `services/energy_rules.json` (override file, empty until a real text is read wrong; validated on load). `deck_trainers.pick` takes `ctx["accel_check"]` (an accel Trainer without its Basic floor goes to `left_out`). `deck_proposals._build` order: Special Energy first, then accel cut, then Trainers, then the Basic split (`_basic_split`: weighted split, minus Special credit, floors, 4 per type).
- **The real texts exist:** the deck-cards list view hides `effect_text`; the card detail has it. All 10 owned Special Energy have real text (fixture `special_energy.json`: 7 real, 4 hand-written for Double Turbo / Jet / Mist / Legacy which are not owned). Parser reads `{X}` symbols, "provides Water Energy" words, "2 in any combination of {P} and {D}" (Team Rocket's), "every type" (Prism, Legacy), "can only be attached to a Team Rocket's Pokémon" / Basic Pokémon restrictions.
- **Spiky Energy is live (deviation from 12.15):** its real text puts the damage counters on the ATTACKING Pokémon, so it is not harmful; harm only means counters / discard / "can't attack" on its own holder. "Double Turbo" style "20 less damage" is a cost, not a harm.
- **Cut and floor:** a live accel card (parsed `{X}` / "Basic X Energy" from its text, no symbol = any type) needs 8 Basic of its type in the estimated split; the cut is min(2, accel copies owned, the plan's accel slots, energy total - 10) and goes to the Trainer budget (26 max). The final split raises the accelerated type to 8 when it still fits.
- **Switch is per request, not in Settings (deviation):** `ProposeIn.special_energy` (default true) and a checkbox "Use Special Energy" in Decks > Propose; no stored setting.
- **Why-list / UI:** "N Special Energy: name xQ", "Acceleration cards need 8 Basic X energy; N fewer energy card(s)"; dead Special Energy appear in "Not used and why" with the reason. Real pool (intermediate / mid): Prism, Boomerang, Spiky (Fire deck), plus Rocky Fighting (Fighting decks); Gift / Growing Grass / Wash Water / Shadowy Darkness / Telepathic Psychic left out ("provides only X, the deck plays Y").
- **Tests:** `tests/test_deck_energy.py` (parse, live, accel floor / cut, sizing, credit, proposals, flag-off equals no Special pool, determinism, Hypothesis hard rules and energy totals); vitest +1.

### 12.17 E rules, agreed with the user (2026-11-15, before any code; fixes line integrity and dead Trainers found after D4)
**What the real pool showed (36 candidates: 3 level/power combos x seeds 0-3 x 3):** 32 had orphan Basics (80 lines, 170 copies: Charcadet without Ceruledge, Sizzlipede, Roggenrola, Noibat, Cubone...; in 39 cases the evolution was usable, in 41 it was filtered by type / level / attack); 20 had a Basic far above its evolution (Charcadet 4 / Ceruledge 2, Pidove 4 / Tranquill 1 / Unfezant 1); Area Zero Underdepths with no Tera Pokémon (12), Dizzying Valley (8) and Dawn with no Stage 2 (14) were admitted. Ex / V / Mega search cards were already fixed by D1 (no case left).
Numbers are starting values in one constants block, tuned only with the user.
- **Line vs plain Basic:** a Basic with an owned evolution is a *line root*; it is a *plain Basic* only when nothing owned evolves from it, or none of its evolutions can be used by this deck (type, level, power, no castable attack, pool too short for the minimum below). A line root is never added alone: not as support Basic, not as beatdown Basic, not as an extra Basic for the odds, not as junk.
- **Plain attacker rule (agreed):** a Basic whose owned evolutions are all unusable is allowed alone only when it is not junk (`is_junk` reversed: best attack worth more than `JUNK_VALUE` in total or more than 10 per energy, or a valued Ability). Otherwise its line is skipped.
- **Line sizing (agreed: Basic = evolution supply + 1):** Stage 1 count = min(owned, 4 for a 2-stage line, 3 for a Stage 2 line); Basic = Stage 1 + 1, at most 4 and at most owned; Stage 2 = min(owned, 2), never above the Stage 1 count. Always Basic >= Stage 1 >= Stage 2.
- **Complete line:** Stage 1 >= 2 copies (2-stage line) or Basic >= 2, Stage 1 >= 2, Stage 2 >= 1 (3-stage line, minimum 2-2-1). A line that cannot reach it is skipped, never added in part. A Stage 2 line also needs Rare Candy or evolution search when the pool has one (Rare Candy is live only with its Stage 2; unchanged D1 rule).
- **Limits and caps:** if the Pokémon limit or a cap (4 by name, rule box) would cut a line below complete, the whole line is dropped and the next one tried (`_add_chain` is all-or-nothing). A rule-box Stage 2 cut by the mid cap drops with its line.
- **Trainer relevance (agreed: all clauses live):** a search card with several target kinds needs every clause live (Dawn needs a Stage 1 and a Stage 2 in the deck; Brock's Scouting stays live through its Basic clause because it is an either / or); Tera / Ancient / Future / ex / V / Mega / type targets need at least 2 matching Pokémon copies, parsed from "any Tera Pokémon in play"-style text as well as "your X Pokémon"; Poké Pad / Paldean Student style `no_rule_box` cards count only matching Pokémon; Tools and Stadiums whose condition names the opponent only (Haban Berry vs {N}, Sacred Charm vs Ability, Dizzying Valley with Confusion) are left out unless a curated override says the deck makes the condition true; unknown Stadium text is no longer worth a default slot. Overrides go in `trainer_rules.json`: Area Zero Underdepths, Dizzying Valley, Dawn, Haban Berry, Sacred Charm. Reasons appear in "Not used and why".
- **Final guard (agreed: repair, else drop + say why):** `validate(deck)` at the end of `_build` checks (1) no orphan line root, (2) every line has Basic >= Stage 1 >= Stage 2 and Stage 1 >= 2, (3) every Trainer has live targets >= its minimum, (4) hard rules. Failure: first repair (drop the offending cards and refill from live cards, re-run the Trainer pick); if that still fails the candidate is dropped and `notes` says why ("1 candidate dropped: ..."). A dropped candidate is not replaced by an invalid one.
- **Report / why-list:** `deck_rules.analyse` warns about an orphan line root (info-level for hand-built decks, the proposer never emits one); the why-list names each line with its counts ("Charcadet → Ceruledge (3-2)") and plain attackers ("plain attacker: Farfetch'd, evolutions not usable").
- **Not changed:** hard rules (section 1), the 8c odds gate, seeds / Regenerate, D1-D4 scoring.
- **Tests:** golden pool (Basic + Stage 1 + Stage 2 owned come together; only the Basic owned = skip or plain attacker; evolution of another type = skip), count sizing, all-or-nothing under a limit, no-Tera Area Zero dead, Dawn needs Stage 2, determinism (same seed = same output), Hypothesis: for any generated pool no proposed deck has an orphan line root, Basic >= Stage 1 >= Stage 2 per line, and every Trainer has live targets.

### 12.18 E as built (deviations from 12.17)
- **Code:** `Cards._chains` keeps only complete lines (`counts` returns zeros below 2-2 / 2-2-1) plus plain Basics; a 2-stage prefix is dropped when its Stage 2 line is usable; `Cards.is_root`, `evolutions`, `plain_evolving`; a non-root Basic with unusable evolutions that is junk goes to the junk list. `_add_chain` is all-or-nothing (`_Build.clone` trial + `_fit` shrink, Basic = Stage 1 + 1 at most); `_fill_basics` skips roots; `_line_issues` / `_repair` plus a Trainer re-check are the final guard in `_build` (`drops` -> `notes`: "<shape> candidate dropped: ..."). Trainers: `stage1` predicate, Dawn requires Stage 1 + Stage 2, "any Tera / Ancient / Future Pokémon" parsed, `MIN_TARGETS = 2` for `sub:` / `type:` / Mega requirements, requirement-only cards report matching copies, Tools that only work against an opponent type / Abilities are dead, `trainer_rules.json` Dizzying Valley dead.
- **Deviations:** (1) Haban Berry / Sacred Charm handled by the parser rule, no override; (2) no `deck_rules.analyse` warning for orphan roots (it has no pool); (3) beatdown takes plain Basics first, then a complete line when they run out (plain-only beatdown had 8 Pokémon on the real pool); (4) a line is shrunk to the free room before it is dropped.
- **Real pool (36 candidates):** Basics with a usable evolution but none in the deck 39 -> 0; Basic far above its evolution 4 -> 0; Area Zero 12 -> 0; Dawn without Stage 2 14 -> 0. Remaining "plain attacker" Basics (evolution owned but unusable, e.g. 1 Dubwool) are allowed by the agreed rule and named in the why-list.
- **Tests:** `tests/test_deck_lines.py` (golden, determinism, Hypothesis), `test_deck_trainers.py` +4; `test_candidates_differ_in_shape_and_main_line` updated. Full pytest: 876 passed, 1 failed (`test_scan_accuracy`, tesseract missing in the container, unrelated).

### 12.19 F rules, agreed with the user (2026-11-16, before any code; fixes found after E on the real pool)
**What the real pool showed (81 candidates: 3 levels x 3 powers x seeds 0-2; 27 runs of 3, none dropped, 0 line / dead-Trainer failures):**
- F1: the 90% Basic-opening gate was missed in 36 (every evolution and two-type deck at intermediate / advanced, 0.80-0.88; best variant 15 Basics = 0.878), silently. Cause: `ARCH["p"]` caps Pokémon at 20, two complete lines supply 8-9 Basics, `_build` extras are limited to `20 - count`, the variant loop keeps the best and says nothing.
- F2: conditional attacks count at full damage (`pm.attack_value` has no parser for them): Hop's Cramorant "120 for 1 energy" does nothing unless the opponent has exactly 3 or 4 Prizes left (main line of the beatdown decks), Pincurchin Follow-Up Kerzap 100 needs Stun Needle the turn before, Sawk Rising Chop does nothing against non-ex.
- F3: one-copy filler Basics in beatdown decks (Hop's Wooloo in 21 decks, Sawk, Throh, Flamigo, Terapagos; 15 decks with 3-6 of them): `Cards.counts` gives a plain Basic `min(4, owned)`, `_fill_basics` has no minimum copies or quality floor.
- F4: a sizing Trainer with one live target is admitted (Buddy-Buddy Poffin x1 with live = 1 in 15 decks, Hop's Bag x2 with live = 3).
- F5: Lightning balanced decks have 17 Energy (11 Basic + 6 Special), the 8-16 warning (9 decks): `SPECIAL_MAX` balanced = 6 is added on top of the Basic split.
Numbers are starting values in one constants block, tuned only with the user.
- **F2 conditional attacks (agreed: hard):** an attack that "does nothing" unless a condition the deck cannot make on purpose (exact Prize count, opponent is / is not ex or another subtype, opponent state) is worth 0 in the line score, the best-attack pick and `is_junk`. "Can use this attack only if this Pokémon used X during your last turn" (a two-turn chain) is worth 50%. The why-list names the attack as "conditional". The attack itself stays in the data.
- **F3 one-copy Basics (agreed: real attacker only):** a plain Basic with only one copy in the pool or in the build is admitted only when its best attack is worth at least 40 after F2 or it has a valued Ability. Otherwise the opening-odds fill takes Basics with 2+ copies first, then junk (at most `JUNK_MAX` = 2). A rule-box ex / V Basic with one copy is judged by the same test.
- **F1 odds repair (agreed: repair + note):** when the best variant misses the 90% gate, one repair pass adds plain Basics (F3 rule applies) up to 22 Pokémon and lets Trainers go down to 22 (never below 20, the hard range), keeps the result only if the gate improves. If the gate is still missed the why-list says "Basic opening 87% (target 90%): too few Basics for these lines" and the report is unchanged. Candidates are never dropped for the gate.
- **F4 narrow search (agreed):** a card with `sizing` targets (Poffin, Hop's Bag, Dusk Ball style) needs at least 3 live target copies, else it is left out with "needs 3 or more matching Pokémon (has N)". Tool holder caps are unchanged.
- **F5 energy total (agreed):** Basic + Special energy never exceeds 16 (the 8-16 range of `deck_rules`); Special Energy displaces Basic first, then the Special ceiling is cut.
- **Not changed:** hard rules (section 1), line integrity and the final guard (12.17), D1-D4 scoring apart from F2, seeds / Regenerate.
- **Tests:** conditional attack parser (golden: Fickle Spitting 0, Follow-Up Kerzap 50%, Rising Chop 0, unconditional attacks unchanged), no 1-copy Basic below 40 value, Poffin with < 3 targets left out, energy total <= 16 for any pool (Hypothesis), repair raises the Basic odds and never breaks 12.17 or the Trainer minimum, determinism.

### 12.20 F as built (deviations from 12.19)
- **Code:** `deck_pokemon.attack_condition` (0 for "this attack does nothing" without a coin flip, 0.5 for "only if this Pokémon used X during your last turn") multiplies `attack_value`, so line score, best-attack pick and `is_junk` inherit it; `attack_notes` says "conditional"; `real_attacker` (value >= `SINGLE_MIN_VALUE` 40 or valued Ability). `Cards.filler_ok` (2+ owned or real attacker) gates plain chains and `_fill_basics` (2+ copy Basics first). `_build(..., repair=True)` lets Pokémon go to `REPAIR_MAX_P` 22; `propose` tries one more extra Basic at a time until the gate holds, keeps a variant only when `_score` improves, never drops for the gate; `_why` adds "Basic opening N% (target 90%): too few Basics for these lines". `ENERGY_MAX` 16.
- **Deviations:** (1) F4 applies to Basic-fetching sizing cards only (Poffin, `MIN_BASIC_SEARCH` 3, Poffin first tier now 3): Dawn / Arezu / Jacq / Timer Ball / Mega Signal / Rare Candy count evolutions or Stage 2 and keep 1-2 targets; Hop's Bag is a target card, not a sizing card, so unchanged. (2) F5 is met by filling with plain Basics (up to the Pokémon cap) when thin Trainers would leave energy above 16, not by cutting Special Energy; a pool with no Basics left can still exceed 16. (3) `deck_rules.RANGES["pokemon"]` is now 12-22 so a repaired deck does not carry a balance warning. (4) The repair runs only when the evaluator returns odds (the pure test evaluator has none). (5) Hop's Wooloo (50 for 3 Colorless) stays a valid real attacker but no longer appears in the real-pool decks.
- **Real pool (81 candidates, same 27 runs):** Basic opening below 90%: 36 -> 22 (all now named in the why-list; best 0.84-0.89); Hop's Cramorant main line 27 -> 0; Hop's Cramorant in a deck 42 -> 0; Hop's Wooloo 27 -> 0; Poffin with one target 15 -> 0; energy total above 16: 9 -> 0; balance warnings 9 -> 0; Pokémon count 17-20 -> 18-22; 0 line / dead-Trainer failures, 0 dropped candidates.
- **Tests:** `tests/test_deck_f.py` (conditional attacks, filler Basics, repair, why note, Poffin, Rare Candy, energy total, Hypothesis), `test_deck_trainers.py` Poffin tiers, `test_deck_proposals.py` archetype test reads `p_want`.

### 12.21 G rules, agreed with the user (2026-11-16, before any code; fixes found after F on the real pool)
**What the real pool showed (same 81 candidates as 12.19: 3 levels x 3 powers x seeds 0-2):**
- G1: Basic opening below 90% in 22 (0.80-0.89). Causes: (a) the F repair never takes Trainers down: `_build` computes `budget = DECK_SIZE - p - e_try + cut` with `e_try` 12-14, so at 22 Pokémon Trainers stay 26 and the energy total falls from 16 to 12; `_score` (0.5 Basic odds + 0.5 energy-turn-2 odds) then rejects the repaired variant (advanced Fire evolution: repair reaches 0.882, the kept deck stays 18 Pokémon / 83%). (b) With energy kept at 16 the cap still holds: evolution decks reach 0.894, dual decks 0.80-0.88, because two 4-card lines give 8 Basics and three 2-2 lines give 6.
- G2: Repel ("Switch out your opponent's Active Pokémon ... your opponent chooses") is counted as the deck's own `switch` (`deck_trainers.parse`, regex `switch out`): 2 copies in 81 of 81 decks.
- G3: the Water beatdown main line is Cryogonal "First Freeze 30 for 1 energy" (HP 90, 2 copies) in 24 decks: the line score ranks by value per energy, with no floor on how much the attack deals.
- G4: weak filler Basics at 2-4 copies (Luvdisc x4, Fletchling x4, Mantine x3, Misty's Staryu x3, Riolu x4, Chatot x4) in 48 decks, 33 with 5 or more such cards: `Cards.filler_ok` passes any Basic with 2+ owned copies; the F3 floor (value 40) only applies to single copies.
Numbers are starting values in one constants block, tuned only with the user.
- **G1 repair keeps energy, then trims lines (agreed):** a repair build keeps Basic + Special energy at 16 and takes Trainers down to `REPAIR_MIN_T` 22. The repaired variant is kept when Basic-opening odds improve and energy-turn-2 stays at or above 0.88. If the gate is still missed at 22 Pokémon, drop the weakest extra line (never the main line or the second-type line), then shrink the biggest line one step at a time (4-4 to 3-3) down to the 2-2 / 2-2-1 minimum; each step is kept only if the odds improve. A miss is still named in the why-list. 12.17 line integrity and the final guard apply to every trimmed line.
- **G2 Repel (agreed: low-value disruption):** "switch out your opponent's Active" is `disruption` with value 0.5: no switch or gust quota, taken only as a last-slot filler.
- **G3 KO threat (agreed):** an attack's rate (line score, best-attack pick, `attack_score`) is multiplied by `min(1, value / 70)` (`KO_REF` 70). The why-list says "weak main attack" when the main line's best attack is worth under 60.
- **G4 weak filler (agreed: odds only):** a plain Basic with best attack under `SINGLE_MIN_VALUE` 40 and no valued Ability is filler only for the opening odds: at most 2 copies per name and 4 in total, named in the why-list as "Weak Basics only for opening odds". This replaces the 2-copy pass of `filler_ok`. Evolution roots keep their line sizing.
- **Not changed:** hard rules (section 1), line integrity and the final guard (12.17), conditional attacks (12.19 F2), Poffin / energy-total rules (12.19 F4 / F5), seeds / Regenerate.
- **Tests:** Repel is not a switch or gust and ranks below real Trainers; First Freeze-type attack loses the main line to a 100+ attack; no weak Basic above 2 copies or 4 in total; repair keeps energy 16 and Trainers 22 (Hypothesis over pools); trimmed lines stay complete (12.17); repair never lowers the Basic odds; determinism.

### 12.22 G as built (deviations from 12.21)
- **Code:** `deck_trainers.parse` reads "switch out your opponent" as `disruption` 0.5 (Repel). `deck_pokemon.ko_factor` (`KO_REF` 70) scales `deck_proposals._rate` (value per energy) used by `attack_score` and `_best_attack`; `WEAK_MAIN` 60, `WEAK_PER_NAME` 2, `WEAK_MAX` 4. `Cards.filler_ok` = real attacker only; `Cards.weak` = non-root plain Basics with 2+ copies that fail it; `_fill_weak` / `_fill_plain` (real Basics first, weak only for the shortfall) replace `_fill_basics` in `_build` and `_repair`. `_build(..., repair=True)` forces `e_try = ENERGY_MAX` (Trainers give way, not energy); `skip` (line roots left out) and `cut` (line root -> steps smaller) feed the new trim in `propose` (`_better`, `_lines_in`, `TRIM_STEPS` 3). `_why` adds "Weak main attack: ..." and "Weak Basics only for opening odds: ...".
- **Deviations:** (1) `Cards.thin`: below `THIN_SUPPLY` 12 good Pokémon (real attackers + evolutions) the old 2-copy rule stays, so a tiny pool still gets decks (the real pool is never thin). (2) `_score` is unchanged (mean of Basic and energy odds picks among the p / e variants); repair and trim use `_better` (Basic odds up, energy-turn-2 >= `ENERGY_FLOOR` 0.88 or not lower). (3) The climb stops at the first variant that meets the gate. (4) Repel is still taken when no other Trainer fits (the real pool has no other "other" Trainers), so it stays in 81 decks but no longer takes a switch slot. (5) The drop / shrink steps cannot find more real Basics in the Fire + Water intermediate pool, so 13 decks stay at 0.88-0.898 with the why-list note.
- **Real pool (same 81 candidates):** Basic opening below 90%: 22 -> 13 (lowest 0.802 -> 0.88, all within 2 points, all named); Cryogonal as main line 24 -> 0; decks with 5 or more weak filler cards 33 -> 10 (left: Squawkabilly / Nosepass at exactly 40, real attackers); energy total above 16: 0; line / dead-Trainer failures 0; dropped candidates 0.
- **Tests:** `tests/test_deck_g.py`; `test_deck_f.py` repair test compares against `min(old, BASIC_GATE)` because the climb stops at the gate.

### 12.23 H rules, agreed with the user (2026-11-16, before any code; fixes found after G on the real pool)
**What the real pool showed (same 81 candidates: 3 levels x 3 powers x seeds 0-2):**
- H1: Repel in 81 of 81 decks. The pool has two Repel prints; the second reads "Your opponent switches their Active Pokémon with 1 of their Benched Pokémon", which `deck_trainers._parse` maps to `disruption` 3.0 (the "your opponent switches" branch) instead of the low-value 0.5 of the first print (G2 only covered "switch out your opponent").
- H2: Hisuian Heavy Ball x2 in 32 decks, read as `recover` (it says "discard pile ... into your hand"); it is a Prize-dependent search that only works if a Basic sits in the Prizes.
- H3: "This attack also does N damage to each of your Benched Pokémon" is not penalized (`deck_pokemon._SELF` only matches "to itself"): Diggersby Earthquake 140 for 1 energy and Centiskorch Billowing Heat Wave 130 for 1 energy are the main line of 36 decks.
- H4: "this Pokémon can't use <attack>" and "can't use attacks" count at full value (`attack_value` only matches "can't attack"): Glastrier Frosty Typhoon, Koraidon ex Impact Blow main line in 19 decks, Drampa filler.
- H5: "Put N Energy attached to this Pokémon into your hand" (Volcanion Backfire, main line in 8 decks) is no cost (`_DISCARD` needs "discard").
- H6: Basic opening under 90% in 13 decks (88-89.9%, all named; the pool has no more real Basics); the note rounds up ("90% (target 90%)").
Numbers are starting values in one constants block, tuned only with the user.
- **H1 Repel (agreed):** "your opponent switches their Active Pokémon" (the opponent picks) is `disruption` 0.5, same as the other print. Only "switch 1 of your opponent's Benched Pokémon" (you pick) is gust.
- **H2 Prize-dependent search (agreed):** a Trainer that looks at the face-down Prize cards is a `search_pokemon` card with the `prize` penalty, so it falls under the floor and is left out as "weak: depends on the Prize count".
- **H3 Bench damage (agreed: medium):** value minus `N x BENCH_SELF_HIT (3) / SELF_DAMAGE_DIV (3)`, at most 40% of the damage (Diggersby 140 -> 110, Centiskorch 130 -> 100); `attack_notes` says "damages your own Bench". "to 1 of your Benched Pokémon" is not covered here (one Pokémon, optional targeting).
- **H4 Can't use (agreed):** "can't use attacks" and "can't attack" keep x0.6 (`CANT_ATTACK`); "can't use <this attack>" is x0.7 (`CANT_NAMED`, you alternate with another attack). Both phrasings are matched.
- **H5 Energy back to hand (agreed):** "put / shuffle ... Energy attached to this Pokémon into your hand / deck" counts like discarding that many Energy (same factor as `_DISCARD`).
- **H6 Odds note (agreed):** the why-list and notes show the Basic opening odds rounded down, so a miss never reads 90%.
- **Not changed:** hard rules (section 1), line integrity and the final guard (12.17), conditional attacks (12.19), repair and trim (12.21), the per-energy rate (1-energy attacks still rank high), seeds / Regenerate.
- **Tests:** both Repel prints parse to disruption 0.5; Hisuian Heavy Ball weak; Earthquake / Heat Wave lose value and are noted; Frosty Typhoon x0.7, "can't use attacks" x0.6; Backfire loses value; unrelated attacks unchanged (golden); odds note never says 90% below the gate; determinism.

### 12.24 H as built (deviations from 12.23)
- **Code:** `deck_trainers._parse`: "your opponent switches their Active" is `disruption` 0.5 (the generic "your opponent switches" branch excludes it); a Prize-searching Trainer ("face-down Prize cards ... you may reveal a Basic Pokémon") is `search_pokemon` 3.5 with the `prize` penalty (never `recover`). `deck_pokemon`: `_BENCH_SELF` (`BENCH_SELF_HIT` 3), `_CANT_ATTACKS` (x0.6 `CANT_ATTACK`, now also "can't use attacks"), `_CANT_NAMED` (x0.7 `CANT_NAMED`), `_DISCARD` also matches "put / shuffle N Energy attached to this Pokémon into your hand / deck"; `attack_notes` names "damages your own Bench". `deck_proposals.odds_note` rounds the odds down.
- **Deviations:** none from the agreed numbers. Known: a 1-energy attack still tops the per-energy rank after the penalty (Centiskorch Billowing Heat Wave 100 for 1 energy is the main line in 18 decks; Diggersby no longer is).
- **Real pool (same 81 candidates):** Repel 81 -> 0; Hisuian Heavy Ball 32 -> 0; main line with own-Bench damage 36 -> 18; "can't use" main lines 19 -> 6; Energy-to-hand main lines 8 -> 0; Basic opening below 90%: 13 -> 9 (all named); 0 line / dead-Trainer failures.
- **Tests:** `tests/test_deck_h.py`.

### 12.25 I rules, agreed with the user (2026-11-17, before any code; fixes found after H on the real pool)
**What the real pool showed (same 81 candidates: 3 levels x 3 powers x seeds 0-2):**
- I1: Regenerate (seed 1 / 2) makes decks worse. Average best damage per Pokémon copy: seed 0 = 90, seed 1 = 76, seed 2 = 78. Weak plain Basics (best attack <= 50), copies over 27 decks: 18 / 104 / 101. Decks with a weak support line (Horsea -> Seadra 4-4, Skitty -> Delcatty, Vulpix -> Ninetales, Sneasel -> Weavile, N's Vanillite -> Vanillish): 3 / 6 / 9. Strong lines stay unused (Snover -> Abomasnow, Remoraid -> Octillery, Larvesta -> Volcarona, Pansear -> Simisear). Cause: `deck_proposals._build` sorts support lines by `(avoid, len, -synergy, -noise)`: noise (0-2) sits before the chain score, so seed != 0 shuffles equal-synergy lines at random, and synergy (an integer tier) outranks score even at seed 0. `Cards._chains` also admits any complete line; the real-attacker check only covers standalone Basics.
- I4: Backtrack Badge in 27 of 81 decks, dead in 21 (no Colorless Pokémon with a coin-flip attack). `HOLDER` does not match "the {C} Pokémon this card is attached to" (the Tool targets "any") and `{C}` is not read as a type.
- I5: Team Rocket's Factory in 29 decks, dead in 15 (no Supporter with "Team Rocket" in its name); `OWNER` only matches "'s Pokémon".
- I6: Professor Sada's Vitality x3 with 2 Ancient Pokémon in 12 decks (copies are not limited by live targets for a Supporter).
- Not changed: Wailmer x3 (80 for WWW) in the Fire + Water deck (1 of 81).
Numbers are starting values in one constants block, tuned only with the user.
- **I1 Order (agreed):** support lines and plain Basics rank by `chain score + synergy bonus + noise`, as the main lines already do. Synergy is `SYNERGY_POINTS` 4 per level (not a tier above the score); noise is a band of +-`NOISE_BAND` 8 points around the score (seed 0 = no noise). `avoid` (cards an earlier candidate used) keeps its place. Regenerate still changes cards but cannot put a line 8+ points below the best choice ahead.
- **I2 Support-line floor (agreed):** the top card of a support line (a line that is not the main line) needs an attack worth >= `SUPPORT_MIN` 60 after effects, or a valued Ability role. Otherwise the line is not a candidate for support (its Basics follow the plain-Basic rules). Seaking (65, draws), Lopunny, Yungoos pass; Horsea, Skitty, Sneasel, Vulpix, Aipom do not.
- **I3 Plain Basics (agreed):** weak plain Basics keep the 12.21 G4 cap (`WEAK_PER_NAME` 2, `WEAK_MAX` 4, odds only), which must also hold for every seed; the noise band of I1 cannot lift a weak Basic over a real one.
- **I4 Backtrack Badge (agreed):** the `{C}` holder is read; the Tool targets Colorless Pokémon with a coin-flip attack (`namecontains`-style predicate `coin_attack+type:Colorless`); with no target it is left out as "needs a Colorless Pokémon with a coin-flip attack".
- **I5 Team Rocket's Factory (agreed):** a Trainer that needs a Supporter with "Team Rocket" in its name requires 2 or more of them in the deck, otherwise "needs Team Rocket's Supporters".
- **I6 Sada / typed Supporters (agreed):** a Supporter that acts on a subtype / type / owner scales its copies with the live targets: 1-2 targets = 1 copy, 3-4 = 2, 5 or more = 3 (`TARGET_TIERS`).
- **Not changed:** hard rules (section 1), line integrity and the final guard (12.17), conditional attacks (12.19), repair and trim (12.21), the H fixes (12.23), main-line choice, seed 0 apart from the synergy change.
- **Tests:** seed 1 / 2 are not worse than seed 0 on the real-pool metrics (average best damage, weak plain Basic copies, weak support lines) with margins; golden cases for the floor and the band; Badge / Factory / Sada parse + live-target tests; determinism (same seed = same deck).

### 12.26 I as built (deviations from 12.25)
- **Code:** `deck_pokemon`: `SUPPORT_MIN` 60, `SYNERGY_POINTS` 4, `NOISE_BAND` 8, `support_ok(cards, types, cap)` (top attack >= 60 after effects, or any valued Ability on the line). `deck_proposals`: `_band(seed)` (+-8 points, 0 at seed 0), `support_key` (groups `avoid` / line first as before, then ONE number: chain score + 4 x synergy + band); `_build` sorts support chains by it, skips a support line that fails `support_ok`, and takes `band` from `propose` (main-line choice keeps the old 0-2 noise). `deck_trainers`: `coin_attack` predicate, `{C} Pokémon this card is attached to` holder (Backtrack Badge targets `coin_attack+type:Colorless`, reason "needs a Colorless Pokémon with a coin-flip attack"), `Rule.extra["supporter_named"]` (Factory), `pick` takes such a card only after 2 matching Supporter cards are in the deck (pre-check on the pool, "needs 2 or more Supporter cards with ... in the name"), `TARGET_TIERS` (5+ targets 3 copies, 3-4 two, else one) for a Supporter tied to a subtype / type / owner.
- **Deviations:** none from the agreed numbers. The Factory rule counts Supporter cards (copies), so Petrel x2 satisfies it; with only Petrel it still draws 2 cards on Petrel turns only.
- **Real pool (same 81 candidates, seeds 0 / 1 / 2):** average best damage per Pokémon copy 90 / 76 / 78 -> 91 / 92 / 89; weak plain Basic copies 18 / 104 / 101 -> 18 / 24 / 24; decks with a weak support line 3 / 6 / 9 -> 0 / 0 / 0; Backtrack Badge 27 -> 0 (no deck holds a Colorless Pokémon with a coin-flip attack any more); Factory with no Team Rocket Supporter 15 -> 0; Sada x3 with 2 Ancient 12 -> 0; 0 line / dead-Trainer failures.
- **Known:** Basic opening below 90% rose 9 -> 12 decks (all Fire + Water two-type decks, lowest 0.876 vs 0.878 before; all named): fewer legal support lines leave fewer Basics to repair with. The remaining 24 weak plain Basic copies at seeds 1 / 2 are the capped odds-only ones (12.21 G4).
- **Tests:** `tests/test_deck_i.py`.

### 12.27 J rules, agreed with the user (2026-11-17, before any code; fixes found after I on the real pool)
**What the real pool showed (same 81 candidates: 3 levels x 3 powers x seeds 0-2):** 0 line / dead-Trainer failures, 0 not-ready decks. Basic opening below 90%: 12 of 81 as reported (all Fire + Water, 0.876-0.884, named). Measured with the exact figure it is 21 of 81: 18 Fire + Water, 3 Water. Basics per deck: 14 x9, 15 x12, 16 x6, 17 x9, 18 x45; exact P(Basic in the first 7) = 86.1% at 14, 88.3% at 15, 90.1% at 16 (so the 90% gate means 16 Basics).
- **J1 (noisy odds):** `p_basic_opening` is a 500-sim Monte-Carlo (`playtest.stats`, `decks._odds`), +-1.5 points. 9 decks with 15 Basics (exact 88.3%) read 90.0-90.8% and pass the gate by luck; 14 Basics (86.1%) read 87.6-88.4%. The repair compares noisy numbers, so a real gain (14 -> 15 Basics) was rejected as "not better" (Sizzlipede cut: 15 Basics read 86.0% against 14 Basics 88.4%).
- **J2 (skip does not remove a line):** the odds repair `skip`s a support line root, but `_build` then fills the Pokémon count with the next support line (`pref` loop), so Goldeen -> Seaking is swapped for Buneary -> Lopunny: same 22 Pokémon, same 14 Basics. Only `cut` (shrink the biggest line) really frees slots, and it is limited to 3 steps.
- **J3 (ceiling):** at 22 Pokémon (`REPAIR_MAX_P`) a deck with a 4-4 main line, a forced 2-2 second line and a third line has 8 evolution cards, so 14 Basics at most; 16 Basics needs 6 or fewer evolution cards.
- **J1 Exact odds (agreed, everywhere):** `playtest.stats` returns `p_basic_opening` as the exact hypergeometric chance of at least one Basic in the first 7 cards (`1 - p_no_basic(total, basics)`), same quantity, no noise. The other fields (`p_energy_turn2`, `p_basic_and_energy_opening`, mulligans) stay Monte-Carlo. The deck report, the verdict, the gate, the repair comparisons and the why-list note all read this one number. Identical decks always give the identical number.
- **J2 Skip means skip (agreed):** a repair variant never adds a support line the base candidate did not have; a skipped root frees its slots for plain Basics (real Basics first, weak / junk caps unchanged). Main and second line stay.
- **J3 Repair target (agreed):** the gate stays `BASIC_GATE` 90%, which now means 16 Basics in 60. Repair order unchanged (more plain Basics, drop the weakest extra line one by one, then shrink the biggest line, `TRIM_STEPS` 3); a variant replaces the deck when its exact Basic opening is higher and the energy floor holds (12.21 G1). A deck that cannot reach the gate keeps the note, now naming the count: "Basic opening 88% (15 Basics in 60; 16 needed for 90%): too few Basics for these lines". The note rounds down (12.23 H6) and uses the exact number.
- **Not changed:** the gate value, `REPAIR_MAX_P` 22, `REPAIR_MIN_T` 22, `ENERGY_MAX` 16, line integrity and the final guard (12.17), I's floor / band / Badge / Factory / Sada (12.25), main-line choice, Trainer and Special Energy choice, seed behaviour (same seed = same deck).
- **Tests:** exact Basic opening equals `1 - p_no_basic` and is deterministic; MC fields unchanged in shape; a repair skip leaves no replacement support line and adds plain Basics; golden Fire + Water case reaches 16 Basics or names the exact miss; note text; real-pool metric: decks below 90% by exact odds 21 -> as few as possible, every remaining one named, no new line / dead-Trainer failures, average best damage and weak-Basic copies not worse than 12.26.

### 12.28 J as built (deviations from 12.27)
- **Code:** `playtest.p_basic(total, basics, hand)`; `playtest.stats` returns `p_basic_opening` exact, `p_basic_and_energy_opening` is clamped to it, the other fields stay simulated. `deck_proposals._build(only=...)`: support lines limited to the given roots, and the Pokémon target `p_want` is topped up with plain Basics when fewer lines are taken (the first version only skipped the line and lost slots: P 18 instead of 22); `climb` passes the lines of the base candidate minus `skip`. `odds_note(p_open, basics)` names "N Basics in 60; 16 needed for 90%" (without the count the old text stays).
- **Deviations:** none from the agreed numbers (gate, `REPAIR_MAX_P`, `TRIM_STEPS` untouched).
- **Real pool (same 81 candidates, seeds 0-2):** exact Basic opening below 90%: 21 -> 0 (before: 12 reported, all Fire + Water; 9 more hidden by noise). Basics per deck 14 x9 / 15 x12 / 16 x6 / 17 x9 / 18 x45 -> 16 x36 / 18 x45. Average best damage per Pokémon copy 91 / 92 / 89 -> 94 / 93 / 91; weak plain Basic copies 18 / 24 / 24 -> 21 / 30 / 30 (the capped odds-only ones, 12.21 G4, still within the caps); weak support lines 0; line / dead-Trainer failures 0; lowest P(energy by turn 2) 0.898.
- **Tests:** `tests/test_deck_j.py`.
