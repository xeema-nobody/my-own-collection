# Grading population on the Singles grade columns (roadmap Step 13)

**Status:** built 2026-12-04 (user request). Verified / deviations: section 8. Decisions: `decisions.md` "Grading population (Step 13)".
**Ask (user):** next to the PSA 8 / 9 / 10 columns of the Singles table (grader picker changes them to BGS / CGC), show the **population** of each grade: how many copies of that card the grader has graded at that grade.

## 1. Analysis

**Is it possible? Yes, for PSA and CGC with no new source and no extra request.** Checked 2026-12-04 on the saved fixture `tests/fixtures/pricecharting/product_mew_ex_205.html`: every PriceCharting product page (already fetched by "Fetch prices") carries the population report as inline script:

```
VGPC.pop_data = {"cgc":[0,0,0,1,3,15,66,642,1363,1355],"psa":[1,3,5,17,37,96,490,3020,8985,5563]};
```

One array per grader, ten ints = grades 1..10 in ascending order (PSA 10 is the last, 5563 for Mew ex 205; the page also draws it as `#pop-chart`, "Population" axis). **Verify the order against the chart's category labels and against psacard.com/pop for one card before relying on it.** The keys present depend on the product: expect `psa`, `cgc`, maybe `bgs` / `sgc`; any grader without a key shows `—` (never 0).

What we have today: nothing stored. `providers/grading/*` reads a population only per cert (one slab: "same" / "higher", `CertInfo.population`), which is not a per-card, per-grade report. `parse_prices` ignores `pop_data`.

Other sources, rejected: alt.xyz item pages show "PSA population" / "BGS population" but only on one listing's page (fixture `altxyz/item_listing_ultra_premium.html`: that card, that slab), would need one more page per card; PSA's own pop report pages are behind the Cloudflare wall (host fetcher only, one page per set, fragile) and the API needs a token. PriceCharting is free, already fetched, covers the card's whole print. Revisit only if BGS turns out to be absent from `pop_data` for most cards and the user cares (ask first).

Limits to state in the UI / docs:
- Population is **per card print, not per variant** (PriceCharting product = one print); it is as of our last PriceCharting fetch, not live. Cards fetched before this step have none until their next "Fetch prices" (no migration, `—` until then).
- Grade 10 for BGS / CGC "Pristine" / "Black Label" is a different bucket from plain 10; the array has no such split, so show the plain-10 number and say so in the tooltip for BGS / CGC.
- Population is information, not a price: it does **not** change net, Best net, Worth grading or the sort.

## 2. What the user sees

In each of the three grade cells (`GradeCellView`) a third, muted line under the net: `pop 5.6k` (compact: 0-999 exact, 1.2k, 14k; `—` when unknown, `0` is a real zero). Tooltip on that line: exact count (`5,563`), share of all graded copies of this card at that grader (`PSA 10 = 25 % of 22,156`), and "as of <fetch date>, PriceCharting". The grader picker already switches the header; the pop follows it (PSA -> `psa`, CGC -> `cgc`, BGS -> `bgs`).

Also shown: the row details drawer (`GradingLines`) gets the same count per grade, with the share. No new column, no new control, no filter or sort by population (out of scope, see 6).

Keep the row height sane: the third line must not wrap (`whitespace-nowrap`, `text-xs text-muted`, theme tokens only). A cell with no graded price but a known pop still shows the pop line under the `—`.

## 3. Backend

- `app/providers/price/pricecharting.py`: `POP_RE = re.compile(r"VGPC\.pop_data\s*=\s*(\{.*?\});", re.S)` and `parse_pop(html) -> dict[str, dict[str, int]]`: `{"PSA": {"1": 1, ..., "10": 5563}, "CGC": {...}}`. Company keys upper-cased and limited to the known graders (`PSA`, `BGS`, `CGC`, `SGC`, `ACE`; ignore the rest); list length must be 10 (else skip that grader); values must be non-negative ints; bad JSON -> `{}`. Never raises.
- `app/providers/price/base.py` `AdapterResult`: new field `pop: dict[str, dict[str, int]] = field(default_factory=dict)`; `parse_product` fills it.
- `app/services/pricing/price_fetch.py` `_fetch_one`: on `ok`, `await store_grade_pop(db, card_id, res.pop)` (new, next to `store_chart_seed` in `services/pricing/sales.py`, or in `services/pricing/pricing.py`): `$set` of `grade_pop.<COMPANY>` per grader present + `grade_pop_at` (now) + `grade_pop_source: "pricecharting"`. Merge per grader (a page without CGC keeps the stored CGC); idempotent (same page twice = same doc); empty `pop` = no write. Stored on the card (per card, not per variant, not an observation: it is not a price, so not in `prices` / no unique-key change). No migration, no new index.
- `app/services/collection/grade_upside.py` `project(...)`: `pop` is read from the card (`card.get("grade_pop", {}).get(company)`): each existing cell is `{... , "pop": int | None}` and, so a missing price still shows its pop, the cell for a grade with a pop but no price becomes `{"value": None, "net": None, "pop": n, ...}` **only if** that does not break callers: today `None` means "no graded price" for the cell, `best_net`, `worth`, totals and the FE; prefer a separate sibling `pop: {"8": int|None, "9": ..., "10": ..., "total": int|None, "as_of": iso|None}` on the `grade_upside` block (cells unchanged). Decide in the build, keep `best_net` / `worth` / `sort=upside` untouched, add tests for that.
- `card` in `collection_query` rows already comes with its document: confirm `grade_pop` is not stripped by a projection (the card fields list) and add it if needed. The valuation cache holds raw rows only: do not put pop in it.
- No new endpoint, no new config, no change to snapshots.

