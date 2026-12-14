# Grading upside for Singles (roadmap Step 11)

**Status:** built 2026-12-03; 2026-12-04: columns always on for Singles (no switch), grader picker by the search, cost and Worth grading inside the Filters panel (see `decisions.md` "Singles table, published state"). Decisions: `decisions.md` "Grading upside (Step 11)".
**Ask (user):** on the Singles page (raw cards, mostly the ones for sale), show what each card would be worth graded 8, 9 and 10 at a chosen grader (PSA default), so the user can see what they would get by grading instead of selling raw. Most cards will not make sense; some may.

## 1. What the user sees

Singles table (not Slabs, Sealed, Others, not the Grid view):

- A **Grading** control bar above the table: grader picker (`PSA` default, `BGS`, `CGC`), grading cost per card (EUR, placeholder = server default), and a switch **Show grading columns** (remembered in `storedState`, off by default so the table stays as it is today).
- Three columns after **Value**: `PSA 8`, `PSA 9`, `PSA 10` (the header follows the picker). Each cell = the graded price of one copy (money, base currency) with a second small line = **net**: graded price minus the raw price of the copy minus the grading cost, e.g. `+€12.30` (`text-accent`) or `-€8.00` (`text-muted`). `≈` (warn) when the price is an estimate, `—` when there is none (never 0), tooltip with kind / source / sale count / "thin".
- Column **Best net**: the highest net among 8, 9, 10 (`—` when none). Sortable (`sort=upside` sorts by **net at grade 9**, the realistic case, see 3).
- A row whose **net at 9 >= the minimum net** (default EUR 5) is marked **Worth grading** (small `Chip`).
- Filter checkbox **Worth grading** and a built-in preset **Worth grading** (`worth_grading=true`, `sort=upside`).
- The strip with count / value / cost / P/L of the filtered set gets one more figure when the columns are on: **Grading potential** = sum of the positive net at 9 over the filtered stacks, x copies.
- The row details drawer shows the same three prices plus the raw price and the fee used, each with its why-estimated text (reuse `Value` / `why` helpers in `components/collection/parts.tsx`).

Plain-words caveats shown once under the bar (collapsible `Hint`): the net assumes the card comes back at that grade; most raw NM cards grade 8-9, not 10; fee, shipping, insurance and weeks of waiting are not modelled beyond the one fee number; a graded price built from few sales is thin.

## 2. How a number is computed (backend)

Reuse the valuation resolver; no new price logic.

For every single stack (row kind `singles`, any game) and a chosen `company` in `PSA|BGS|CGC` and grade in `8, 9, 10`:

