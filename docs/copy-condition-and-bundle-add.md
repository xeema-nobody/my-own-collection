# Step 22: copy-condition follow-ups and "Buy a bundle" (add and price in one go)

**Status:** **built 2026-12-09** (22A-22I, nothing skipped; deviations and numbers in section 13). Sections 1-12 are the spec as planned; section 3 ("What exists") describes the state BEFORE this step (checked 2026-12-09).
**Rules that apply:** trunk-based on `main` (CLAUDE.md), tests first for every money rule and every API, run only the affected tests while working (`scripts/test.sh`, `scripts/test.sh fe <files relative to web/>`), `timeout` on long runs, never `docker compose down -v`, never read `.env`, money = integer cents, missing price = `None` never 0, FE uses the UI kit and theme tokens only.

## 1. The request (user, 2026-12-08 / 09)

1. **Copy condition (built 2026-12-08, commit `8c70050`).** "In the copy of the card I should also see and change the condition (NM, EX, ...)". A stack of 2 identical scans stays one row (qty 2); each copy shows its own pictures and a condition select. This is built; this step fixes the gaps found afterwards (Part A).
2. **Bundle purchase, "add and price in one go".** "How do I add a bundle purchase: not selling cards but buying some together for one price, with the calculation of how much each card costs related to the % of the market price, like the bundle sell." And: **"the cards I purchase together go to my own collection Singles by default."** (Part B.)

## 2. Summary of the answers

