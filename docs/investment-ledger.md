# Step 23 — Investment ledger: money spent vs. what came back (opened boxes, bundles, purchases)

Status: **built 2026-12-13** (23A-23J). Spec, decisions, work plan and the implementation prompt (section 11); what was built, deviations and numbers in section 12.

## 1. The request (user, 2026-12-12 / 13)

1. Add sealed products, "open" them, save the pulls into **Own** (all NM). Built 2026-12-12 (`9e33989`: picker with images, variant, condition per pull).
2. The money spent on a box stays in the accounts even when the box is opened. The pulled cards carry **no** purchase price and no P/L (decision D8 stays: "fine to avoid the P/L of the pulls").
3. Instead there should be a **comparison**: what I spent (bought cards, bundles, opened boxes) against what I hold now and what I got back when I sold. Only the cards that have a link count: bought ones (cost known) and the ones obtained from opening a sealed product. Cards added by hand and sold later have no record and no relation: accepted.
4. **Tracking must survive moves**: a card that came from an opened box or a bundle and goes Own -> Selling -> sold must still be linked to its origin when it is sold.
5. Three overviews:
   - **A. Investments** (all bought, related to what was opened / sold). "Register all from now on."
   - **B. Portfolio now** (the real value of everything held today: collection, selling, decks, sealed, ...).
   - **C. Economy** (spent and received, **including** sold cards that have no input price, because they were already in the collection).

## 2. Answer in one paragraph

Keep money where it is today (box cost on the opening, per-copy cost on bought stacks and on every exit snapshot). Add the missing **link**: each stack remembers how many of its copies came from which opening or bundle (`origins`), the link follows the copies through merges, moves and exits, and every exit row snapshots it. Everything else is **derived on read** (no stored totals): a ledger per origin (cost, held value, sold proceeds, recovered %, result), a portfolio view, and a spent / received view split into "linked" and "unlinked" sales.

## 3. What exists today (checked in the code 2026-12-13)

| Piece | State |
|---|---|
| Opening (`services/collection/openings.py`) | `openings` doc: `acquired` = cost snapshot of the opened units, `pulls[] {card_id, variant, language, condition, quantity, stack_id}`, `ownership` of the box. Opened units leave as a `collection_exits` row, reason `opened`, with `opening_id` and the cost snapshot. |
| Pulled stacks | normal stacks, `acquired {type: "pulled", price: None, source: "opened: <box>"}`. **No `opening_id` on the stack**: pulls merge by `stack_key` into stacks that may hold other copies (decisions.md "Opening = ..."). |
| Opening ROI (`openings.report`, Dashboard) | cost of the box vs **today's market value** of the pulls, whether or not they were sold. Never uses the money really received. |
| Bundle purchase (`services/trade/bundles.py`) | `collection_bundles` record (total, members, per-copy cost); stack `acquired.bundle_id` is set only if the cards did **not** join an existing stack (a joined stack "gets no bundle_id", `_add_new`). So the link is lost on merge. |
| Moves Own <-> Selling (`ownership_move.py`) | copy the stack doc (`acquired` included) to the target or join a twin (`weighted_merge`). `acquired` survives, nothing else is tracked. |
| Exit rows (`collection.remove`) | snapshot `acquired`, `realised` (None when cost unknown), `net`, `bundle_id`, `opening_id` (only for reason `opened`). A sold pulled card has `acquired.type = pulled` and `source = "opened: <box>"` (text), nothing linkable. |
| Trade (`services/trade/purchases.py`, `/api/trade/*`) | `rows()` = owned stacks + exit rows as purchase rows; `report()` = spent (rows with a paid cost), received (sold net, **all** sold exits, linked or not), net cash, realised, owned at cost, `unrecovered` (gifted / removed). An **opened box counts as "removed" -> unrecovered**, forever, even when its pulls were sold. |
| Pages | `Trade > Overview / Sold / Bought / Queue`; Dashboard KPIs (selling value, own value, P/L, P/L excl. pulled, sealed value) + Opening ROI. No page values *everything* (own + selling + decks + sealed + slabs) as one number with a cost comparison. |

