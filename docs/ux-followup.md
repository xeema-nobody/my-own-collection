# Step 20: finish Step 19 (test speed, Sold filters, shared components, structure)

**Status:** **built 2026-12-07** (20A-20H, all commits on `main`, pushed; deviations and numbers in section 7). Planned the same day (user request: "next step / follow up"). Follows `docs/ux-navigation-and-refactor.md` (Step 19, built; its section 12 lists what was left out and the measurements this step starts from).
**Rule of this step (same as 19):** **no functionality removed or changed**; every FE and BE test passes with unchanged assertions (only imports / routes in test setup may change; list each such test in the summary). Repo rules apply: trunk-based on `main`, tests first, only affected tests while working, `timeout` on long runs, one test command at a time, never `docker compose down -v`, never read or print `.env`, money = integer cents, missing = `None` never 0, UI kit + theme tokens only, no real-data writes (fixtures; real-stack checks are read-only GETs, `scripts/backup.sh` before anything that writes).

## 1. Why (measured at the end of Step 19, 2026-12-07)

| # | Finding | Evidence |
|---|---|---|
| F1 | **Frontend suite too slow for daily use**: 83 files, 484 tests, wall 84 s on the shared VM (Step 19 target was 45 s). | `scripts/test.sh fe all` |
| F2 | **The commit hook runs about 420 tests (73 s) whenever `lib/api.ts` is staged**, even for a type-only edit, because ~59 files import it. Every Trade / bundle tweak pays this. | commits `5edd2c5`, `63eeb29`; `.githooks/pre-commit` selects tests by importer |
| F3 | **`Scan.test.tsx` has a real 3 s wait** (`await new Promise(r => setTimeout(r, 3000))`, line 148); `CardWishlist.test.tsx` 4 tests take 6 s. | per-file times |
| F4 | **Sold list shows 30 rows, no filters, no paging**; Bought has all three. The Step 19 acceptance said "Sold and Bought lists with filters". | `pages/trade/Sold.tsx` `lines.slice(0, 30)`; `GET /api/collection/exits` returns the latest 100 rows |
| F5 | **`BundleSale.tsx` (146 lines, 12 KB) and `BundlePurchase.tsx` (110 lines, 9 KB) are ~70 % the same**: total with default, weights table with source badge, debounced preview query, `stale` / `can` logic, result notice. The same `null`-key bug was fixed twice in 18K. | files |
| F6 | **`Collection.tsx` is 357 lines / 31 KB** with the drawer pieces (`CostSection`, `Details`, `UnitPrice`) inside; selection bar markup is repeated in Collection, Wishlist, DeckCards; `OwnershipPick` and `OwnershipSwitch` overlap; no `MoneyInput` (forms still hand-wire label + input + error). | files |
| F7 | **`lib/api.ts` is 624 lines / 65 KB in one file** and the row type of the Collection drawer is `any`. | file |
| F8 | **Pages still live in a flat `pages/` folder** although the navigation has sections; no page title / breadcrumb says where you are on a card page, deck page or set page. | `ls web/src/pages` |
| F9 | **"+ Add" only links to the pages where the add dialogs live**, and 41 files still call `invalidateQueries` by hand (the named groups cover the stack / listing / wishlist / job cases only). | `AddMenu.tsx`, grep |

## 2. Decisions (defaults used by the implementation; the user can change them before the build)

| # | Question | Default |
|---|---|---|
| E1 | Sold list paging on the **server** (new `GET /api/trade/sold`) or client side over the existing 100 rows? | **Server** (`/api/trade/sold`): the existing endpoint keeps its shape (tests, Settings, stack drawer use it); the new one filters and pages by line (a bundle counts as one line) |
| E2 | `api.ts` split: re-export from `lib/api.ts` (imports unchanged) or change every import? | **Re-export**: `lib/api/<domain>.ts` + `lib/api.ts` re-exports, so no importer changes and the hook selects only the tests of the domain touched |
| E3 | Move page files with `git mv` into section folders? | **Yes**, one commit per section folder, imports updated in the same commit, no behaviour change |
| E4 | `+ Add` opens the real dialogs? | **Yes**, via a URL flag (`?add=sealed`, `?add=other`) that the target page reads once and then clears; "Scan with the phone" opens the existing QR panel the same way |
| E5 | New dependencies? | **None** |

