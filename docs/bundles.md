# Bundles: sell and buy several items for one price (roadmap Step 18)

**Status:** **built 2026-12-07** (18A-18G; 18H: the "add and price a bundle in one go" half was built in Step 22 on 2026-12-09, see `docs/copy-condition-and-bundle-add.md`; the cross-kind basket and bundle edit / undo are still not built). See section 12 for what was built and the deviations. **Follow-up built 2026-12-07 (18I-18M, sections 13 and 14):** choose which copies a bundle sells (default: the published ones), net money received, visibility on our side.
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
| Everything is a stack | Singles, slabs, sealed (`kind: sealed`) and others (`kind: other`) are all `collection_items` stacks on a catalog entry in `cards`. Sale, ownership, places, photos, valuation work the same for all (`services/collection/sealed.py`, `services/collection/others.py`). | One bundle implementation covers all kinds; no per-kind code. |
| Cost | `acquired = {type, price (cents PER COPY), currency, date, source}` on the stack (`services/collection/acquisition.py`). Edits go through `apply_patch` (logged in `collection_edits`, restorable) and bump the valuation cache. P/L = value - cost, only where cost > 0 (`cost_stats`). | A bundle purchase only has to write a per-copy price into `acquired` of each stack. P/L then works unchanged. |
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
- **D11 Purchases of items not owned yet** (add + price in one go): **built in Step 22 (2026-12-09)** as `+ Add > Buy a bundle` (`BundleBuy.tsx`, `BundlePurchaseIn.new_items`, total or % of market, new stacks in Own by default); spec and decisions in `docs/copy-condition-and-bundle-add.md`. Before that the user added the items first and then selected them for "Bundle purchase" (that flow still exists for owned stacks).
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

## 5. API (all under `/api/collection/bundles`, thin routers over `services/trade/bundles.py`)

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

- **18A Allocation core + models.** `services/trade/bundles.py` with `allocate(total, weights) -> list[int]` (section 1.1 rule), `split_fees`, `per_copy`; models in `app/db/models.py`; index on `collection_bundles` in `init_indexes`. Tests (`tests/trade/test_bundles_alloc.py`, plus a hypothesis property: sum of shares == total, each share >= 0, order stable, equal weights differ by at most 1 cent): the two worked examples of 1.1, ties, zero weight, one item, huge cent counts.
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
| 18A | `app/services/trade/bundles.py`: `allocate` (floor, then the missing cents to the biggest remainders, ties to the first; all-zero weights = equal split), `split_fees`, `per_copy` (half up). Models `BundleItemIn`, `BundleSaleIn`, `BundlePurchaseIn` in `app/db/models.py`. Indexes `collection_bundles (game, created_at desc)` and `collection_exits.bundle_id` (sparse). `tests/trade/test_bundles_alloc.py` (worked examples, ties, zero weights, 10^15 cents, hypothesis properties). |
| 18B | `plan_sale` / `preview_sale` / `sell` in the same service; router `app/api/bundles.py` (`/api/collection/bundles/...`, mounted before the collection router so `/bundles` is not read as an item id). `collection.remove` takes `bundle_id`, `total`, `bundle_share`; `realised()` takes the exact `total`; exit rows of sales always carry `total` (price x qty when not given); `exits()` returns `total`, `bundle_id`, `bundle_share`. `sale.report()`: revenue from `total`, `sold.sales` counts a bundle once, new `sold.bundles`, `realised_known` counts sales. `tests/trade/test_bundles_sale.py`. |
| 18C | `plan_purchase` / `preview_purchase` / `buy`; cost written through `acquisition.apply_patch(action="bundle")`. `Acquired.bundle_id` and `FIELDS` got `bundle_id`. `tests/trade/test_bundles_purchase.py`. |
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

**Not done.** 18H (basket across kinds, undo / edit of a bundle; the add-and-price half was built in Step 22, see D11). A sale cannot be undone (D9). Bundle purchase has no history list of its own (the records are in `GET /api/collection/bundles?kind=purchase`; each stack shows its change in the edit history).

## 11. Prompt for the implementation session