## 4. Findings

- **F1 (gap, the core)** No link from a stack or an exit to the opening / bundle it came from. So "money coming back" for a box cannot be computed from real sales.
- **F2 (bug in the numbers)** After an opened box's pulls are sold, `report().unrecovered` still counts the box cost as lost money. Received counts the proceeds, spent counts the box: net cash is right, the `unrecovered` / "exits cost" lines are misleading.
- **F3 (gap)** Bundle link lost when new cards join an existing stack; a moved or merged stack keeps one blended cost but no origin.
- **F4 (gap)** Opening ROI values sold pulls at today's market price, not at what was received.
- **F5 (gap)** No portfolio page; decks hold reserved stacks, Own and Selling are separate KPIs, sealed has its own KPI.
- **F6 (accepted limit)** Copies are not individually identified: a stack of 3 with 1 from an opening cannot say which copy number is the pulled one. Attribution is by quantity with a fixed consumption rule (H3).

## 5. Decisions (defaults apply until the user changes them)

- **H1 Provenance = `origins` on the stack and on the exit row.** `origins: [{kind: "opening" | "bundle", id: <str>, quantity: int}]`, sum of quantities <= stack quantity; the rest are "untracked" copies (added by hand, bought one by one). Rejected: a copy-level ledger (breaks on quantity edits, remove, merge; decisions.md already rejected per-copy lots for cost); allocating the box cost over the cards (D8 rejected, merged stacks make it wrong).
- **H2 No new cost on pulls.** `acquired` of pulled cards stays as is (type pulled, no price). D8 unchanged. The comparison lives in the ledger, not in P/L.
- **H3 Consumption rule** when copies leave a stack (sale, gift, remove, move to another side, move to deck, mystery box): **untracked copies leave first, then origins in list order (oldest first)**. Reason: never claim a recovery the user cannot prove; the user's mental model "the cards I added by hand are the ones I sell" is not assumed either, so the rule is shown in the docs and in the drawer hint. Explicit `copy=` / `copies=` removal uses the same rule (copy numbers carry no origin).
- **H4 Investment = one of three lines in the ledger**: `opening` (cost = box cost snapshot x units, or unknown), `bundle` (cost = bundle total), `item` (a bought stack or exit row that is not part of a bundle: cost = price x quantity, existing `purchases.rows`). Items need no `origins` (their cost already follows the stack and the exit snapshot); only openings and bundles need the link because their cost is not on the card.
- **H5 Recovery** of an origin = sum over its sold exit rows of `net x (origin quantity / exit quantity)` (net = after fees and shipping, existing `exit_net`). Gifted / removed copies recover nothing and are counted apart ("given away").
- **H6 Result of a line** = recovered + market value of the copies still held (own, selling, in decks) - cost. Opening / bundle with unknown cost: result is `null`, recovered and held still shown. Unpriced held copies are counted, never valued 0.
- **H7 Currency**: cost and proceeds in EUR only in totals; other currencies listed apart (same rule as `purchases.report`).
- **H8 Backfill**: idempotent migration on boot (`backfill_origins`): openings -> `origins` on the stacks of `pulls[].stack_id` (capped at stack quantity, newest openings first when a cap bites); bundle purchases -> from `acquired.bundle_id` and the bundle record members; old sold exits of pulled cards linked **only** when exactly one opening has the name in `acquired.source` ("opened: <box>"), the rest stay unlinked and show in "Sold without a link". Marker doc in `migrations`, running twice changes nothing.
- **H9 Where the pages go**: A = new `Trade > Ledger` (`/trade/ledger`), B = new `Overview > Portfolio` (`/portfolio`), C = the existing `Trade > Overview` extended (it already is spent / received). Old Opening ROI on the Dashboard stays and gets a link to the ledger line. Names are cheap to change.

## 6. Data model and API (additive, no destructive migration)