## 3. Work plan (build in this order; tests first; one conventional commit per item)

Order rationale: 20A first (every later commit gets cheaper), 20B closes the one open acceptance item, 20C the `api.ts` split before the component refactors so their hook runs stay small, then components, then file moves, last polish and docs.

### 20A Test speed (F1, F2, F3)
- **Hook rule for type-only changes.** In `.githooks/pre-commit`, when a staged web file is `lib/api.ts` (or later `lib/api/*.ts`) and the staged diff changes **no runtime code** (only `export type` / `type` lines, detected with `git diff --cached -U0` filtered for lines that are not type declarations or comments), run `tsc` plus only the test files that mention one of the changed export names (grep of the names added / removed in the diff); otherwise keep today's rule. Put the logic in a small script `scripts/hook-web-tests.sh` (testable) with a test `tests/system/test_hook_web_tests.py` or a bats-style shell test using a temp git repo. Never skip `tsc`.
- **Fake timers** in `Scan.test.tsx` (the 3 s poll wait, line 148) and the slow `CardWishlist.test.tsx` test: `vi.useFakeTimers()` + `advanceTimersByTimeAsync`; assertions unchanged.
- **Shared default routes** in `src/test/utils.tsx`: `mockApi` merges `DEFAULT_ROUTES` (`/api/collection/summary`, `/api/dashboard/history`, `/api/admin/jobs`, `/api/alerts/unread-count`, `/api/admin/fetcher-status`) that a test may override; remove the hand-copied triples from the test files that have them (only deleting duplicated mock lines, no assertion edits). `renderPage` wraps in `Suspense` (lazy pages).
- **Measure** before / after: `scripts/test.sh fe all` wall time and per-file times (`--reporter=json` or verbose), hook time for a type-only `api` commit, the slowest 10 files. **Targets:** FE `all` <= 55 s on this VM (45 s if the VM is idle), type-only `api` commit <= 40 s, no single test over 3 s, 3 consecutive green runs.
- Tests: the hook script (type-only diff selects few tests, runtime diff selects the importers, deleted export name still selects its users); a test of `mockApi` defaults (override wins).