Paste this into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/bundles.md (Step 18: request, worked examples, findings, decisions D1-D12, data model, API, UI, edge cases, work plan 18A-18G, acceptance, docs list). Implement Step 18 exactly as written, trunk-based on main, in this order: 18A, 18B, 18C, 18D, 18E, 18F, 18G. Skip 18H unless I ask. Tests first for the money maths and each API (the rounding rule and the worked examples in section 1.1 are the spec; the request's "17 and 8" and "60" were typos, 16 / 8 and 65 are right). One small conventional commit per item, run only the affected tests while working (scripts/test.sh <files>, scripts/test.sh fe <files>), wrap long runs in `timeout`, never `docker compose down -v`, never read or print .env, never change my real collection data (use test fixtures; if you check against the running app, only the preview endpoints and a throwaway item you create and remove yourself, after scripts/backup.sh). Reuse collection.remove and acquisition.apply_patch, do not fork them; money stays integer cents. After the last item: run `scripts/test.sh all` and `scripts/test.sh fe all` once each, update every doc in section 10, commit, `git push origin main` (I authorise this push; it deploys), restart the app container (`docker compose restart app`) and finish with a summary: what changed per item, what the user sees and where, deviations from the doc and why, anything not done, and what I must do by hand.
```

## 13. Follow-up from the first real use (planned 2026-12-07, items 18I-18M)

**Status:** built 2026-12-07 (see section 14). Rules: same as the top of this file (trunk-based on `main`, tests first, only the affected tests while working, `timeout` on long runs, never `docker compose down -v`, never read `.env`, money = integer cents, missing = `None`, never touch the user's real collection data).

### 13.1 What the user said (2026-12-07, screenshot of the dialog with 4 Singles, 12.00 total)

1. A bundle sale must sell **the copy that is published on Vinted**, not "some copy". Example: 2 copies of Cleffa, one published; selling 1 in the bundle must take the published one. On our side that copy becomes sold, is no longer part of Singles, and stays in a history. Nothing is updated on Vinted itself.
2. If **both** copies are published (or the stack has 3 copies and 2 are sold, e.g. Zacian LV.X x3), the user must be able to **choose which copies** leave, so the photos and the listing that belong to a copy stay with the card that is really sent.
3. **Fees and shipping** are empty here (Vinted: the buyer pays them), so the money received equals the sold price. When the sale happens somewhere that costs money, the total the user *receives* must be `sold for - (fees + shipping)`.

### 13.2 Findings (checked in the code 2026-12-07)

| # | Fact | Consequence |
|---|---|---|
| F1 | `bundles._sold_copies` and `collection.remove` take the **top** copies (highest numbers) when no `copy` is given. The dialog only has a count ("Copies"). | Cleffa x2 with copy 1 published and copy 2 not: the bundle sells copy 2. Its photos leave, the published copy 1 and its Vinted listing stay on the list although that card is gone. This is the user's worry, and it is a bug in the default. |
| F2 | The dialog never shows which copy is published. `BundleItemIn` has a single `copy` (API only), `remove()` takes a single `copy` or a count. | No way to sell copies 1 and 3 of 3, or to pick one of two published copies. |
| F3 | "Becomes sold" already exists in the data: the sold copy leaves the stack (`remove` shrinks it, `copies.sale_after` drops that copy's status and listings and renumbers the rest, `copies.drop` deletes its photos and turns its Vinted queue entries into `removed`), and a `collection_exits` row keeps the history (Settings > Data). | The mechanism is right once the right copy leaves. What is missing is **visibility**: the dialog does not say which copy and which listing will be closed, the history line does not say which copy (or that it was published), the result notice does not list what was closed on our side. |
| F4 | `collection_exits.fees` / `shipping_paid` only reduce `realised` (profit). `sold.revenue` in the report and every screen show the **gross** price. | The user's "balance" idea (money received = price - fees - shipping) is not shown anywhere, so a sale on a platform that keeps money looks bigger than the cash that arrives. |
| F5 | Listing weights come from the copies being sold (`_listing_weight(it, sold)`). | Once the copies are chosen explicitly the weight follows them for free; the preview just has to be re-run when the choice changes. |
| F6 | Photos, listings, queue entries and sale status are per copy (`services/collection/copies.py`, `photos.copy`); placements are counts only (`placement.trim`). | Choosing copies is safe for all per-copy data. Placements (which shelf) are counts: unplaced copies leave first, as for every removal today. Out of scope. |

### 13.3 Decisions

- **E1 Default = the published copies.** New pure helper `default_copies(item, n, platform)`: copies with a listing on the chosen platform first (ascending number), then copies published elsewhere (ascending), then unpublished copies from the top (as today). It returns `n` copy numbers. This is what the API uses when the client names no copies.
- **E2 The user can name the copies.** `BundleItemIn.copies: list[int]` (1-based, unique, within the stack; length = quantity sold). `copy` stays as a one-element alias, `quantity` stays as "how many, use the default rule". `collection.remove` gets the same `copies: list[int] | None` (generalises `copy`, which stays). Validation: range, no duplicates, 422 otherwise; deck reservation guard unchanged.
- **E3 Ambiguity is shown, not blocked.** When the stack has more published copies than `n`, the preview marks the item `ambiguous: true` and the dialog highlights "choose which copy" with the default pre-selected. The confirm is not blocked (the default is a sensible pick); one click changes it.
- **E4 The server describes the copies.** Preview returns per item `available_copies: [{copy, published, platforms[], ask (base cents or null), photos (count)}]` and `copies` (the selected ones). The dialog only renders it (D3 stays: no logic in the FE).
- **E5 Nothing on Vinted, everything visible on our side.** After a sale the copy's listing and photos go with it (unchanged). New: the exit row stores `copies` (numbers before the sale) and `published_on` (platforms of the leaving copies' listings); the bundle member stores `copies`; the result notice lists, per item, "copy 2 · Vinted listing closed here"; the history lines show "copy 2" and "was published on Vinted". Delist hints for other platforms stay.
- **E6 Net money.** `net = total - fees - shipping_paid` per exit row (sold only), on the bundle record, in the preview and in the report as `sold.net` ("Received"). `total` / `revenue` stay the gross price (per-item prices and the weights keep meaning "what the buyer pays for that item"). Fees / shipping empty = 0, so net equals gross (the Vinted case). `realised` is unchanged (it already subtracts them). Old rows without `net` are computed on read (no migration). EUR rows only, like `revenue`.
- **E7 Wording.** The dialog labels become "Buyer pays, whole bundle (EUR)", "Fees (EUR)" and "Shipping paid (EUR)", with a hint "Leave fees and shipping empty when the buyer pays them (Vinted)", and a line **You receive: EUR 10.50** = price - fees - shipping, live from the preview. The same line is added to the single "Sell / remove" form.
- **E8 Not changed.** Share maths, rounding rule, purchase bundles, the own-row guard, the 100-item limit, D9 (no undo of a sale), 18H (cross-kind basket) stay as they are.

### 13.4 Data model and API changes (all optional fields, no migration)

```
collection_exits   + copies: [int]        # copy numbers that left (before renumbering); missing = unknown (old rows)
                   + published_on: [str]  # platforms the leaving copies were listed on
                   + net: int             # total - fees - shipping_paid (sold rows); missing = computed on read
collection_bundles + net: int             # total - fees - shipping_paid
                   members[].copies: [int]
BundleItemIn       + copies: list[int] | None   (copy stays = [copy]; quantity = count with the default rule)
RemoveIn           + copies: list[int] | None   (copy stays)
POST /bundles/sale/preview  item += copies, available_copies[], ambiguous, published_on, closes[]  ; response += net, fees_total, shipping_total
POST /bundles/sale          record += net ; result += closed[{name, copies, platforms}]
GET  /collection/exits      row += copies, published_on, net
GET  /collection/sales/report  sold += net
GET  /collection/exits?card_id=  (optional filter, for a per-stack "Sold" history; see 18L)
```

### 13.5 UI

- **Sell as bundle dialog.** For a stack with 2 or more copies the "Copies" input becomes a **row of copy chips** (toggle buttons, one per copy): `#1 Vinted 4.00 . 3 photos` (published) or `#2 not published`. The selected chips are the copies sold; the weight, final price and realised follow. The default selection is E1; an `ambiguous` item gets a warning line "2 copies are published: choose the one that is sold". A stack with 1 copy has no picker. At least one chip stays selected.
- **Money block.** Labels as in E7 and the live **You receive** line (also per item column "Realised" stays). Fees and shipping split by weight as today.
- **Result notice.** "Sold 4 stacks together for 12.00. You receive 12.00." then per item "Cleffa copy 2: Vinted listing closed here, copy leaves Singles", the realised total and the delist hint.
- **History (Settings > Data).** Single lines and bundle members show "copy 2" and "was published on Vinted"; a bundle line shows "received" next to "sold". The Sales section shows **Received** next to Sold, fees + shipping and Realised.
- **Single Sell / remove form.** Same "You receive" line when a price is typed.
- Everything uses the UI kit and theme tokens (no raw colours, no native selects).

### 13.6 Edge cases (each needs a test)

Cleffa x2, copy 1 published and copy 2 not: default sells copy 1, the survivor is unpublished and becomes copy 1, copy 1's photos are gone and copy 2's photos are now copy 1; both copies published, sell 1: `ambiguous`, default = lowest published, an explicit `copies: [2]` sells copy 2 and copy 1 keeps its listing and photos; Zacian x3, sell `copies: [1, 3]`: copy 2 survives as copy 1 with its listing, photos and queue entry (`<stack>#1`); `copies` out of range / duplicate / empty list / length different from `quantity` (422); `copy` alias still works; weight = average of the chosen copies' listings (fallback to value); published on another platform only: default prefers a copy published on the chosen platform, then any published; reserved copies guard (409); fees 0.50 + shipping 1.00 on 12.00: net 10.50, per-row nets add up to the bundle net, shares unchanged, realised = share - fees - shipping - cost; fees / shipping empty: net = total; old exit rows without `net` / `copies`: report and history unchanged; report `net` sums only EUR rows; a stack of 1 copy: no picker, same result as before; photos / queue entries of the sold copy cancelled, others renumbered (assert in the API test, not only in `copies`).

### 13.7 Work plan (build in this order, tests first, one small commit per item)

- **18I Backend: choose copies.** `default_copies`, `BundleItemIn.copies`, `RemoveIn.copies` + `collection.remove(copies=...)` (generalises `copy`), preview `available_copies` / `ambiguous` / `published_on`, exit `copies` + `published_on`, bundle member `copies`, `closed[]` in the sale result. Tests: sections 13.6 first half (including the photo and queue renumbering through the real API).
- **18J Backend: net money.** `net` on exits, bundle, preview, `sold.net` in the report, `exits()` output, optional `card_id` filter on `/exits`. Tests: 13.6 second half.
- **18K FE: dialog.** Copy chips, ambiguous warning, E7 labels and hint, You receive line, richer result notice, `api.ts` types. Tests with `mockApi`: chips render from `available_copies`, toggling re-previews with the right `copies`, default selection, at least one chip stays on, net line, result notice.
- **18L FE: history, report, single form.** Copy numbers and "was published on" in `groupExits` lines and bundle members, "received" on bundle lines, **Received** in the Sales section, You receive line in `RemoveStack`, optional "Sold" list in the stack drawer (uses `/exits?card_id=`). Tests.
- **18M Docs and real-data check.** Update the docs of 13.8; run the flow on fresh throwaway Others items with 2 and 3 copies (published on a fake Vinted listing via the API), after `scripts/backup.sh`, then delete everything created by id through the app container (as done for 18G); never alter real stacks.

### 13.8 Acceptance

Cleffa-like stack (2 copies, only copy 1 published) sold in a bundle: copy 1 leaves, the remaining copy is unpublished and has no listing, the history row says copy 1 and "published on vinted". Both published: the dialog shows both chips, the chosen one leaves and the other keeps its listing and photos. A 3-copy stack with copies 1 and 3 chosen leaves copy 2 as copy 1 with its own photos and listing. Typed fees 0.50 + shipping 1.00 on 12.00: the dialog says You receive 10.50, the bundle record and the exits carry the net, the Sales section shows Received 10.50; with both empty it shows 12.00. `scripts/test.sh all` and `scripts/test.sh fe all` green, no new raw colours, no float money, old data unchanged.

### 13.9 Docs to update when built

`docs/bundles.md` (status + what was built + deviations of section 13), `docs/architecture.md` (exit fields `copies` / `published_on` / `net`, bundle `net`, `default_copies`, `remove(copies=)`), `docs/decisions.md` ("Bundles follow-up"), `docs/roadmap.md` (18I-18M ticks, progress log), `docs/README.md` (copy chips, You receive, Received), `docs/vinted-sell-flow.md` (which copy is sold, what happens on our side, fees / shipping empty on Vinted), `CLAUDE.md` only if the layout changes.

### 13.10 Prompt for the implementation session

Paste this into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/bundles.md section 13 (follow-up from the first real use: choose which copies a bundle sells, default to the published copies, net money = price - fees - shipping, visibility of what is closed on our side; findings F1-F6, decisions E1-E8, data model and API changes, UI, edge cases, work plan 18I-18M, acceptance, docs list). Sections 1-12 are the already built Step 18 and stay the base (allocate, plan_sale / sell, collection.remove, BundleSale.tsx, DataTab grouping). Implement 18I, 18J, 18K, 18L, 18M exactly as written, trunk-based on main, in that order. Tests first for each item (the edge cases of 13.6 are the spec, including photos / listing / queue renumbering through the real API). One small conventional commit per item, run only the affected tests while working (scripts/test.sh <files>, scripts/test.sh fe <files>), wrap long runs in `timeout`, never `docker compose down -v`, never read or print .env, never change my real collection data (use test fixtures; for the real-stack check use only throwaway Others items you create, after scripts/backup.sh, and delete everything they created by id through the app container as in docs/bundles.md section 12). Extend collection.remove (copies=) and reuse acquisition / copies helpers, do not fork them; money stays integer cents; the FE does no money maths, it renders the preview. After the last item: run `scripts/test.sh all` and `scripts/test.sh fe all` once each, update every doc in 13.9, commit, `git push origin main` (I authorise this push; it deploys), restart the app container (`docker compose restart app`) and finish with a summary: what changed per item, what I see and where, deviations from the doc and why, anything not done, and what I must do by hand.
```

## 14. Built: follow-up 18I-18M (2026-12-07)

| Item | What |
|---|---|
| 18I | `copies.default_copies(item, n, platform)` (published on the platform, then published elsewhere, then unpublished from the top; sorted), `copies.published_platforms`, `copies.check_copies`. `BundleItemIn.copies` and `RemoveIn.copies` (`copy` stays an alias); `collection.remove(copies=...)`. Preview rows get `copies`, `available_copies[{copy, published, platforms, ask, photos}]`, `ambiguous`, `published_on`, `closes[]`; the sale result gets `closed[{name, copies, platforms}]`; bundle members and exit rows keep `copies` (+ `published_on` on exits). `tests/trade/test_bundles_copies.py` (Cleffa, both published, Zacian 1+3 with photos and queue renumbering, validation, platform preference, reserved guard, remove API). |
| 18J | `net = total - fees - shipping` on exit rows (sold), the bundle record, the preview (`net`, `fees_total`, `shipping_total`, per row `net`) and `sold.net` in the report (EUR only); old rows are computed on read (`collection.exit_net`). `GET /collection/exits?card_id=`. `tests/trade/test_bundles_net.py`. |
| 18K | `BundleSale.tsx`: copy chips (published / price / photos, from the preview), default = the published copies when only some are published, ambiguous warning, labels "Buyer pays, whole bundle", hint for Vinted, **You receive** line, result notice with copies and what was closed. `Collection.bundle-copies.test.tsx`. |
| 18L | `lib/exits.ts` `exitDetail` / `exitNet`; Settings > Data lines show copy and "was published on", bundle line shows "received", Sales section shows **Received**; `RemoveStack` shows You receive; stack drawer has a **Sold** list (`SoldHistory.tsx`, `api.collectionExitsOf`). |
| 18M | Docs; real-data check (below). |

**Real-data check (after `scripts/backup.sh`).** Three throwaway Others (A 2+2 copies merged into one stack of 4 because the name was reused, B x3, C x1) with Vinted listings on A copies 1 and 2 and B copies 1 and 3. Preview of a bundle (A 1 copy, B copies 1+3, C) for 10.00 with fees 0.50 and shipping 1.00: A flagged ambiguous with default copy 1, `net` 8.50, shares 3.08 / 3.08 / 3.84. Sale with A `copies:[2]`: A kept copy 1 and its listing (copies renumbered), B's unpublished copy 2 survived as copy 1 without a listing, C left; exit rows carried `copies`, `published_on` and `net` (3.03 + 2.44 + 3.03 = 8.50); report `sold.net` 8.50; `/exits?card_id=` returned the card's row. Everything created (3 catalog entries, 2 stacks, 3 exits, 1 bundle record) was deleted by id; the report went back to 0 sales.

**Deviations.**
- The preview answers 200 with `errors[]` for bad `copies` (as for every other per-item error); the confirm answers 422. `RemoveIn` rejects `quantity` != number of copies with 422 only when `quantity` is sent.
- `quantity` unset still means "the whole stack" in the API; the **dialog** applies E1 by pre-selecting the published copies when only some copies are published (one extra preview), instead of the server shrinking the count.
- `closed[]` lists only items that had a published copy leaving; the dialog also names the leaving copy for unpublished multi-copy stacks from the members.
- `RemoveStack` (single sale) computes "You receive" in the FE (it has no preview endpoint; the existing "Realised if sold" line already did the same). The bundle dialog does no money maths.
- The existing test that expected the top two copies as default weight (all copies published) now expects the lowest two (E1: ascending among published).
- Fixed on the way: the sale and purchase dialogs requested a preview with a stale `null` body right after the first total was typed.

**Not done.** Placements per copy (counts only), 18H. A sale cannot be undone.

**Step 19:** the bundle history (sold lines grouped as "Bundle of N") now lives under **Trade > Sold** (`/trade/sold`), not Settings > Data; purchases are listed under **Trade > Bought**.

**Step 20:** the bundle dialogs moved to `web/src/components/bundle/` (`BundleSale`, `BundlePurchase`, shared `BundleTable`, `BundleResult`) and share `hooks/useBundlePreview.ts` (`useBundleDialog`). Behaviour unchanged.