### 6.1 Origins (pure helpers in `services/collection/origins.py`, tested without Mongo)
- `norm(origins, quantity)` drops zero / negative, caps the sum at `quantity`.
- `merge(a, b)` adds quantities per `(kind, id)`.
- `take(origins, stack_quantity, n)` -> `(taken, left)`: removes `n` copies by the H3 rule (untracked = `stack_quantity - sum(origins)` first, then origins in order). `taken` is the origin split of the leaving copies.
- `scale(taken, exit_quantity)` helpers for the recovery share.

### 6.2 Where origins are written / moved (every path must follow the rule; a test per path)
| Path | Rule |
|---|---|
| `openings._add_pulls` -> `coll.add` | new copies carry `[{opening, opening_id, quantity}]`; joining a stack merges origins (`$push`/recompute in the same update as the `$inc`). |
| `bundles._add_new` and `bundles.buy` for owned stacks | `[{bundle, bundle_id, quantity}]` merged on join (also when the stack already had other cost: the `bundle_id` badge rule of `acquired` is untouched). |
| `collection.remove` (all reasons) | `take()`; the stack keeps `left`; the exit row gets `origins = taken` (new field). Reason `opened` for a sealed box: origins of a box are not used. |
| `ownership_move._one_collection` | moved copies carry `taken`; fresh target stack gets it, twin gets `merge`; a whole stack with no twin flips in place and keeps all. |
| `deck_cards.move_to_deck` / back | same as ownership move (deck cards keep `origins`, so the value of a deck card still counts for its opening). |
| `mystery._shrink` / dissolve | snapshot keeps `origins` (drop from `SNAP_DROP` or add a copy rule); dissolve restores them. Open question O3. |
| quantity PATCH (down) | `take()`; (up) untracked. |
| scan undo, edit log restore | normalise with `norm()`; restore keeps the `before` origins. |
| CSV / JSON portability | JSON export carries `origins`; import ignores them (like `copy_conditions`). CSV unchanged. |

### 6.3 API (read-only unless noted)
- `GET /api/trade/ledger?kind=opening|bundle|item&status=open|recovered&since=&until=&q=&limit=&offset=` -> lines:
  `{line: "opening"|"bundle"|"item", id, label, date, units, cost (cents|null), currency, copies: {total, held_own, held_selling, held_deck, sold, given}, held_value (cents|null), unpriced, received (net of sold copies), recovered_pct (received/cost), remaining (cost - received), result (received + held_value - cost | null), listed: int}` and `totals` (EUR only, `cost_unknown` counted apart, `currency_other`).
- `GET /api/trade/ledger/{line}/{id}` -> the members: held stacks (with place / side), sold exit rows with their share, given away rows.
- `GET /api/trade/portfolio` -> `{groups: [{key: own|selling|decks|sealed|slabs|others, copies, value, cost, cost_missing, unpriced}], total: {value, cost, cost_missing, unpriced}, by_origin: {opening, bundle, item, unlinked: value}}`. Reuses `coll.valuate` per kind and the deck valuation; each copy counted once (a deck card is not also in Selling: check `deck_cards` and `reservation` before summing, test with a reserved stack).
- `GET /api/trade/report` gains: `received_linked`, `received_unlinked` (sold exits whose cost is unknown and that have no origin), `unrecovered` fixed (F2: an opened box is *not* unrecovered; the line is only copies gifted / removed and the unrecovered cost of boxes whose pulls are given away).
- Stack and exit rows in existing responses gain `origins` (with a resolved `label`) so the drawer and Sold can show "from opening of 30th Celebration Collection Box (cost 88.00)".