1. Build a virtual item `{card_id, variant, quantity: 1, grading: {company, grade}}` and call `valuation.resolve_item(card, item, rates, sales, now=now)` (the headline chain: exact `PSA9` -> bucket `G9` (PriceCharting, company-agnostic) -> lower grade of the same company -> `raw_fallback`). Same rules as `pricing.md`: sold if >= 3 sales in 90 d, else market, else thin sold; stale guard applies.
2. `match == "needs_graded_price"` or `value is None` -> that grade is `None` (the raw copy price is NOT the slab's value, existing rule). A `bucket` / `lower` match is kept and flagged `estimated`.
3. `raw_unit` = the row's `value / quantity` (base-currency cents; `None` when the single has no raw price).
4. `net = graded - raw_unit - fee` when both exist, else `None`. `fee` = `grading_fee` query param or `GRADING_FEE_CENTS`.
5. Per stack: `grade_upside = {company, fee, raw_unit, grades: {"8": cell, "9": cell, "10": cell}, best_net, worth}`; `cell = {value, net, estimated, thin, sample_size, price_kind, source, grade_key_used, match}` or `None`. Money is integer cents; quantity is NOT applied (per copy); the stack row's `quantity` is already in the item.
6. `worth = net_9 is not None and net_9 >= GRADING_MIN_NET_CENTS`.

Money rules unchanged: cents + currency, missing = `None`, never 0.

### Where

- New `app/services/collection/grade_upside.py`: pure `project(card, item, raw_unit, rates, sales, company, fee, min_net, now)` (no db) and `async annotate(db, rows, company, fee)` that loads rates, cards (already on the rows) and the sales of the involved card ids in ONE query (like `collection.valuate_items`) and returns `{stack_id: grade_upside}`.
- `app/config.py`: `grading_fee_cents: int = 2500` (`GRADING_FEE_CENTS`, a PSA Value-tier fee plus shipping; the user overrides it in the UI), `grading_min_net_cents: int = 500` (`GRADING_MIN_NET_CENTS`), `grading_default_company: str = "PSA"`.
- `app/services/collection/collection_query.py`: `Query` gains `grade_company: str | None`, `grading_fee: int | None`, `worth_grading: bool | None`; `SORTS` gains `upside` (key = net at 9 from `q.extra["upside"][stack_id]`, descending by default, `None` last, same pattern as `place_rows`); `_matches` handles `worth_grading`; `totals` gains `worth_stacks` and `grading_potential` when `extra["upside"]` exists; `query()` attaches `grade_upside` to each presented item of the page.
- `app/api/collection.py` `list_items`: new params `grade_company` (`^(PSA|BGS|CGC)$`), `grading_fee` (>= 0, cents), `worth_grading`. Only for `kind == "singles"` (ignored with a 422-free no-op for other kinds). The projection runs when `grade_company` is given, or when `sort=upside` / `worth_grading` is used (company defaults to `grading_default_company`). It is computed for the **filtered set** (not only the page) because sort / filter / totals need it; a cheap pre-filter drops stacks with no raw price before projecting. The response also carries `grading: {company, fee, min_net}` so the UI shows the defaults actually used. No new endpoint, no stored data, no schema change, no migration.
- Do not put the projection in the cached valuation rows (`valuation_cache`): it depends on query params. Keep rows read-only.
- Performance target: a singles list of ~5,000 stacks with columns on stays under ~1 s warm (measure; if over, memoise per `(company, fee, valuation cache version)` in `valuation_cache`).

## 3. Front end

- `web/src/lib/api.ts`: types `GradeCell`, `GradeUpside`, query params; the only API client.
- `web/src/lib/collectionList.ts`: `grade_company`, `grading_fee`, `worth_grading` in the URL state and `toApiQuery` (fee typed in EUR, sent as cents like `price_min`); `SORT_OPTIONS` + `Net if graded (9)`; `BUILTIN_PRESETS` + `{ name: "Worth grading", query: { worth_grading: "true", sort: "upside" } }`.
- `web/src/pages/Collection.tsx`: `kind === "singles"` only: the bar, the columns (extend the `COLUMNS` array at the top, conditional on the switch), the Chip, drawer lines. New small component `components/collection/GradingColumns.tsx` (bar + cell) with its own test; use `components/ui` (`Select`, `Input`, `Chip`, `Hint`, switch / checkbox) and theme tokens only: no raw colours, no native selects.
- Switch off = no extra params, exact current behaviour (no extra cost).
- Fetching: graded prices exist only for cards whose prices were fetched. A cell with `—` and no graded data links to the existing **Fetch prices for this stack**; no new fetch path. Check that PriceCharting (G8, G9, PSA10) and alt.xyz (per company) grades are stored by a normal fetch for a raw single; if a normal fetch skips them, extend the fetch scope for singles and document it in `pricing.md`.

## 4. Tests (no live network, fixtures under `tests/fixtures/`)

Backend (`tests/collection/test_grade_upside.py`, plus additions to `tests/collection/test_collection_query.py`):
- exact `PSA9` sold price wins; bucket `G9` fallback is `estimated`; lower grade fallback; nothing graded -> `None` (never the raw price); PSA 10 present but 8 / 9 missing.
- net arithmetic with fee, with `raw_unit None` -> net `None`, per-copy (quantity 3 does not multiply), base-currency conversion.
- company switch (BGS reads `BGS9` or bucket, never PSA data).
- `worth` threshold edges (== min net, below, `None`).
- `sort=upside` order with `None` last and stable ties; `worth_grading` filter; totals `worth_stacks` / `grading_potential`; page items carry `grade_upside`; other kinds ignore the params; defaults from config when params omitted.
- property test (hypothesis, already a dependency): `net == graded - raw - fee` whenever all three exist, and never an int for a missing price.

Frontend (vitest, fetch mocked): columns hidden by default; switch shows three columns with the picker label; `≈` and `—` rendering; net sign styling; preset click sets `worth_grading` + `sort`; grader change refetches with `grade_company`; fee in EUR becomes cents in the request; URL state round trip.

Run: backend and `npx tsc --noEmit`, `npm test` as in CLAUDE.md.

## 5. Docs to update after the build

`docs/README.md` (Collection / Singles paragraph: the grading columns, fee, picker, preset), `docs/pricing.md` (new section "Grading upside": formula, which chain, what is not modelled), `docs/architecture.md` (service, config, query params, response shape), `docs/decisions.md` (fill the built section: what was measured, deviations), `docs/roadmap.md` (tick Step 11, progress-log line, priority queue row), `CLAUDE.md` (docs list + layout `grade_upside` in services), and the `.env` documentation (`GRADING_*`, never read `.env`).

## 6. Out of scope (ask before adding)

Grading probability model (the population itself is built in Step 13, `grading-population.md`), per-grader fee tiers by card value, shipping and turnaround, submitting anything, a slabs "sell raw vs graded" view, the Wishlist, the Grid view, alerts on "worth grading", writing the projection into snapshots.

## 7. Side fix found 2026-12-03 (do first, small)

`scripts/fetcher.sh stop` can kill the wrong process: the pidfile held the PID of the `bash scripts/fetcher.sh start` wrapper (alive), so `stop` killed that and the real fetcher (`python -m fetcher`, started Nov 22) kept running on its old, deleted Python after a `brew upgrade python`; every request then failed with `ModuleNotFoundError: No module named 'concurrent.futures.thread'` ("layout changed" in the UI). Fix: prefer the process listening on `FETCHER_PORT` (`lsof -iTCP:<port> -sTCP:LISTEN -t`) over the pidfile, wait until `health` fails, and write the real PID after start. Add a "Python upgraded (brew)" line to the fetcher section of `docs/README.md`: rebuild `fetcher/.venv` (`python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'`) and `scripts/fetcher.sh restart`. The venv itself was already rebuilt on Python 3.15 on 2026-12-03.