### 20B Sold: filters and paging (F4)
- **Backend** (`services/trade/sold.py`, route in `api/trade.py`): `GET /api/trade/sold?since&until&platform&reason&kind&q&limit&offset` returns `{items: [exit rows, same shape as GET /api/collection/exits], total_lines, totals: {cards, received, realised_known}}`; paging counts **lines** (a bundle's rows are one line and are never split across pages), newest first; `reason` in sold / gifted / removed; `kind` single / slab / sealed / other; `q` matches the card name. Read-only, O(exits) one pass. Bundle records stay `GET /api/collection/bundles?kind=sale`.
- **Frontend**: `pages/trade/Sold.tsx` gets the period selector (reuse `usePeriod`), reason / platform / kind selects, search, `Pagination`; the line rendering (`groupExits`, `BundleLine`) is unchanged. The sales KPI block stays on top.
- Tests: `tests/trade/test_trade_sold.py` (period, reason, platform, kind, name search, a bundle never split across pages, limit / offset / total_lines, other currency rows, bad params 422); `Trade.test.tsx` (filters send the right params, page change, empty state); the existing `DataTab.bundles.test.tsx` stays green.

### 20C Split `lib/api.ts` by domain (F7, F2)
- `lib/api/<domain>.ts` (`collection`, `bundles`, `trade`, `wishlist`, `decks`, `mtg`, `places`, `mystery`, `photos`, `publish`, `scan`, `admin`, `alerts`, `catalog`, `types` shared) each exporting its functions and types; `lib/api.ts` keeps `req`, `qs`, `money`, `ago`, `BASE`, game header code and re-exports everything, so **no importer changes**. The `api` object is composed from the domain objects (`export const api = { ...collectionApi, ... }`).
- Type the Collection drawer row once (`CollectionRow` in `lib/api/collection.ts`) and replace `any` in the drawer pieces (20F moves them).
- Tests: the existing `lib/api.test.ts` passes unchanged; a test asserts `Object.keys(api)` equals the key list captured before the split (no function lost) and that each domain file imports no component. Check `tsc`, build size does not grow.
- Done in small commits (types first, then one domain per commit); the hook now selects only importers of the domain file.

### 20D Shared bundle components (F5)
- `hooks/useBundlePreview.ts` (debounce via `useDebounced`, query key including the `null` / empty cases, `stale`, `can`, default total from the reference), `components/bundle/BundleTable.tsx` (rows, weight input with `MoneyInput`, source badge `SOURCE_LABEL`), `components/bundle/BundleResult.tsx` (result notice). `BundleSale` and `BundlePurchase` keep only what differs (sale: copies chips, fees, shipping, net, platform; purchase: reference prices, fetch missing, per-stack unit save). Move both dialogs to `components/bundle/` with `git mv`.
- Tests: new unit tests for the hook (stale after edit, null key does not fire, default total) and the table; **all of `Collection.bundle-sale|purchase|copies` and `DataTab.bundles` tests stay green unchanged**. Measure lines removed (target: -25 % over the two files).

### 20E Shared form and list pieces (F6)
- `components/ui/MoneyInput.tsx` (label, hint, error, optional clear, uses `parseEuros`), used by the forms that hand-wire label + input + parse today (`RemoveStack`, `SalePanel`, `AcquiredForm`, `AddOther`, `AddSealed`, `MysteryProposer`, `MysteryProduct`, `ListingPackDrawer`, `Reprice`, `SellDecks`, bundle dialogs). One form per commit; the rendered labels and `aria-label`s stay identical (tests find fields by label).
- `components/ui/BulkBar.tsx` (count text, slot for actions, Clear selection) used by Collection, Wishlist, DeckCards; wording unchanged ("n stacks selected", "n entries selected").
- `hooks/useListState.ts` (URL-backed filters, page, sort; `useUrlState` underneath) for Collection, Wishlist, DeckCards only (not Search).
- Merge `OwnershipPick` + `OwnershipSwitch` into one component with a `variant` prop; `InlineAction` shell only where it removes code (`RemoveStack`, `MoveOwnership`, `MoveToPlace`, `MoveToDeck`, `OpenProduct`).
- Tests: unit tests per new piece; every page test green unchanged.

### 20F Structure: page folders and the Collection split (F6, F8)
- `git mv` pages into `pages/overview/`, `pages/collection/`, `pages/decks/`, `pages/catalog/`, `pages/trade/` (existing), `pages/settings/` (existing); tests move with their page; imports updated in the same commit; `App.tsx` lazy imports follow. One commit per folder.
- Split `Collection.tsx`: `components/stack/StackDrawer.tsx`, `CostSection.tsx`, `UnitPrice.tsx`, `StackSection.tsx` (the repeated `<section className="space-y-1 border-t border-line pt-3 text-sm">` markup, also used by `SalePanel`, `PhotosPanel`, `Places`), `Collection.tsx` target <= 220 lines.
- `Collection` kinds share one `CollectionPage kind` wrapper if it removes code.
- Tests: all `Collection.*`, `Wishlist`, `DeckCards`, `Dashboard`, `Sets`, `Search` tests green with only import / path changes in the test files (list them).

### 20G Page headers, breadcrumbs, real Add dialogs (F8, F9)
- `app/PageHeader.tsx` (title, one-line description, actions slot, breadcrumb from `sections.ts`): on every page; card page `Catalog > Search > <card>`, deck page `Decks > My decks > <deck>`, set page `Catalog > Sets > <set>`. Title text must not duplicate an existing heading in a way that breaks `getByRole("heading", ...)` in tests: where a page already has an h1/h2, `PageHeader` replaces it only if the text is identical, otherwise it is added as the breadcrumb row only.
- `+ Add`: `?add=sealed` (opens Add sealed), `?add=other` (opens Add other), `?add=scan` (opens the QR panel); the page reads the flag once, opens the dialog, clears the param. `AddMenu` items point to those URLs.
- Tests: breadcrumbs from the table for every path of `sections.ts` (generated), each `?add=` flag opens the dialog and is cleared, `AddMenu` links.

### 20H Remaining invalidation lists, docs, full runs, push (F9)
- Convert the hand-written `invalidateQueries` lists that are really groups (settings tabs `afterCatalogChange`, `afterPriceFetch`, scan `afterScanAdd`, alerts) into named groups in `lib/invalidate.ts` with tests; leave single-key calls.
- Docs (section 6), `scripts/test.sh all` and `scripts/test.sh fe all` once each, commit, `git push origin main` (authorised by the implementation prompt), `docker compose restart app`, summary.

## 4. Acceptance (whole step)

- FE `all` and the type-only `api` hook run meet the 20A targets (numbers measured and written into section 7 below).
- Sold has period, reason, platform, kind, search and paging, server side; a bundle is never split across pages (tested).
- `lib/api.ts` is a re-export shell + helpers; each domain file <= 200 lines; `Object.keys(api)` unchanged (tested).
- `BundleSale` + `BundlePurchase` share the hook / table / result; `Collection.tsx` <= 220 lines; pages live in section folders; every page has a header / breadcrumb.
- `+ Add` opens the real dialogs.
- All existing tests pass with unchanged assertions (only imports / paths / the shared mock defaults in test setup change; list them). No new raw colours, no native selects, no float money, no new dependency. Legacy URL redirects still tested.

## 5. Risks

- Test-selection rule in the hook is shell logic: a wrong rule would skip a test that should run. Mitigation: it only narrows for **type-only** diffs, `tsc` always runs, `scripts/test.sh fe all` runs once at the end of the step, and the script has its own tests.
- `git mv` + import rewrites touch many files: do one folder per commit, run `tsc` first, then only the moved page's tests.
- `PageHeader` may add a second heading that breaks `getByRole("heading")` queries: see the rule in 20G; run the page tests after each page.
- `api.ts` split must not change the `api` object (tested by key list); circular imports between domain files: domain files import only `req`, `qs` and shared types.

## 6. Docs to update when built

`docs/ux-followup.md` (status, what was built, deviations, section 7 numbers), `docs/ux-navigation-and-refactor.md` (section 12: mark the items now done, point here), `docs/test-speed.md` + `docs/performance-and-test-stability.md` (new numbers, the hook rule), `docs/architecture.md` (front-end structure: page folders, `lib/api/*`, `components/stack|bundle`, `hooks/*`, `GET /api/trade/sold`), `docs/README.md` (Sold filters, Add menu, where pages live), `docs/bundles.md` (dialog files moved), `docs/roadmap.md` (Step 20 ticks, progress log), `docs/decisions.md` ("Front-end structure follow-up" E1-E5 outcomes), `CLAUDE.md` (doc list, layout line, hook rule in the Commands paragraph).

## 7. Built / measured (filled by the implementation)

### 7.1 Measurements (this VM, shared with other work; load average 7-17 during the runs, so compare ratios, not seconds)

| | Before 20A (start of Step 20) | After 20A | After 20H |
|---|---|---|---|
| FE `all` (`scripts/test.sh fe all`) | 83 files / 484 tests, **122 s** (load 17; 1 flaky failure in `Collection.grading` under that load, passes alone); Step 19 recorded 84 s | 84 files / 487 tests, **83 s** (load 7), 0 failures | 89 files / 502 tests, **100 s** (load 5; slower than after 20A because 5 new test files and 15 more tests were added, and the VM was busier), 0 failures |
| 10 slowest files before | Collection.grading 12.6 s, Scan 9.2 s, pages 6.0 s, Collection.list 5.2 s, bundle-copies 4.7 s, DeckCards 3.7 s, Collection.kinds 3.6 s, ListingPackDrawer 3.6 s, Reprice 3.3 s, bundle-purchase 3.1 s | | |
| 10 slowest files after 20A | | Collection.list 3.3 s, pages 3.2 s, Collection.kinds 3.1 s, Collection.grading 2.9 s, nav 2.6 s, bundle-copies 2.6 s, DeckCards 2.2 s, Collection.cost 2.1 s, bundle-purchase 2.1 s, AddSealed 2.1 s | pages 5.0 s, Collection.list 4.3 s, Collection.kinds 4.1 s, bundle-purchase 3.9 s, bundle-copies 3.7 s, Collection.grading 3.6 s, AddSealed 3.0 s, DeckCards 2.4 s, DeckCards.addset 2.3 s, Collection.cost 2.3 s (same files, about 20% slower: load 5 vs 7 does not explain it alone; the suite was not re-tuned) |
| `Scan.test.tsx` / `CardWishlist.test.tsx` | 9.2 s / 6 s (real 3 s wait; `userEvent.type` delay) | 1.4 s / 0.6 s | |
| Longest single test | 3.9 s (Worth grading preset) | below 3 s | |
| Hook, commit with a type-only change in `lib/api.ts` | 70 test files selected (about 420 tests, 73 s) | **0 or few test files + tsc, 20 s** (a type no test mentions; a type some tests mention runs only those) | not re-measured; the rule is unchanged, tested in `tests/system/test_hook_web_tests.py` |
| `vite build` initial JS chunk | 377.65 kB (gzip 121.30 kB) | unchanged (no runtime change) | 381.60 kB (gzip 122.61 kB), +1% (breadcrumbs, `useAddFlag`, new shared components) |

Target FE `all` <= 55 s **not met** on this VM (83 s at load 7): 84 files each import the whole app (import 30 s + environment 48 s of CPU time over 2 workers), the fake timers and the `userEvent` delay only removed the two outliers. The hook target (<= 40 s for a type-only `api` commit) is met.


### 7.2 What was built (per item) and deviations

- **20A** `scripts/hook-web-tests.sh` (+ `tests/system/test_hook_web_tests.py`), fake timers in `Scan.test`, `userEvent` delay 0 in `CardWishlist.test`, `DEFAULT_ROUTES` in `test/utils.tsx`. FE target not met (see above).
- **20B** `GET /api/trade/sold` (`services/trade/sold.py`, paging by line, bundle never split) + filters / paging on `/trade/sold`.
- **20C** `lib/api.ts` is a re-export shell; domain files in `lib/api/*.ts`. **Deviation:** the http core (`BASE`, `req`, `qs`, `post`, `ApiError`, game header) lives in `lib/api/http.ts`, not in `api.ts`, to avoid circular imports. `api.shape.test` compares sorted keys.
- **20D** `hooks/useBundlePreview.ts` (`useBundleDialog`), `components/bundle/{BundleSale,BundlePurchase,BundleTable,BundleResult}.tsx`. **Deviation:** one `useBundleDialog` hook instead of separate hook + table state; dialogs are -16% in bytes (target -25% not met).
- **20E** `MoneyInput` (all money forms; MysteryProposer / MysteryProduct gain `inputMode=decimal`), `BulkBar`, `useListState`, `OwnershipControl`, `InlineAction`. **Deviation:** `DeckCards` keeps local state (URL-backing it would change behaviour).
- **20F** pages in `pages/{overview,collection,decks,catalog,trade,settings,scan}/`; `Collection.tsx` 353 -> 218 lines; `components/stack/{StackDrawer,CostSection,UnitPrice,StackSection}.tsx`, `pages/collection/{CollectionKpis,FilteredTotals}.tsx`; `CollectionRow` type. The optional `CollectionPage` wrapper was not built (no code saved).
- **20G** `app/PageHeader.tsx` is a breadcrumb only (card and deck pages; `breadcrumbs()` + `DETAIL_PAGES` in `app/sections.ts`), **no title/description/actions slot**: every page keeps its own `h1` so `getByRole("heading")` tests stay valid. `hooks/useAddFlag.ts`: `?add=sealed|other|scan` opens the real dialog and is cleared; Add menu links use it.
- **20H** groups `afterCatalogChange`, `afterJaSetsChange`, `afterDeckDataChange`, `afterCardImagesChange`, `afterPriceFetch`, `afterScanAdd`, `afterAlertsChange` in `lib/invalidate.ts`. `ScanToast` now also refreshes `deck-cards` (one more refetch, no visible change).
- **Outside Step 20:** Cardmarket match for reprinted cards (`HIT_RE` in `providers/price/cardmarket.py` accepts a multi-token set code such as `CEL BS 73`); tests in `tests/pricing/test_adapters.py`.
- Test files whose setup (not assertions) changed: `Scan.test`, `CardWishlist.test`, `Collection.list.test`, `Collection.bundle-purchase.test`, `pages.test`, `game.test` (default mock lines removed), `DataTab.bundles.test` (route `/api/trade/sold`), `bundleUtil.test` -> `hooks/useDebounced.test` (moved), `ownership.test` (imports); page tests moved with their pages (imports only). No default `/api/collection/summary` mock (shapes differ per test).

## 8. Prompt for the implementation session

Paste into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/ux-followup.md completely (findings F1-F9, decisions E1-E5 = defaults, work plan 20A-20H, acceptance, risks, docs list), then section 12 of docs/ux-navigation-and-refactor.md (what Step 19 left out and the baseline numbers) and the Step 20 entries in docs/roadmap.md and docs/decisions.md. Nothing of Step 20 is built yet. Use the defaults E1-E5 unless I changed them below.

Implement 20A to 20H exactly as written, in the order 20A, 20B, 20C, 20D, 20E, 20F, 20G, 20H, trunk-based on main, one small conventional commit per item (per folder for page moves, per form for MoneyInput, per domain for the api split), tests first. NO functionality may change: every existing FE and BE test must pass with unchanged assertions (only imports / paths / shared mock defaults in test setup may change; list each such test in the summary). Run only the affected tests while working (scripts/test.sh <files>, scripts/test.sh fe <files>), wrap long runs in `timeout`, run one test command at a time, trust the pre-commit hook for the final check of each commit (do not run the same tests by hand first), never `docker compose down -v`, never read or print .env, never change my real collection data (fixtures only; for real-stack checks use read-only GETs and run scripts/backup.sh before anything that writes). Money = integer cents, missing = None never 0, UI kit and theme tokens only (no raw colours, no native selects), no new dependencies. Every legacy URL must keep redirecting (the existing nav tests must stay green).

Measure before you start and after 20A and after 20H: `scripts/test.sh fe all` wall time and the 10 slowest test files, the hook run time and number of tests for a type-only `lib/api` commit, `vite build` initial chunk size; write the numbers into section 7 of docs/ux-followup.md.

After the last item: run `scripts/test.sh all` and `scripts/test.sh fe all` once each, update every doc of section 6 of docs/ux-followup.md (status, built, deviations, numbers), commit, `git push origin main` (I authorise this push; it deploys), restart the app container (`docker compose restart app`), and finish with a summary: what changed per item, where I find things now (old place -> new place), deviations from the doc and why, measured before / after, anything not done, and what I must do by hand.
```