### 6.4 UI
- **Trade > Ledger** (`/trade/ledger`): KPI row (Invested, Received back, Held value, Result, Lines not recovered yet), filter (kind, recovered / not recovered, period), table one line per opening / bundle / item with a progress bar "recovered x % of cost", expand = members (held, sold, given). Empty and unknown-cost states explained.
- **Overview > Portfolio** (`/portfolio`): KPI total value now + cost known + unpriced, one block per group (Own, Selling, Decks, Sealed, Slabs, Others) with a link to each page, a "Tracked investments vs not tracked" strip (value of copies with an origin or a bought cost vs the rest).
- **Trade > Overview**: spent / received / net cash as today plus "received from linked sales" and "received from sales without a record"; fix wording of unrecovered (F2).
- **Stack drawer**: a small "Origin" line for stacks with origins (link to the ledger line), hint of the H3 rule when the stack mixes tracked and untracked copies.
- **Sold page**: a "from <opening / bundle>" chip on linked rows.
- Dashboard Opening ROI: each row links to its ledger line; its note says ROI uses today's value, the ledger uses real proceeds (F4).
- Follow `ui` kit and theme tokens, no native selects, FE calls only through `lib/api/<domain>.ts`, add the routes to `app/sections.ts`.

### 6.5 Edge cases (each needs a test)
Stack with 1 pulled + 2 untracked sells 1 -> untracked first (no recovery); sells 3 -> recovery of the pulled one. Pull merged into a stack that has another origin. Move whole stack, move part (top copies), move to a twin, move to deck and back. Opening with unknown box cost (cost null, result null, recovered shown). Two openings of the same box type with the same `source` text (backfill must not guess). Gifted pulled card (given, no recovery). Sold at a loss, in a bundle sale (share of net by `bundle_share`). Currency other than EUR. Mystery box containing an origin card. Quantity PATCH down. Running the backfill twice. Pull added later with `addOpeningPulls` (origins appended). Box opened for the whole stack (stack gone).

## 7. Open questions for the user (defaults in brackets)
- **O1** Should the box cost count as "spent" in the month it was **bought** or opened? [bought: the exit snapshot already has `acquired.date`.]
- **O2** For a stack that mixes tracked and untracked copies, is "untracked leave first" (H3) what you expect? [yes; the other choice is "tracked first", which makes recoveries look better than provable.]
- **O3** Mystery boxes: keep origins through a box (needs copy rules) or drop them? [keep, if the existing snapshot structure allows it; else drop and say so in the docs.]
- **O4** Deck cards in the portfolio: valued at market like any card? [yes, as a separate group, never double counted.]

## 8. Work plan (build in this order, tests first, one small commit per item, on `main`)
- [x] **23A** `services/collection/origins.py` pure helpers + tests (the table of section 6.1 and the edge cases that need no Mongo).
- [x] **23B** Write path: openings, bundle buy, `coll.add` join merge, `collection.remove` (`take` + exit snapshot `origins`), quantity PATCH. Tests per path.
- [x] **23C** Move paths: ownership move (collection and deck), mystery, scan undo, edit-log restore, portability JSON. Tests per path.
- [x] **23D** Backfill migration (H8) + test (idempotent, no guessing on ambiguous names).
- [x] **23E** Ledger service + `GET /api/trade/ledger(/…)` + tests with worked numbers (section 9).
- [x] **23F** Portfolio service + endpoint (single counting of reserved / deck copies) + tests.
- [x] **23G** Report changes (F2, linked / unlinked received) + tests; fix `Trade > Overview` numbers.
- [x] **23H** FE: api types (`lib/api/trade.ts`), `Trade > Ledger`, `Portfolio`, drawer origin line, Sold chip, Overview changes, routes in `sections.ts`, queryKeys + invalidation (a sale, an opening, a move must refresh the ledger), vitest.
- [x] **23I** Docs: this file section 12 "As built", README usage, architecture (data model + rules), decisions, roadmap, CLAUDE.md pointer.
- [x] **23J** Full test run once (`all`), commit, push, summary.

