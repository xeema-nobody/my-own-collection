# Bundles: sell and buy several items for one price (roadmap Step 18)

**Status:** **built 2026-12-07** (18A-18G; 18H not built, needs the user's go). See section 12 for what was built and the deviations.
**Rules that apply:** trunk-based on `main` (CLAUDE.md), tests first for the money maths and every API, run only the affected tests while working (`scripts/test.sh`, `scripts/test.sh fe <files>`), `timeout` on long runs, never `docker compose down -v`, never read `.env`, money = integer cents, missing price = `None` never 0.

## 1. The request (user, 2026-12-07)

On Vinted a buyer can pick several of my publications, make **one offer** for all of them, I can counter, and when we agree the sale is made for the whole bundle at a price that is **not** the sum of the listing prices. Example: 4 cards listed for 13.50 in total, sold together for 12.00.

1. **Sell as a bundle.** Select several published items, define the price the bundle sold for, mark them all sold at once. The money goes to my sales record ("account": what I sold and for how much). Each item should also get its own *final price* so P/L per item stays right: the discount is shared in proportion to each item's weight in the bundle.
2. **Bundle purchase.** Same idea for buying: I paid one price for several items. Show each item's reference price (our price, fetched if missing, editable by me because I may think the average is high or low), the "real value" (sum), and split what I really paid in proportion. That becomes each item's cost, so P/L is right when I sell it.
3. **Everything, not only cards.** Singles first, but sealed, others and slabs must work the same way ("if we don't have a price for something I can add it myself").

### 1.1 The maths, with the user's examples (checked)

**Sale.** Weights `w_i`, bundle sold for `T`. Share of item `i` = `T x w_i / sum(w)`. Same as "discount shared by weight": the discount `D = sum(w) - T` is taken off each item as `D x w_i / sum(w)`.
- 20 + 10 sold for 24: D = 6, items lose 4 and 2, final **16 and 8** (the request wrote "17 and 8": 16 + 8 = 24, so 16 is the consistent number).
- 4 cards, listed 13.50 in total, sold for 12.00: every item keeps 12 / 13.5 = 88.9 % of its listed price.

**Purchase.** Reference prices `r_i` (x quantity), paid `P`. Share of item `i` = `P x r_i / sum(r)`.
- Reference 25 + 20 + 20 = 65, paid 50: 25 -> 50 x 25/65 = **19.23**, 20 -> 50 x 20/65 = **15.38** each (the request wrote 60 as the sum: 25 + 20 + 20 is 65). Check: 19.23 + 15.38 + 15.38 = 49.99, so one cent is handed out by the rounding rule below (19.23 / 15.39 / 15.38 = 50.00).

**Rounding rule (both).** Work in integer cents. Floor every share, then give the missing cents (at most `n - 1`) one by one to the items with the biggest fractional remainder; a tie goes to the item that comes first in the list. The shares **always add up exactly** to the total typed by the user.

## 2. What exists today (findings, checked in the code 2026-12-07)

| Area | Fact | Consequence |
|---|---|---|
| Everything is a stack | Singles, slabs, sealed (`kind: sealed`) and others (`kind: other`) are all `collection_items` stacks on a catalog entry in `cards`. Sale, ownership, places, photos, valuation work the same for all (`services/sealed.py`, `services/others.py`). | One bundle implementation covers all kinds; no per-kind code. |
| Cost | `acquired = {type, price (cents PER COPY), currency, date, source}` on the stack (`services/acquisition.py`). Edits go through `apply_patch` (logged in `collection_edits`, restorable) and bump the valuation cache. P/L = value - cost, only where cost > 0 (`cost_stats`). | A bundle purchase only has to write a per-copy price into `acquired` of each stack. P/L then works unchanged. |
| Sale | `collection.remove(reason="sold", price per copy, fees + shipping for the whole sale, platform, copy)` writes one `collection_exits` row per call with the cost snapshot and `realised = price x qty - fees - shipping - cost x qty` (`realised()`), then shrinks or deletes the stack. Guards: own rows cannot be sold, deck-reserved copies cannot leave, mystery boxes (`mystery.guard_remove`). | A bundle sale = N calls of `remove` with computed prices plus a shared bundle id. Reuse it, do not fork it. |
| Sales record | `sale.report()` sums `collection_exits` (revenue = price x quantity, fees, shipping, realised, days to sell); the exits list is shown in Settings > Data (`collectionExits`). | The "account" already exists. Bundles must feed it with exact totals (see 3.1, `total`). |
| Bulk selection | Collection page keeps a `picked` set with a bar of bulk actions (fetch prices, move place, move ownership, Remove) on every kind page. Bulk remove is whole stacks, no price. | The entry point for both bundle actions is that bar. |
| Weights | Asking price per listed copy: `sale.listed_base(item)` (lowest listing price per copy, base cents). Value per copy: valuation row `value / quantity`. Others and non-Pokemon sealed: `manual_price` on the entry (`others.set_price`). | Weight source order for a sale: listing price, else our value, else typed by the user. For a purchase: our value, else typed. |
| Currency | Listings freeze `asking_base` (base currency). Exits carry a currency; `realised` is `None` when cost and sale currency differ. | Shares are ratios, so currency does not matter for the split; the bundle total is entered in one currency (default EUR). |

## 3. Decisions

- **D1 Stack-level, reuse the existing paths.** A bundle never touches stack fields directly: sale goes through `collection.remove`, purchase through `acquisition.apply_patch`. Valuation cache bumps, edit log, delist hints, mystery / reservation guards all come for free.
- **D2 One new collection `collection_bundles`** (history + audit): who was in it, weights, shares, total, discount. Exits and stacks keep a `bundle_id` link.
- **D3 Server owns the maths.** One pure function `allocate(total, weights)` (section 1.1) and a **preview** endpoint per kind, so the dialog shows the exact numbers that will be written. The FE does no money maths except display.
- **D4 Weights are editable.** Defaults come from the listing price / our price; the user can overwrite any weight (the "I think the average is high" case) and must fill the ones that are missing. A bundle cannot be confirmed while a weight is missing (never invent 0).
- **D5 Exact totals.** Exits get a `total` field (cents, the money for the whole row). For a normal sale `total = price x quantity`; for a bundle row it is the allocated share (exact, even when it does not divide by the quantity); `price` stays the per-copy figure (`round(total / quantity)`). `sale.report()` and `realised` use `total` when present. Without this the report would drift by cents on multi-copy stacks.
- **D6 Fees and shipping** of the bundle are optional and split with the same weights (same rounding rule), so every exit row has its own `fees` / `shipping_paid` and `realised`.
- **D7 Purchase cost keeps the existing per-copy model.** `acquired.price` is per copy, so a stack of `q` copies stores `round(share / q)`; the exact share is kept in the bundle record. The difference is below `q / 2` cents per stack and is shown in the preview when it is not zero.
- **D8 Ownership.** Own-collection rows cannot be sold in a bundle (same guard as a sale). They can be part of a bundle **purchase** (cost only).
- **D9 No undo for a sale** (same as `remove` today; the bundle record keeps the full data). A purchase is restorable through the existing stack edit log (action `bundle`), and a bundle purchase can be re-applied to a stack that already has a cost after an explicit confirmation shown in the preview ("replaces cost 4.00").
- **D10 Same Collection page only (v1).** The selection lives in the list of one kind (Singles, Slabs, Sealed, Others), so a bundle holds one kind per dialog. Mixing kinds in one Vinted bundle (cards + a sealed box) needs a selection basket across pages: written down as 18H (optional, needs the user's go).
- **D11 Purchases of items not owned yet** (add + price in one go) are 18H too. In v1 the user adds the items first (scan / add, cost left empty) and then selects them and runs "Bundle purchase"; the list already has the "cost missing" filter for exactly this.
- **D12 Not bundles:** decks (`deck_listings` have their own sold flow), wishlist, per-copy listings on other platforms. Delist hints work like a normal sale (platforms still listing a sold stack are returned and shown).

## 4. Data model

```
collection_bundles  (new; index created_at desc; unique none)
  _id, game, kind: "sale" | "purchase"
  total: int            # cents: what the whole bundle sold for / cost
  currency: str
  date: "YYYY-MM-DD"
  reference_total: int  # sum of the weights (listed / reference value)
  adjustment: int       # reference_total - total (sale: the discount, purchase: the saving; may be negative)
  platform?, fees?, shipping_paid?   # sale only, cents, whole bundle
  source?                            # purchase only (where bought)
  note?: str            # free text, e.g. "offer 10, counter 12, accepted"
  members: [{ stack_id, card_id, name (snapshot), quantity, copy?, weight (cents per copy used),
              weight_source: "listing" | "value" | "manual",
              share (cents, exact), per_copy (cents), fees?, shipping_paid?, exit_id? }]
  created_at

collection_exits (existing, new optional fields)  bundle_id, total (cents, whole row), bundle_share (0-1 fraction of the bundle)
collection_items.acquired (existing, new optional field) bundle_id   # purchase bundles; Acquired model + FIELDS get it
```
No migration: every new field is optional and old rows read as before (`total` missing = `price x quantity`).

## 5. API (all under `/api/collection/bundles`, thin routers over `services/bundles.py`)

| Method | Path | What |
|---|---|---|
| POST | `/sale/preview` | Body `{items:[{id, quantity?, copy?, weight?}], total, fees?, shipping_paid?, platform?, currency?, date?, note?}`. Returns each item with its default weight and source (listing / value / missing), the shares, per-copy price, realised if cost known, `reference_total`, `adjustment`, delist hints, and `errors[]` per item (own, reserved, mystery, missing weight). Writes nothing. |
| POST | `/sale` | Same body, applies it: validate all first, then `remove(reason="sold")` per item with its share, writes the bundle record, returns the record plus `realised` total and `delist`. Nothing is written when validation fails. |
| POST | `/purchase/preview` | Body `{items:[{id, weight?}], total, currency?, date?, source?, note?}`. Returns reference price per copy (our value or missing), real value, shares, per-copy cost, the cost that will be replaced, rounding difference. |
| POST | `/purchase` | Applies: `apply_patch(acquired = {type:"purchased", price: per_copy, currency, date, source, bundle_id}, action="bundle")` per stack, writes the record. |
| GET | `/` | Bundles newest first (`kind`, `limit`). |
| GET | `/{id}` | One bundle with its members. |

Validation: `total >= 0`, 1 to 100 items, no duplicate stack, quantity within the stack, total weight > 0 (all weights zero only when the user typed them so: then split equally and say so in the preview). Pydantic models go in `app/db/models.py`.

A partial failure while applying (mongo error after item 2 of 4) is reported with the ids already applied and the bundle record is still written with `status: "partial"` so nothing is silent; the preview step makes this very unlikely (it runs the same guards).

## 6. UI

- **Bulk bar** (Collection page, every kind): two new buttons next to Remove, enabled with >= 2 picked: **Sell as bundle** (hidden for own rows) and **Bundle purchase**.
- **Sell as bundle dialog** (`BundleSale.tsx`): table of the picked stacks (name, quantity to sell, weight per copy with its source badge, editable), the summed *listed* total, field **Sold for (bundle total)**, optional platform (default Vinted), fees, shipping, date, note. Live preview from `/sale/preview`: share and "final price" per item, discount in EUR and %, realised per item and in total, delist hints. Confirm sells everything; result notice lists the totals and the platforms to delist from.
- **Bundle purchase dialog** (`BundlePurchase.tsx`): table with reference price per copy (editable, source badge, "no price" in warning colour with a **Fetch missing prices** button for cards and sealed with a scraped source, and an inline price box for others / manual sealed that writes `manual_price` through the existing unit-price call), quantity, real value; field **Paid for the bundle**, date, source (where bought), note. Preview shows the real value (sum), the saving / premium vs paid and the cost per item; a stack that already has a cost shows "replaces X".
- **History**: Settings > Data > Sold history groups bundle rows under one line ("Bundle of 4, 12.00, 4 cards, discount 1.50") that opens the members with final price and realised. The Sales report (`/sales/report`) counts a bundle as **one sale** with its exact total (`sold.bundles`, `sold.sales` counts bundles once). A small "Bundle" badge on a stack whose cost came from a bundle purchase (drawer cost section).
- Everything uses the UI kit and theme tokens (no raw colours, no native selects).

## 7. Edge cases (each needs a test)

Quantity > 1 in a stack (share does not divide: `price` rounded, `total` exact); selling only some copies of a stack (`quantity` or `copy`); a stack with several copies listed at different prices (weight = that copy's lowest listing price, or the average of the copies being sold); weight missing for one item (preview error, confirm blocked, server 422); all weights typed as 0; total larger than the reference total (premium instead of discount, shares still exact); total 0 (gift-like sale, allowed, `realised` negative or None); one item in the list (allowed on the API, the UI needs 2); duplicate stack id (422); a stack reserved by a deck (409 from the guard, reported in preview); own row in a sale (422); currency of cost differs from sale currency (`realised` None as today); purchase on a stack that already has a cost (preview says replaced, restorable); a stack deleted between preview and confirm (409, nothing written); a double click on Confirm (the call is not idempotent, like `remove`: the second one finds the copies gone and fails with 404 / 409 and writes nothing; the UI also disables the button while the request is pending).

## 8. Work plan (build in this order, tests first, one small commit per item)

- **18A Allocation core + models.** `services/bundles.py` with `allocate(total, weights) -> list[int]` (section 1.1 rule), `split_fees`, `per_copy`; models in `app/db/models.py`; index on `collection_bundles` in `init_indexes`. Tests (`tests/test_bundles_alloc.py`, plus a hypothesis property: sum of shares == total, each share >= 0, order stable, equal weights differ by at most 1 cent): the two worked examples of 1.1, ties, zero weight, one item, huge cent counts.
- **18B Sale bundle service + API.** `preview_sale`, `sell` (guards first, then `collection.remove` per item with `total`), `remove()` gets optional `bundle_id` / `total` / `bundle_share` and `realised` uses the exact total; `sale.report()` uses `total` and counts bundles once. Tests: shares land on the exit rows and add up to the total, realised per row, stack shrink / delete, own / reserved / mystery guards, copy-level, nothing written on a failed validation, report totals, old exits without `total` unchanged.
- **18C Purchase bundle service + API.** `preview_purchase`, `buy` via `acquisition.apply_patch` (`bundle_id` added to `Acquired` and `FIELDS`), edit log action `bundle`, restore works. Tests: the 25 / 20 / 20 for 50 example (1923 / 1539 / 1538 cents), quantity > 1 rounding note, existing cost replaced, P/L afterwards, valuation cache bump (hard), manual price items, missing weight 422.
- **18D FE: Sell as bundle.** `api.ts` types and calls, `BundleSale.tsx`, bulk-bar button. Tests with `mockApi`: preview numbers rendered, editing a weight re-previews, confirm posts the right body, errors shown, delist notice.
- **18E FE: Bundle purchase.** `BundlePurchase.tsx` (fetch missing prices through the existing bulk fetch, inline manual price for others / manual sealed), button, "Bundle" badge in the cost section. Tests as above.
- **18F History and report.** Bundle grouping in Settings > Data exits, Sales report fields, dashboard sold card if it shows sales count. Tests for the grouping and the report numbers.
- **18G Docs and real-data check.** Update the docs of section 10; run the flow once against the real stack list with a throwaway bundle on a backup-restored scratch DB or on fresh test items (never alter the user's real stacks without asking).
- **18H (optional, needs the user's go, not built by default)** selection basket across kinds (cards + sealed in one bundle), "add and price a bundle in one go" for items not owned yet (including a scan-session bundle mode), bundle edit / undo.

## 9. Acceptance

The two worked examples of 1.1 come out to the cent in the API and on screen; a bundle of 4 sold for 12.00 creates 4 exit rows whose `total` adds up to 1200 and one `collection_bundles` row; the Sales report shows 1 sale of 12.00; a bundle purchase of 3 stacks for 50.00 sets their costs (1923 / 1539 / 1538 cents per copy for the single-copy example) and P/L on the Singles list uses them; works on Singles, Slabs, Sealed and Others pages; `scripts/test.sh all` and `scripts/test.sh fe all` green; no new raw colours; no float money.

## 10. Docs to update when built

`docs/bundles.md` (status + what was built + deviations), `docs/architecture.md` (collections `collection_bundles`, exit `total` / `bundle_id`, acquired `bundle_id`, the allocation rule), `docs/decisions.md` ("Bundles"), `docs/roadmap.md` (Step 18 ticks, priority row, progress log), `docs/README.md` (usage: Sell as bundle, Bundle purchase, where the history is), `docs/vinted-sell-flow.md` (a Vinted bundle offer: how to record it), `CLAUDE.md` (doc list line, new service / collection in the layout if needed).

## 12. Built (2026-12-07)

| Item | What |
|---|---|
| 18A | `app/services/bundles.py`: `allocate` (floor, then the missing cents to the biggest remainders, ties to the first; all-zero weights = equal split), `split_fees`, `per_copy` (half up). Models `BundleItemIn`, `BundleSaleIn`, `BundlePurchaseIn` in `app/db/models.py`. Indexes `collection_bundles (game, created_at desc)` and `collection_exits.bundle_id` (sparse). `tests/test_bundles_alloc.py` (worked examples, ties, zero weights, 10^15 cents, hypothesis properties). |
| 18B | `plan_sale` / `preview_sale` / `sell` in the same service; router `app/api/bundles.py` (`/api/collection/bundles/...`, mounted before the collection router so `/bundles` is not read as an item id). `collection.remove` takes `bundle_id`, `total`, `bundle_share`; `realised()` takes the exact `total`; exit rows of sales always carry `total` (price x qty when not given); `exits()` returns `total`, `bundle_id`, `bundle_share`. `sale.report()`: revenue from `total`, `sold.sales` counts a bundle once, new `sold.bundles`, `realised_known` counts sales. `tests/test_bundles_sale.py`. |
| 18C | `plan_purchase` / `preview_purchase` / `buy`; cost written through `acquisition.apply_patch(action="bundle")`. `Acquired.bundle_id` and `FIELDS` got `bundle_id`. `tests/test_bundles_purchase.py`. |
| 18D | `web/src/components/collection/BundleSale.tsx` (Modal), button **Sell as bundle** on the bulk bar (>= 2 picked, hidden when an own row is picked), `api.ts` types and calls, `bundleUtil.ts` (euros to cents, debounce). `Collection.bundle-sale.test.tsx`. |
| 18E | `BundlePurchase.tsx`, button **Bundle purchase** (>= 2 picked, own rows allowed), **Fetch missing prices** (cards, existing bulk fetch), inline unit price for Others and manual sealed (`api.setUnitPrice`), **Bundle** badge in the drawer cost section. `Collection.bundle-purchase.test.tsx`. |
| 18F | Settings > Data > Sold history groups a bundle into one line that opens the members (`lib/exits.ts` `groupExits`); Sales section shows "(incl. N bundles)". `DataTab.bundles.test.tsx`. The dashboard has no sales-count card, so nothing changed there. |
| 18G | Docs of section 10; a real-data check on three throwaway Others items (see below). |

**Real-data check (after `scripts/backup.sh`).** Three throwaway Others (25.00 x1, 20.00 x2, 20.00 x1) on the running app: purchase preview and purchase for 50.00 (shares 14.71 / 23.53 / 11.76 = 50.00, costs 14.71 / 11.77 / 11.76 per copy, P/L on the Others list used them, `bundle_id` set), sale preview and sale of 3 stacks (one copy of the 2-copy stack) for 40.00 with 0.90 fees (15.38 / 12.31 / 12.31 = 40.00, realised 0.86 = sum of the rows, Sales report: 1 sale, 1 bundle, revenue 40.00). Everything the check created (3 catalog entries, stacks, 4 exits, 3 edits, 2 bundle records) was then deleted by id; the report went back to 0 sales.

**Deviations from this document.**
- Validation answers per item in the preview (`errors[]` with a `code`); the confirm returns the highest non-409 code, or 409 when every error is 409. Own rows give 422 (the plain `remove` guard says 409); a missing stack gives 409 (deleted between preview and confirm) also in the preview.
- A partial failure while applying raises HTTP 500 after writing the `partial` record (the doc left the status of the response open).
- Weight source for a purchase is `value` (our price, also a manual price) or `manual` (typed in the dialog); a typed weight is a bundle-only number, it does not change the catalog price (the inline unit price box does, on purpose).
- A hand-typed cost edit (`AcquiredPatch` with a price or currency) clears `acquired.bundle_id`, so the Bundle badge only shows while the cost is still the bundle's split. Not in the spec; added because the badge would lie otherwise.
- `realised_known` in the Sales report counts sales (a bundle once, known when any of its rows has a cost), because it is compared with `sold.sales` in Settings.
- `manualSealed` in the existing drawer reads `card.tcg`, which the list rows do not carry; the bundle dialog uses the active game instead (sealed in a game other than Pokémon = manual price).
- The sale dialog lets you lower the copies of a stack (quantity) but not pick a single copy number; `copy` works on the API.

**Not done.** 18H (basket across kinds, add-and-price a bundle for items not owned yet, undo / edit of a bundle). A sale cannot be undone (D9). Bundle purchase has no history list of its own (the records are in `GET /api/collection/bundles?kind=purchase`; each stack shows its change in the edit history).

## 11. Prompt for the implementation session

Paste this into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/bundles.md (Step 18: request, worked examples, findings, decisions D1-D12, data model, API, UI, edge cases, work plan 18A-18G, acceptance, docs list). Implement Step 18 exactly as written, trunk-based on main, in this order: 18A, 18B, 18C, 18D, 18E, 18F, 18G. Skip 18H unless I ask. Tests first for the money maths and each API (the rounding rule and the worked examples in section 1.1 are the spec; the request's "17 and 8" and "60" were typos, 16 / 8 and 65 are right). One small conventional commit per item, run only the affected tests while working (scripts/test.sh <files>, scripts/test.sh fe <files>), wrap long runs in `timeout`, never `docker compose down -v`, never read or print .env, never change my real collection data (use test fixtures; if you check against the running app, only the preview endpoints and a throwaway item you create and remove yourself, after scripts/backup.sh). Reuse collection.remove and acquisition.apply_patch, do not fork them; money stays integer cents. After the last item: run `scripts/test.sh all` and `scripts/test.sh fe all` once each, update every doc in section 10, commit, `git push origin main` (I authorise this push; it deploys), restart the app container (`docker compose restart app`) and finish with a summary: what changed per item, what the user sees and where, deviations from the doc and why, anything not done, and what I must do by hand.
```