## 4. Front end

- `web/src/lib/api.ts`: type `GradePop = { "8": number | null; "9": number | null; "10": number | null; total: number | null; as_of: string | null }`; `GradeUpside.pop?: GradePop`. Only API client.
- `web/src/components/collection/GradingColumns.tsx`: `GradeCellView` takes the pop (`pop` + `total` + `as_of`) and renders the third line; small pure helper `fmtPop(n)` (compact, `—` for null); `GradingLines` (drawer) adds count + share. Callers in `pages/Collection.tsx` (`GRADE_KEYS.map(...)`) pass `i.grade_upside?.pop`.
- Theme tokens only; no raw colours.

## 5. Tests (no live network)

Backend (`tests/pricing/test_adapters.py` for the parser on the fixture, `tests/collection/test_grade_upside.py`, `tests/pricing/test_prices_v2.py` or `test_price_fetch*` for storage):
- `parse_pop` on the real fixture -> PSA 10 = 5563, PSA 9 = 8985, CGC 10 = 1355; page with no `pop_data` -> `{}`; broken JSON, wrong length, negative / non-int, unknown grader key -> skipped, no raise.
- store: written once, merged per grader (second fetch with only PSA keeps CGC), idempotent, empty = no write, `grade_pop_at` set.
- `project`: pop follows the company (PSA vs CGC vs BGS missing -> all `None`), share base `total` = sum of grades 1..10, a card with pop but no graded price keeps `best_net` / `worth` unchanged (`None` / False), zero is kept as `0` (not `None`).
- a normal fetch of a raw single stores `grade_pop` (extend the existing `test_normal_fetch_stores_graded_keys_for_a_raw_single` style test).

Frontend (vitest): third line shows `pop 5.6k` with the right company after a grader change; `—` when null; `0` shown as `0`; tooltip has the exact number and share; drawer lines; fmtPop edge cases (999, 1000, 1049, 14517, 1_200_000).

Run only the affected files: `scripts/test.sh`, `scripts/test.sh fe`, `docker compose exec web npx tsc --noEmit`. Whole suite once before reporting.

## 6. Out of scope (ask before adding)

Sort / filter by population (low-pop 10s), population history or trend, a "gem rate" column, using population in Worth grading or net, alt.xyz / PSA pop page scraping, per-variant population, slab pop on the Slabs page (cert pages already carry it), Grid view, backfilling without a re-fetch.

## 7. Docs to update after the build

`docs/README.md` (Singles paragraph: pop line, needs a re-fetch), `docs/pricing.md` ("Grading upside": pop source, storage, limits), `docs/architecture.md` (`grade_pop` on cards, `AdapterResult.pop`, `grade_upside` response `pop`), `docs/decisions.md` (fill the built section: verified array order, BGS presence, deviations), `docs/grading-upside.md` (drop "population" from its out-of-scope line, link here), this file (status built + what was verified), `docs/roadmap.md` (tick Step 13, queue row, progress log), `CLAUDE.md` docs list.

## 8. Built (2026-12-04): what was verified, deviations

- **Array order**: checked on the saved fixture page. The `#pop-chart` Highcharts markup has x-axis category labels `1 2 ... 10` (left to right), series `PSA` and `CGC`, y-axis 0 / 5k / 10k / 15k; the data arrays peak at index 8 (grade 9 = 8985 for PSA) and fit under 15k, so index 0 = grade 1 ... index 9 = grade 10, ascending. **Not** checked against psacard.com/pop (Cloudflare wall, no live network in this build); do one spot check by hand (Mew ex 205 on the PSA pop page, PSA 10 should be near 5.5k, the page says "population census updated monthly").
- **BGS in `pop_data`**: the only saved product page has `psa` and `cgc` only. The parser accepts `bgs` / `sgc` / `ace` when present; whether PriceCharting ever sends `bgs` is **unverified** (one fixture). Until seen, the BGS picker shows `pop —` with the "Fetch prices" tooltip.
- **Projection**: sibling `pop` block on `grade_upside` (`{"8","9","10","total","as_of"}`, all `None` when the grader has no pop); cells unchanged, so `best_net`, `worth`, `sort=upside` cannot move (test `test_pop_never_changes_price_cells_or_worth`). `total` = sum of grades 1..10.
- **Storage**: `store_grade_pop` in `services/pricing/sales.py`, called in `_fetch_one` after the chart seed. Deviation: it matches an existing card only (no upsert) and bumps `valuation_cache`, because the cache holds the card docs `project` reads `grade_pop` from. `grade_pop` reaches the rows without a change: `valuate_items` loads whole card docs.
- **FE**: `fmtPop` (0-999 exact, `1.2k` under 10k, `14k`, `1.2M`), `popTip`, third line in `GradeCellView` (`whitespace-nowrap text-xs text-muted`), drawer line `pop 5.6k · 25 %` per grade. Rows without a `pop` block (older API) render no pop line; a block with nulls renders `pop —`.
- **Measured**: no extra request or page; payload +5 small fields per row.

## Official pop (Step 15, built 2026-12-06)
Counts per grader still sit in `cards.grade_pop.<COMPANY>` (plain 10 only: CGC Gem Mint 10, PSA 10; Pristine / Perfect / Black Label counts only in `grade_pop_meta.<COMPANY>.top` and the tooltip). `grade_pop_meta.<COMPANY> = {source, at, url?, top?}` records where it came from; an official source (CGC site, PSA site) is never overwritten by PriceCharting, whose numbers show `~` and the PriceCharting source in the tooltip. Official pop is fetched manually: Settings > Prices > Fetch population (CGC via the fetcher, PSA via the user's Chrome extension). Docs: `grading-pop-sources.md`.