## 9. Worked example (use as a test)
Buy 2 x "30th Celebration Collection Box" at 88.00 each (cost 176.00). Open 1 (cost snapshot 88.00): pulls Charizard (market 60.00) and Pikachu (market 5.00), both NM, Own.
- Ledger line `opening`: cost 88.00, held 2 copies, held value 65.00, received 0.00, recovered 0 %, result 65.00 - 88.00 = **-23.00**.
- Move Charizard to Selling, sell for 70.00 with 7.00 fees and shipping 3.00: net 60.00. Line: received 60.00, recovered 68.2 %, remaining 28.00, held value 5.00, result 60.00 + 5.00 - 88.00 = **-23.00** (unchanged, the market value was realised at 60.00).
- Sell Pikachu for 8.00 (net 8.00): received 68.00, recovered 77.3 %, remaining 20.00, result **-20.00**.
- Trade > Overview: spent 176.00, received 68.00, net cash -108.00; the second box (still sealed) is 88.00 held at its market value in the portfolio.
- A card added by hand and sold for 10.00: received +10.00, counted in `received_unlinked`, no ledger line.

## 10. Acceptance
1. Opening a box and saving pulls creates origins on the pulled stacks (also when they join other stacks).
2. Own -> Selling -> sold keeps the link; the ledger line shows the real proceeds and the recovered %.
3. Gifted / removed pulled copies appear as "given away", never as recovered.
4. Bundle purchases keep their link when the cards joined an existing stack.
5. The portfolio value equals the sum of its groups and counts a reserved deck card once.
6. `Trade > Overview` shows linked and unlinked received; an opened box is no longer "unrecovered" after its pulls are sold.
7. Backfill links existing openings and does not guess ambiguous sales; running it twice changes nothing.
8. No float money, a missing price is `None`, tests use no network, FE uses theme tokens and the UI kit.

## 11. Prompt for the implementation session (copy this into a fresh session)

```
Read CLAUDE.md, then docs/investment-ledger.md completely (the spec, decisions H1-H9, work plan 23A-23J, worked example in section 9), plus the parts of docs/architecture.md, decisions.md ("Opening ...", cost / D8), bundles.md and copy-condition-and-bundle-add.md it points to.
Implement Step 23 on main (trunk-based, no branches), in the order of the work plan, tests first, one small conventional commit per item (23A-23I). Follow the repo rules: money in integer cents, missing price = None never 0, idempotent writes, no live network in tests, routers thin -> services -> db, FE only through web/src/lib/api/<domain>.ts and the UI kit with theme tokens.
Use the open-question defaults of section 7 unless I changed them. Where the code differs from what the spec says (for example how deck cards are valued or how the mystery snapshot works), follow the code, write the deviation down in section 12 "As built" of the spec, and tell me.
Run only the affected tests while working (scripts/test.sh, scripts/test.sh fe, always under timeout, one run at a time); run `scripts/test.sh all` once at the end. Never `docker compose down -v`; restart the app container after backend edits.
When everything is built: update docs (spec section 12 with numbers and deviations, README usage, architecture data model + rules, decisions, roadmap status, CLAUDE.md pointer), commit, then `git push` (this repo deploys from main; push is authorised for this task), and give me a summary of the changes: what was built, deviations, test numbers, what I should verify by hand (open a box, move and sell a pulled card, look at Trade > Ledger, Portfolio and Trade > Overview).
```

## 12. As built (2026-12-13)

**Commits** (one per work item on `main`): 23A `services/collection/origins.py` + `tests/collection/test_origins.py` (10); 23B + 23C write and move paths + `tests/collection/test_origins_paths.py` (15); 23D `db/migrate_origins_v1.py` + `tests/system/test_migrate_origins.py` (4); 23E `services/collection/ledger.py` + `tests/collection/test_ledger.py` (9); 23F `services/collection/portfolio.py` + `tests/collection/test_portfolio.py` (4); 23G report + `tests/trade/test_trade_report_ledger.py` (5); 23H FE (`pages/trade/Ledger.tsx`, `pages/overview/Portfolio.tsx`, `components/stack/OriginLine.tsx`, tests); 23I docs.

**Numbers.** Backend `scripts/test.sh all`: 1678 tests, 4 skipped, 55 s (4 workers; one failure on the first run was my own test comparing exit origins without the labels the API adds, fixed). Frontend `scripts/test.sh fe all`: 98 files, 563 tests, 87 s. `tsc --noEmit` clean. Real data after a `scripts/backup.sh` and an app restart: the boot backfill ran, `GET /api/trade/ledger` and `/api/trade/portfolio` answer on the real collection (a bundle line and an item line seen, groups add up).