- A bundle purchase **already exists** for stacks you own (Step 18: select 2+ stacks on Singles / Slabs / Sealed / Others, press **Bundle purchase**, type what you paid, the cost is split by reference price). What is **missing** is buying cards that are **not in the collection yet** (decision D11 / item 18H of `docs/bundles.md`, never built): today you must add the cards first, then select them. Part B builds the missing flow: pick cards, set copies / variant / language / condition, type the total **or** the % of market, see the cost per card and the % live, confirm. The cards are created with their cost and land in **Own** by default.
- The split is **proportional to the reference (market) price**, so with the plain rule every card costs the **same % of its market price** (the bundle's %). That is the same maths as the bundle sell and it is what the user asked for ("related to the % using the market prices"). A typed reference price per card (a "weight") shifts the shares when you think a card is worth more or less than the market says; then the % per card differs and is shown per card.

## 3. What exists today (checked in the code 2026-12-09)

| Area | Fact | Where |
|---|---|---|
| Bundle purchase of owned stacks | `plan_purchase` / `preview_purchase` / `buy`: items are existing stack ids, weight = our value per copy (`round(value / quantity)`) or a typed weight, `allocate(total, weights)` (largest remainder, cents add up), cost per copy = `round(share / quantity)` via `acquisition.apply_patch(action="bundle")`, one `collection_bundles` record (`kind: "purchase"`). Own rows are allowed (cost only). | `app/services/trade/bundles.py`, `app/api/bundles.py`, `BundlePurchaseIn` in `app/db/models.py` |
| Bundle purchase UI | Collection bulk bar button **Bundle purchase** (>= 2 picked) opens `components/bundle/BundlePurchase.tsx` (table, fetch missing prices, inline price for Others, total, date, source, note, live preview). `+ Add > Bundle purchase` only links to Singles ("select 2+ stacks"). | `web/src/components/bundle/`, `web/src/app/AddMenu.tsx` |
| Purchases history | `Trade > Bought` lists stacks with a cost (owned, Own included) and exit snapshots, bundle purchases grouped once. | `app/services/trade/purchases.py`, `web/src/pages/trade/Bought.tsx` |
| Valuation of a card you do not own | `collection.valuate_items(db, virtual_items)` values virtual one-copy items (the wishlist does it with `_id` = wish id). | `app/services/collection/collection.py` `valuate_wishlist` |
| Add a stack | `collection._add(CollectionIn)`: upsert by `stack_key` (card, variant, language, condition, grader, grade, cert, `|own` suffix), `$inc quantity`, cost merged with `acquisition.weighted_merge` when the stack exists. `CollectionIn.ownership` default `selling`, `CollectionIn.acquired` optional. | `app/services/collection/collection.py` |
| Copy condition (built) | `collection_items.copy_conditions {"<copy>": "<cond>"}` = only the copies whose condition differs from the stack's `condition` (the stack key does not change). Pure helpers `copies.conditions / condition_of / conditions_after / condition_patch`; `PUT /api/collection/{id}/copies/{copy}/condition`; renumbered on remove / quantity patch / scan undo / add-merge prune; used by the Vinted title + description of one copy, the Cardmarket sheet (one line per condition), the list filter + facets; FE `lib/conditions.ts`, select in each Copy block of the sale panel (selling stacks). `Condition` now has `EX`. | `app/services/collection/copies.py`, `app/services/collection/collection.py` `set_copy_condition`, `web/src/components/collection/SalePanel.tsx` |

## 4. Findings (problems and gaps)

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| F1 | **Bug in the shipped copy condition: a partial move between Own and Selling copies the source's overrides to the new stack.** `ownership_move._fresh` copies every field of the source except `_id, sale, stack_key, placements`, so `copy_conditions` (numbered for the SOURCE stack) is copied verbatim to a new stack that holds the **top** copies. The moved copies get the wrong conditions (copy 1 of the new stack gets the override of the source's copy 1). The source keeps overrides for numbers above its new quantity (stale, hidden by the quantity range, but they come back when copies are added; `_add` now prunes them, other growth paths do not). | `app/services/collection/ownership_move.py:44-47, 80-83`; the moved copies are the top ones (`copies_svc.drop(... range(q - qty + 1, q + 1))`) | wrong data after "Move 1 to Own" on a stack with mixed conditions. Fix first (22A). |
| F2 | Merging into a twin loses the moved copies' conditions: ownership move into an existing twin (partial or whole), the moved copies become copies `twin.quantity + 1 ..` of the twin, their condition is not carried (they read as the twin's condition). | `ownership_move.py:84-92` | a condition set per copy silently resets when a stack changes side. |
| F3 | Other shrink paths leave stale overrides and drop the condition of the leaving copies: `deck_cards.move_to_deck` (Deck cards have **no condition by design**, `condition` is always null), `mystery._shrink` / the product snapshot (`stack` snapshot includes `copy_conditions`; dissolve restores it onto a stack with another quantity). | `deck_cards.py:209`, `mystery.py:120-129,156-162` | stale numbers; after Deck <-> Collection round trip the condition is the one chosen in the move dialog (as before the feature). |
| F4 | **Own stacks have no condition select.** The per-copy select lives in the sale panel, which is not shown for Own rows (they cannot be published). The user's own collection is exactly where conditions matter. | `StackDrawer.tsx:56-58` | cannot fix the condition of an Own card. |
| F5 | Export / import (`portability`) carries `condition` per stack only, not `copy_conditions`. | `services/system/portability.py` | a backup CSV loses per-copy overrides (the Mongo dump keeps them). Documented limitation, optional 22C. |
| F6 | **A bundle purchase needs the items to exist first.** `BundleItemIn.id` is a stack id; there is no way to buy cards that are not in the collection. The `+ Add > Bundle purchase` entry only says "select 2+ stacks". | `BundlePurchaseIn`, `AddMenu.tsx` | extra manual steps (scan / add each card, then select, then bundle). |
| F7 | A bundle purchase cannot take a **percentage** ("I paid 70 % of market") and does not show the % per card. The preview has `adjustment_pct` (saving vs reference) for the bundle only. | `plan_purchase` | the user has to compute the total by hand. |
| F8 | Added by a bundle purchase today: nothing sets Own / Selling; stacks keep whatever they had (default `selling`). | `buy()` | the user wants Own as the default for cards bought together. |

## 5. Decisions (the user answers or overrides; defaults apply meanwhile)