**API as built.** `GET /api/trade/ledger?kind&status&since&until&q&limit&offset`, `GET /api/trade/ledger/{opening|bundle|item}/{id}` (404 for an unknown line), `GET /api/trade/portfolio`. `GET /api/trade/report` gains `received_linked`, `received_unlinked`, `opened_cost`; `unrecovered` fixed. Stack rows (`GET /api/collection`) and exit rows (`/collection/exits`, `/trade/sold`) carry `origins` with `label`, `cost`, `currency`, `date` resolved.

**Deviations from the spec (code wins, listed so you can veto):**
1. **Bundle on an owned stack priced by the bundle** (`buy` for `items`): the bundle origin covers only the stack's UNTRACKED copies (`min(untracked)`), not the whole stack, so an opening's pulls inside the same stack keep their opening link. Spec said "the stack quantity".
2. **Backfill of old exit rows** needs one opening with that box name AND the card among its pulls (spec: only the name). Stricter, never a wrong link. Old exits that match no opening get `origins: []` (key written, so later runs skip them).
3. **Bought-item lines** (H4) cost only the copies no origin claims: `unit price x (quantity - sum of origins)`. Without this a bundle stack would be counted twice (item line + bundle line). Exit rows of an opened box (reason `opened`) are not item lines: their cost is on the opening line.
4. **Deck cards**: the Pokémon "deck cards" are a separate inventory (`deck_cards`, no cost, no reservation of a stack id in the collection). They carry `origins` (moves to / from the collection, ownership move, patch, remove, deck listing sale all use `take`). The portfolio group "Deck cards" is that whole inventory, whether or not a deck reserves it; a collection stack reserved by an MTG deck stays in its own group. So a reserved copy is counted once by construction (tests: reserved deck card).
5. **Mystery boxes** (O3 default "keep"): the snapshot of an item now keeps `origins` of the copies that went in (`items[].origins`, `origins` is added to `SNAP_DROP` for the stack snapshot); dissolve / remove-item puts them back. While a product is `active` / `listed` the ledger counts those copies as `held_mystery` valued at the item's `unit_value`. When the product is sold, its cards are "not traced" on their line (the proceeds belong to the Others entry, no link).
6. **Deck listing sales** (`deck_sale`) delete deck cards with no exit row: those copies leave their line as "not traced", no recovery is claimed.
7. **Edit-log restore** needed no code: it restores only `acquired`; origins live in their own field. **CSV** unchanged, **JSON** export carries `origins`, import ignores it.
8. **Portfolio groups** are a partition: deck cards -> sealed -> slabs -> Others -> raw singles by side (own / selling). So "Own" and "Selling" are raw singles; Sealed and Slabs are not split by side. Mystery products are an Others entry at their asking price (the cards inside already left their stacks).
9. **Received per sold copy** of an origin = `net x origin copies / exit copies`, half up, integer (`origins.share`); several origins in one exit row may differ from the row net by a cent.
10. `unrecovered` (F2): gifted / removed rows (not opened boxes) + the cost of an opening whose pulls were ALL given away (nothing held, sold or mystery). The old number counted every opened box.
11. Money in other currencies than EUR: a line keeps its own currency, totals add EUR only, `currency_other` lists the rest, `result` / `recovered_pct` are `null` for a non-EUR line.

**Known limits.** A stack where untracked copies were sold first shows no recovery for the pulled copy until it is sold (H3, by design). `purchases.rows` / the ledger scan every stack and exit row on each request (about one valuation pass, cached rows reused); fine for one user. Copies cannot be identified, so a stack of 3 with 1 pulled cannot say which copy number is the pulled one.

**Verify by hand:** open a sealed box with pulls (Singles > the box > Open), move a pulled card Own -> Selling, sell it with fees, then look at Trade > Ledger (line recovered %), Overview > Portfolio (groups add up), Trade > Overview (received linked vs without a record, box no longer "unrecovered").