| # | Question | Default |
|---|---|---|
| G1 | **Where do cards bought in a bundle go?** | **Own** (the user's own collection, Singles tab Own scope), chosen in the dialog by a switch **Add to: Own / Selling**, default Own. Applies to NEW stacks only. Existing stacks in a bundle keep their side (their cost is patched in place, as in Step 18). A card that joins an existing stack of the same side merges into it (weighted cost). Own rows cannot be published or sold until moved to Selling (existing rule D8 of Step 18, `Move to Selling`). |
| G2 | **What can be added new in v1?** | Raw **Singles** (card, variant, language, condition, copies). Sealed, Others and slabs: add them with their own dialogs first, then use the existing selection-based Bundle purchase (or mix, see G3). |
| G3 | **Mixed bundles?** | The **API** accepts both in one request (`items` + `new_items`, one `allocate`). The **UI** does not mix in v1: the new dialog is for new items only, the selection-based dialog stays for existing stacks. |
| G4 | **Percent.** | The dialog has **Paid** (money) and **% of market** (number); typing one fills the other from the reference total (`total = round_half_up(reference x pct / 100)`). The API takes `total` **or** `percent` (exactly one, 422 otherwise); with `percent` the server computes `total` from the reference and returns both. |
| G5 | **Reference price of a card not owned.** | Same chain as the wishlist / owned value (`valuate_items` on a virtual item with the chosen variant / language / condition); typed weight overrides; "no price" blocks the confirm until typed or fetched (same rule as Step 18). **Fetch missing prices** fetches by card id for the not-owned cards (reuse the existing bulk fetch the owned-stack dialog calls; check its signature, it takes stack ids today: add a `card_ids` mode if needed, never fetch without the user pressing the button). |
| G6 | **Same card already in the collection** (same key and side). | The new copies **join** that stack (`_add` does it): cost = weighted average (existing rule). The member row says "joins your stack of N" in the preview; `bundle_id` is **not** put on the merged stack (its cost is a mix, the Bundle badge would lie); the record keeps `merged: true`. |
| G7 | **Condition of copies bought together.** | One condition per row in the dialog (default NM). Different conditions of the same card = two rows (they are two stacks anyway) or, after adding, the per-copy select. |
| G8 | **Copy-condition follow-ups.** | A1 (F1) bug fix, A2 (F2, F3) carry / prune conditions in every move path, A3 (F4) condition select for Own stacks. F5 (CSV) optional. Deck cards stay without condition (documented). |

## 6. Part A: copy condition follow-ups

### 6.1 Rule that every path must follow

A stack's copies are numbered `1..quantity`. Any code that **removes copies** removes them by number; any code that **moves copies into another stack** appends them at the end of the target. The per-copy condition travels with the number. Pure helpers (extend `app/services/collection/copies.py`, all pure, no db):

- `condition_patch(item, removed)` (exists): `($set, $unset)` for the source after `removed` copies left.
- `conditions_of_copies(item, numbers) -> list[str | None]` (new): the conditions of those copies, in order (`conditions(item)[n]`).
- `appended_patch(target, new_conditions) -> ($set, $unset)` (new): overrides of `target` after copies with these conditions were appended after `target["quantity"]`; an entry equal to the target's own `condition` is not stored; no override left = `$unset`.
- `fresh_conditions(base_condition, conditions) -> dict | None` (new): `copy_conditions` of a **new** stack created for copies with these conditions (same stack condition, so the key is unchanged): `{str(n): c}` for `c != base`.

### 6.2 Changes per path

| Path | Change |
|---|---|
| `ownership_move._one_collection` | `moved = top qty copies` (numbers `q - qty + 1 .. q`); `conds = conditions_of_copies(it, moved)`. **Whole stack, no twin**: nothing (same doc). **Fresh target** (`_fresh`): exclude `copy_conditions` from the copied fields and set `fresh_conditions(it.condition, conds)`. **Twin**: `appended_patch(twin, conds)` in the same `update_one` as the `$inc`. **Source after a partial move**: `condition_patch(it, moved)`. **Whole + twin**: source is deleted, conds = all copies of the source. |
| `deck_cards.move_to_deck` | Deck cards have no condition: the moved copies' conditions are not kept (documented, as for the stack condition today). Source shrink: `condition_patch(it, top)` (prune). |
| `deck_cards.move_to_collection` | unchanged (one condition chosen in the dialog for all moved copies). |
| `mystery._shrink` / `_take` / dissolve | add `copy_conditions` to `SNAP_DROP` (the snapshot must not carry numbers of a stack that changes quantity); `_shrink` of a collection source applies `condition_patch(it, top)`. Conditions of copies that went into a mystery box are not restored on dissolve (documented). |
| `openings`, `purchases`, `bundles`, `sale.set_sale` | unchanged. |
| `portability` (optional 22C) | export writes one row per condition of a stack (quantity split, like the Cardmarket sheet); import already merges by key, so a round trip keeps the numbers per condition but not which copy number (documented). |

### 6.3 UI: condition select for Own stacks (A3)

New `components/stack/CopyConditions.tsx` shown in `StackDrawer` for **Own** raw stacks (where the sale panel is not): a section "Copies" with one row per copy (thumbnail of its cover photo, `Copy N`, condition select). The select itself is extracted from `CopySale` into `components/stack/CopyConditionSelect.tsx` (props `id`, `copy`, `condition`) and used by both. Not shown for slabs, sealed, Others (same rule as the API). Stack with 1 copy: the same select. Tests: `CopyConditions.test.tsx` (renders per copy, change calls `PUT .../copies/N/condition`), `SalePanel.test.tsx` keeps passing.

## 7. Part B: Buy a bundle (add and price in one go)

### 7.1 The maths (same as the bundle sell, checked)

Reference price per copy `r_i` (our value, or typed), copies `q_i`, weight `w_i = r_i x q_i`, reference total `R = sum(w_i)`, paid `P`. Share of row `i` = `P x w_i / R` (`allocate`, largest remainder: cents add up). Cost per copy = `round_half_up(share / q_i)` (`per_copy`). **% of market** of the bundle = `P / R x 100`; of row `i` (`market_pct`) = `share_i / (market_i x q_i) x 100`, where `market_i` is **our value** per copy (not the typed weight; a row with no market price has no `market_pct`). With no typed weight every row has the bundle's % (within one cent); with a typed weight the rows differ, which is the point of showing it per row. Compute % with `Decimal` / integer maths, round half up to one decimal (never float `round`).

Worked examples (each becomes a test):

1. **Percent.** Three cards at market 10.00, 5.00, 5.00 (R = 20.00), paid 14.00 = **70 %**: shares 7.00 / 3.50 / 3.50, per copy 7.00 / 3.50 / 3.50. Typing **70 %** gives total 14.00 (`round_half_up(2000 x 70 / 100)` = 1400).
2. **The Step 18 example.** Market 25 + 20 + 20 = 65, paid 50 = 76.9 %: shares 19.23 / 15.39 / 15.38 (1923 / 1539 / 1538 cents, sum 5000), `market_pct` per card 76.9 / 77.0 / 76.9 (1923/2500, 1539/2000 = 76.95 -> 77.0, 1538/2000).
3. **Quantity.** One row of 3 copies at 2.00 + one of 1 copy at 4.00 (R = 10.00), paid 7.00: shares 4.20 / 2.80, per copy 1.40 / 2.80, 3 x 1.40 = 4.20 exact; with paid 7.01 the row of 3 gets share 4.21, per copy 1.40 (rounding diff +0.01 shown).
4. **Typed weight.** Same as 3 but the 4.00 card is typed as 2.00 (the user thinks it is worth less): weights 6.00 / 2.00, R = 8.00, paid 7.00 (87.5 % of R): shares 5.25 / 1.75, per copy 1.75 / 1.75; `market_pct` against OUR value (6.00 / 4.00) = 87.5 % / 43.8 %.

### 7.2 Data model and API (additive, no migration)

`BundlePurchaseIn` (extend, backwards compatible):

```
items: list[BundleItemIn] = []           # existing stacks (Step 18), now optional
new_items: list[BundleNewItemIn] = []    # cards not owned yet
total: int | None  (>= 0)                # exactly one of total / percent
percent: float | None (0 <= x <= 1000)
ownership: Ownership = "own"             # side of the NEW stacks only (G1)
currency, date, source, note             # unchanged
# validator: len(items) + len(new_items) >= 1, <= 100; total xor percent
BundleNewItemIn: key (client row id, optional, unique), card_id, variant?, language="en", condition="NM", quantity (1..99), weight? (cents per copy)
```

`plan_purchase` additions: for each new item the card must exist (404-style row error `422`), raw single only (`kind` not sealed / other, G2); virtual item `{_id: key, card_id, variant, grading: None, language, condition, quantity}` through `valuate_items` for the reference price; row fields as today plus `new: true`, `key`, `ownership`, `joins: {stack_id, quantity} | null` (a stack with the same key and side exists), `market_pct` (share / (our value x copies) x 100, one decimal; none when we have no market price). Bundle fields added: `percent` (paid / reference x 100, one decimal; this is `100 - adjustment_pct`), `total` (computed when `percent` was sent), `new_count`, `joins_count`.

`buy` additions: validate all first (as now); existing stacks as today; for each new row `collection.add(CollectionIn(card_id, variant, language, condition, quantity, ownership, acquired={type: "purchased", price: per_copy, currency, date, source, bundle_id (not when it joins an existing stack, G6)}))`; member record gets `created: true`, `merged: bool`, `ownership`, `stack_id` from the add result. The record is written even on a partial failure (status `partial`, as today). `type_conflict` from `add` goes to the member (`conflict: true`) and a note in the result. Valuation cache is bumped by `add`.

Routes: unchanged (`POST /api/collection/bundles/purchase/preview`, `POST /api/collection/bundles/purchase`). The scan gate (`PHONE_ALLOWED`) is **not** touched: laptop only.

Fetch missing prices for not-owned cards: check what the dialog calls today (`api.fetchPrices({mode: ...})`); add a `card_ids` mode on the existing endpoint if it only takes stack ids; it runs as a normal job (`jobs` collection), never automatic.

### 7.3 UI

- **Entry:** `+ Add > Buy a bundle` (rename of "Bundle purchase", hint "cards bought together for one price") opens the dialog on Singles through `?add=bundle` (like `?add=sealed`); `AddMenu.test` and `sections.ts` expectations updated. The bulk-bar **Bundle purchase** for owned stacks stays as it is.
- **Dialog `components/bundle/BundleBuy.tsx`** (reuses `useBundleDialog` / `useBundlePreview`, `BundleTable`, `BundleResult`, `MoneyInput`, UI kit):
  1. **Add cards:** search box (catalog search, same call as Add a card; pick a result to add a row), rows with card thumb + name + set #number, **Variant** select (from the card's variants, `variantLabel`), **Language**, **Condition** (NM / EX / LP / MP / HP / DMG, default NM), **Copies** stepper, **Market per copy** (our price with source badge; editable = weight; "no price" in the warning colour), remove row.
  2. **Fields:** **Paid (EUR)** and **% of market** (typing one fills the other, G4), Date (today), Source (where bought), Note, switch **Add to: Own | Selling** (default **Own**, G1).
  3. **Preview (live, debounced like the other dialogs):** per row the cost per copy, row cost, **% of market**; footer: market total (real value), paid, **% of market**, saving / premium, rounding difference; "joins your stack of N" badge; errors in the warning colour; **Fetch missing prices** button when a row has no price.
  4. **Confirm** creates the stacks. Result notice: totals, the number of new stacks, where they went (link to Singles with the Own scope), merged ones, and `Trade > Bought` link.
- Theme tokens only, no native selects, `aria-label`s as the other dialogs (tests rely on them).

### 7.4 Edge cases (each needs a test)

Card not in the catalog (422 row error); sealed / other card id (422, G2); quantity 0 or > 99 (422); the same card + variant + language + condition twice in one request (merge into one row or 422: **422** "duplicate row"); a row with no price and no typed weight (422, blocks confirm); all prices 0 and no typed weight (422, as Step 18); `total` and `percent` both or neither (422); `percent` 0 (cost 0 per copy is allowed, `price: 0` is "free", not None); total 0; a stack with the same key exists on the same side (joins, weighted cost, no `bundle_id`, `merged: true`); a stack with the same key exists only on the **other** side (a new stack on the chosen side, no merge); currency other than EUR (kept, as Step 18); mixed request with existing stacks and new items (both priced in one `allocate`); partial failure half way (record `partial`, HTTP 500 message, the created stacks stay); idempotency: pressing confirm twice creates two bundles (documented, the dialog disables the button while pending and shows the result).

### 7.5 Interaction with the rest

- `Trade > Bought` and the report need no change (they read stacks with a cost; Own rows included, bundle purchases grouped by `bundle_id`): add a test that a bundle bought into Own appears once as one line with the exact total.
- Dashboard / value: Own stacks are outside the selling totals (`summary.own`); the new stacks follow the existing Own rules. No alert / snapshot change.
- Phone scan flow, deck builders, pricing, scheduler, extension: untouched.

## 8. Work plan (build in this order, tests first, one small commit per item, on `main`)

Part A
- [x] **22A Fix the move paths (F1, F2, F3).** Pure helpers + `ownership_move`, `deck_cards.move_to_deck`, `mystery` changes of section 6.2. Tests (`tests/collection/test_copy_condition_moves.py`): partial move of top copies with mixed conditions to a fresh stack, to a twin, whole stack to a twin (numbers appended after the twin's), source renumbered / pruned, deck move prunes, mystery snapshot drops `copy_conditions`, no stale override survives a later `+1 copy`.
- [x] **22B Own stacks condition select (F4).** `CopyConditionSelect`, `CopyConditions`, drawer wiring, tests.
- [x] **22C (optional) CSV export per condition (F5).**

Part B
- [x] **22D Models + pure maths.** `BundleNewItemIn`, `BundlePurchaseIn` validator (items / new_items / total xor percent / ownership), `percent -> total` helper (`round_half_up`, integer maths), `pct_of` helper. Tests for the four worked examples of 7.1 and the validators.
- [x] **22E Plan / preview for new items.** `plan_purchase` with `new_items` (virtual valuation, `joins`, per-row `market_pct`, bundle `percent`), errors per 7.4. Tests (API level through `/purchase/preview`).
- [x] **22F Apply.** `buy` creates the stacks with cost, ownership, merge rule, member record, partial failure. Tests (`tests/trade/test_bundles_new_items.py`), plus the `Trade > Bought` check.
- [x] **22G Fetch missing prices for not-owned cards** (`card_ids` mode if needed). Tests.
- [x] **22H FE dialog `BundleBuy.tsx`, Add menu entry, `?add=bundle`, api calls and types (`lib/api/collection.ts`), tests** (`BundleBuy.test.tsx`: add two cards, type 70 %, preview shows 7.00 / 3.50 / 3.50, switch to Selling, confirm sends `new_items` + `ownership`; Add menu test).
- [x] **22I Docs, full runs, commit, push, summary** (section 11).

## 9. Acceptance

- A partial move of a stack with mixed conditions keeps every copy's condition on both sides (test).
- An Own stack shows a condition select per copy and changing it works (test).
- Buying three new cards for 14.00 (market 20.00) creates three Own stacks with costs 7.00 / 3.50 / 3.50, one `collection_bundles` record of kind `purchase` (total 1400, members with `created: true`), `Trade > Bought` shows one bundle line of 14.00, the Singles Own scope shows the cards, Selling totals do not change.
- Typing 70 % gives the same result as typing 14.00; typing 14.00 shows 70.0 %.
- The Step 18 dialogs and tests are unchanged and green.

## 10. Test plan notes

Backend files: `tests/collection/test_copy_condition_moves.py`, `tests/trade/test_bundles_new_items.py`, extend `tests/trade/test_bundles_purchase.py` only for the validator. Frontend: `components/stack/CopyConditions.test.tsx`, `components/bundle/BundleBuy.test.tsx`, `app/AddMenu.test.tsx` (if present). Run only these while working; run `scripts/test.sh all` and `scripts/test.sh fe all` **once** before the final commit (CLAUDE.md), wrapped in `timeout`.

## 11. Docs to update when built

`docs/bundles.md` (section 12 / 14: D11 / 18H built, link here), `docs/architecture.md` (`copy_conditions` bullet written 2026-12-09, add: move paths, `BundleNewItemIn`, the purchase flow, record fields `created / merged / ownership`), `docs/decisions.md` ("Copy condition" written 2026-12-09, add G1-G8 as built), `docs/roadmap.md` (Step 22 ticks + log rows, table row 2k), `docs/README.md` (usage: condition per copy, Buy a bundle), this file (status + deviations + numbers), `CLAUDE.md` (docs list + layout line for `BundleBuy`, `CopyConditions`).

## 12. Prompt for the implementation session (copy this into a fresh session)

```
Implement docs/copy-condition-and-bundle-add.md (Step 22) in /Users/xeema/xeema/projects/nobody/my-own-collection.

Read first: CLAUDE.md, docs/copy-condition-and-bundle-add.md (the whole file, it is the spec: sections 4-9), docs/bundles.md (sections 5, 12, 14), docs/architecture.md bullets "Bundles (Step 18)" and "collection_items.copy_conditions", app/services/trade/bundles.py, app/services/collection/copies.py, app/services/collection/ownership_move.py, app/services/collection/collection.py (`_add`, `set_copy_condition`), web/src/components/bundle/*, web/src/components/collection/SalePanel.tsx, web/src/components/stack/StackDrawer.tsx.

Rules: work directly on main (no branches, no worktrees); small verified commits, conventional messages, one per work item 22A..22H (the pre-commit hook runs the staged backend tests, tsc and vitest related; do not use --no-verify). Tests first for every money rule and every API. While working run only the affected tests (`timeout 600 scripts/test.sh <files>`, `timeout 600 scripts/test.sh fe <files relative to web/>`, one run at a time). Money = integer cents, missing price = None never 0. FE: UI kit and theme tokens only, no native selects, FE calls only through web/src/lib/api. Never read or print .env, never `docker compose down -v`, never touch temp/. Never alter the user's real stacks: use the test database; if you check on the running app, use throwaway items and remove them, and run scripts/backup.sh first. The worked examples of section 7.1 must come out to the cent as tests. Defaults G1-G8 of section 5 apply (cards bought together go to Own by default, switchable to Selling in the dialog).

Order: 22A (fix the move paths, bug F1), 22B (Own condition select), 22D, 22E, 22F, 22G, 22H, optional 22C only if time allows (say so in the summary if skipped). If the spec and the code disagree, trust the code, fix the spec and say so in the summary.

When everything is built:
1. Run once: `timeout 900 scripts/test.sh all` and `timeout 900 scripts/test.sh fe all` (in the background, once each, no polling loops); fix what fails (forward on main).
2. Update ALL the docs listed in section 11 (what was built, deviations, numbers, the status line of this file and of the roadmap Step 22 section; keep CLAUDE.md current).
3. Commit the docs, then push to origin main (`git push origin main`): the user explicitly asked for the push in this task so the change gets deployed; nothing else is pushed without being asked.
4. Restart is not needed for the web (vite dev); for the backend run `docker compose restart app`.
5. Finish with a short summary for the user: what changed (Part A, Part B), the files and commits, test results (counts), deviations from the spec, what was not built, anything the user must check by hand.
```

## 13. As built (2026-12-09)

**Commits (main):** 22A `42a95a8` (move paths), 22B `7883208` (Own condition select), 22C `760fd15` (CSV per condition), 22D-22G `12b262a` (models, plan / preview, buy, fetch test: one commit, they share the same service and test file), 22H `1a18c5e` (BundleBuy, Add menu), docs + shape-test fix in the last commit.

**Numbers.** Backend `scripts/test.sh all`: 1622 passed, 4 skipped (about 72 s). New: `tests/collection/test_copy_condition_moves.py` (9), `tests/trade/test_bundles_new_items.py` (27 collected, 25 functions, including the four worked examples of 7.1 to the cent), one test in `tests/system/test_portability.py`. Frontend `scripts/test.sh fe all`: 553 passed in 95 files; new: `CopyConditions.test.tsx` (2), `BundleBuy.test.tsx` (4), one Add menu test. `tsc --noEmit` clean.

**Deviations from the spec (code wins, spec text above left as planned):**
- API types and calls live in `web/src/lib/api/bundles.ts` (Step 20C split), not `lib/api/collection.ts`.
- 22G needed **no backend change**: `POST /api/admin/prices/fetch {cards: [ids]}` already accepts any catalog card id (not only owned ones) and runs as a `price_fetch` job. A test proves it for a card that is not owned; the dialog button sends exactly `{cards: [...]}`.
- `percent` is a `Decimal` in the model (0..1000), not a float, so no float maths touches the money.
- Member records of EXISTING stacks in a mixed request are unchanged (no `created` key); only new rows carry `created / merged / ownership / conflict`, plus `variant / language / condition`.
- The preview rows of existing stacks also got `market` and `market_pct` (the same fields as new rows), so the shared table logic is uniform. A row with a typed weight and no market price has `market_pct: null`.
- A new row that would join a stack that is also listed in `items` is a 422 row error ("use one of the two"): not in the spec, needed so one stack is never priced twice.
- The bundle record also stores `ownership` when it added cards; `total` in the record is the computed total (also for `percent` requests).
- JSON export now carries `copy_conditions` per stack (read-only information; import ignores it). Only the CSV is split per condition (22C).
- `web/src/lib/api.shape.test.ts` was red since the copy-condition commit (`setCopyCondition` missing from the expected list: the pre-commit hook only runs related tests); fixed here.

**Not built / limits:** UI does not mix owned stacks and new cards in one dialog (API does, G3). Sealed, Others and slabs cannot be added in the dialog (G2). Pressing confirm twice creates two bundles (documented; the button is disabled while pending). Conditions of copies that went into a mystery box are not restored on dissolve; Deck cards keep no condition.
