# UX, navigation, purchases and front-end structure (roadmap Step 19)

**Status:** analysis and plan written 2026-12-07; **decisions D1-D7 answered by the user 2026-12-07 (all defaults, section 4.4)**; implementation started the same day (progress in `docs/roadmap.md` Step 19 and section 12 below).
**Rule of this step:** **no functionality is removed or changed.** Features work as the user wants; this step moves them, names them better, adds one new area (purchases / comparison), removes duplicated code and fixes measured slowness. Every old URL keeps working (redirects). Rules of the repo apply: trunk-based on `main`, tests first, only the affected tests while working, `timeout` on long runs, never `docker compose down -v`, never read `.env`, money = integer cents, missing = `None` never 0, UI kit + theme tokens only.

## 1. The request (user, 2026-12-07)

1. It is strange where things are. Many things sit in the top bar, others behind Settings; as a user it is not intuitive where to find, manage and handle pages, features and navigation. Re-arrange components, pages and navigation **without changing functionality**; propose a nicer UX/UI for where every feature lives.
2. **Purchases** must be added (what I bought, from where, for how much) and **compared** with what I sold / received.
3. Analyse the front-end components: find duplication, propose reusable abstractions (readability, scalability).
4. Verify and identify performance issues in the pages and in the tests (sometimes too slow).
5. Plan, update the docs, give an implementation prompt for a fresh session; after the implementation: update docs, commit, push (deploys), summarise.

## 2. Analysis: where things are today (measured 2026-12-07)

### 2.1 Navigation inventory

Top bar (one row, 14 links + 3 widgets), `web/src/App.tsx`:

`Search` · `Slabs` · `Singles` · `Wishlist` · `Deck cards` · `Decks` · `Sealed` · `Others` · `Sets` · `Places` · `Dashboard` · `Reprice` · `Alerts (badge)` · `Settings` · right side: game selector, fetcher badge, theme toggle. Plus the phone shell `/scan` (own layout, no nav).

Settings has 5 tabs (`pages/Settings.tsx`) and several of them are not settings:

| Settings tab | Sections inside | What it really is |
|---|---|---|
| Catalog | Actions (import sets, pick sets), Coverage audit, Japanese sets, Card images, Deck data | Setup / maintenance (a setting) |
| Prices | Fetch all prices, Fetch population, Price fetching, Price sources, Prices | Daily operation + setup (half and half) |
| Automation | Daily update, Scheduled runs, Status | Operation (also on the Dashboard) |
| **Data** | Export, Import, Photos, **Sales**, **Sold / gifted / removed history**, **Vinted publish queue** | Mixed: backup tools **and** the selling workflow |
| Jobs | Running / past jobs | Operation (progress also shown inline on several pages) |

### 2.2 Findings (what makes it hard to find things)

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| N1 | **The selling workflow is split over three places.** Publishing and listing are in the stack drawer and the Collection bulk bar, repricing is the top-level `Reprice`, the Vinted publish queue, the sales report and the sold history are buried in `Settings > Data`, bundles are in the Collection bulk bar. | `DataTab.tsx` renders `SalesSection`, `ExitsSection`, `PublishQueueView`; `Reprice.tsx`; `Collection.tsx` | The user asked "where do I see the sold ones?" and the honest answer is "Settings, Data, scroll down". |
| N2 | **Purchases have no home.** Cost lives on each stack (`acquired`), bundle purchases only in the API, nothing lists or sums what was bought, nothing compares spent vs received. | `app/api/bundles.py` (`GET ?kind=purchase`), no FE caller; `sale.report()` only knows sold | A whole half of "money in / money out" is invisible. |
| N3 | **Flat top bar with 14 links.** Collection kinds (Slabs, Singles, Sealed, Others), things you want (Wishlist), deck things (Deck cards, Decks), catalog browsing (Search, Sets), storage (Places) and monitoring (Dashboard, Reprice, Alerts) sit at the same level; Sealed and Others are separated from Slabs / Singles by Wishlist / Deck cards / Decks. | `App.tsx` order | No grouping, no hierarchy; the bar overflows on a narrow window (no responsive behaviour). |
| N4 | **Settings mixes setup, daily operation and history.** "Prices" holds the daily fetch buttons, "Automation" holds the daily update (also on the Dashboard), "Data" holds sales. | table above | Users go to Settings for day-to-day work, so Settings is where everything ends up. |
| N5 | **The same action exists in several places, with different shells.** `BulkFetch` is rendered in Dashboard, Collection, Wishlist and Settings > Prices; `DailyUpdate` in Dashboard and Settings > Automation; job progress in `FetchProgress` / `BulkFetch` / `CardFetch` / `PopFetch` / `DailyUpdate` / `DeckData` / `CardImages` / Jobs tab. | grep of the components | Each copy polls and renders progress on its own; users cannot tell where "the" fetch lives. |
| N6 | **Landing page is Search**, not the overview. The Dashboard (value, movers, data quality) is the 11th link. | `Route path="/"` | First screen is a catalog search, not "my collection". |
| N7 | **Add flows are scattered.** Add card = Search / card page, Add sealed = Sealed page, Add other = Others page, Scan = separate phone page, Bundle purchase = Collection bulk bar. | pages | No single "add something" entry. |
| N8 | **Alerts is a full nav item but is a notification.** Unread count is a badge on a text link. | `AlertsLink` | Takes a top-level slot; a bell icon is the usual place. |
| N9 | **Page titles / breadcrumbs are missing.** Pages start straight with content; sub-pages (card detail, deck, set) have no "where am I". | pages | Hard to know the current section after a deep link. |

## 3. Proposed information architecture

### 3.1 Principles

- **Group by what the user is doing**: look at the overview, work with the collection, build decks, sell and buy, browse the catalog, maintain the system. Never more than 6 top-level entries.
- **Two levels**: a primary bar (sections) and a secondary tab row under it (pages of the section). A page never needs a third level.
- **Settings is for setup and maintenance only**; everything an owner does weekly (sell, price check, publish, daily update) leaves it.
- **Money is one place**: what I paid, what I got, how they compare.
- **One owner per action**: the action keeps one canonical home; other pages link to it (or show a compact summary), they do not re-implement it.
- Every old URL still works (redirects table in 3.3). No page is deleted.

### 3.2 Sitemap

```
My Collection        [ Overview ] [ Collection v ] [ Decks ] [ Trade ] [ Catalog ] ................. [+ Add] [Game v] [bell 3] [jobs] [gear] [theme]

Overview             /                      (was Dashboard; Search is no longer the landing page)
                     value, movers, data quality, daily update (compact), opening ROI, "what needs attention"

Collection  v        /collection/singles    Singles          (was /singles)
                     /collection/slabs      Slabs            (was /slabs)
                     /collection/sealed     Sealed           (was /sealed)
                     /collection/others     Others           (was /others)
                     /collection/wishlist   Wishlist         (was /wishlist)
                     /collection/places     Places           (was /places)

Decks                /decks/cards           Deck cards       (was /deck-cards)
                     /decks                 Decks            (unchanged; /decks/:id unchanged)

Trade (new)          /trade                 Overview         NEW: spent vs received, profit, by month / kind / platform
                     /trade/sold            Sold             was Settings > Data "Sold, gifted and removed" + Sales
                     /trade/bought          Bought           NEW: purchases (section 5)
                     /trade/listings        Listings         was /reprice (Reprice listed cards) + published list
                     /trade/queue           Vinted queue     was Settings > Data "Vinted publish queue"

Catalog              /catalog               Search           (was / and /search)
                     /catalog/sets          Sets             (was /sets)
                     /cards/:id             Card detail      (unchanged URL; breadcrumb "Catalog > Search")

Utility (right side of the bar, not sections)
  + Add              menu: Add card (opens Catalog search), Add sealed, Add other, Scan with phone, Bundle purchase
  Game               game selector (unchanged)
  Bell               Alerts inbox page /alerts (unchanged URL), unread badge on the bell, rules stay on that page
  Jobs               small progress pill: shows running fetch / import / daily update, click opens /settings?tab=jobs
  Fetcher            the fetcher status dot (unchanged), moves into the jobs pill tooltip
  Gear               Settings

Settings (gear)      /settings?tab=...  (same URL scheme)
                     Catalog      import sets, coverage audit, Japanese sets, card images, deck data
                     Prices       price sources, price fetching rules, population sources
                     Automation   scheduled runs, status
                     Data         export, import, photos, backup info
                     Jobs         running and past jobs
```

Top-level count: 5 sections + Utility group (was 14 links + 3 widgets).

### 3.3 Route table (old URL -> new URL, all kept as redirects)

| Old | New | Notes |
|---|---|---|
| `/` | `/` | now the Overview (Dashboard). Decision D1 (default: yes) |
| `/dashboard` | `/` | redirect |
| `/` as Search (today the landing page) | `/catalog` | Search moves to `/catalog`; the header gets a small global search box that goes to `/catalog?q=` (decision D2) |
| `/singles`, `/slabs`, `/sealed`, `/others` | `/collection/singles` ... | redirect, query string kept (`/singles?sort=value` still works: Dashboard links use it) |
| `/collection` | `/collection/singles` | already a legacy redirect today |
| `/wishlist`, `/places` | `/collection/wishlist`, `/collection/places` | redirect |
| `/deck-cards` | `/decks/cards` | redirect |
| `/sets` | `/catalog/sets` | redirect |
| `/reprice` | `/trade/listings` | redirect |
| `/settings?tab=data#sales` etc. | `/trade/sold`, `/trade/queue` | the three moved sections get redirects by tab + hash |
| `/alerts` | `/alerts` | unchanged (reached by the bell) |
| `/scan` | `/scan` | unchanged (phone shell) |
| `/cards/:id`, `/decks/:id` | unchanged | |

Redirects use `<Navigate replace>` inside `App.tsx` and keep `location.search` and `location.hash`. Tests assert each old URL lands on the new one with its query.

### 3.4 Navigation components

- `AppShell` (header, section bar, secondary tabs, content container) replaces the inline markup of `App.tsx`.
- `nav/sections.ts`: **one declarative table** (section -> label, icon, path, children[], visibility predicate like `deckCards`, `decks`, game flags). The primary bar, the secondary tabs, the "+ Add" menu, the breadcrumbs, the redirects and the nav tests all read this table (today the list lives only in JSX).
- Primary bar: icon + label, active section highlighted, sections with children show the secondary tab row under the bar (sticky). On narrow widths (< 900 px) the bar collapses to a hamburger drawer; the tab row scrolls horizontally.
- `PageHeader` (title, optional one-line description, right-aligned actions, breadcrumb) used by every page, so every page says where you are and what it is for.
- `AddMenu` (the "+ Add" popover) and `JobsPill` (global progress) are new small components; both reuse existing logic (add dialogs, jobs query).
- Keyboard shortcuts: not built (D5 = no).

### 3.5 What moves where (no logic changes)

| Component / feature today | Lives now in | Lives after |
|---|---|---|
| `SalesSection`, `ExitsSection` | `settings/DataTab.tsx` | `pages/trade/Sold.tsx` (+ KPIs on `Trade overview`) |
| `PublishQueueView` | `settings/DataTab.tsx` | `pages/trade/Queue.tsx` |
| `Reprice` page | `/reprice` | `pages/trade/Listings.tsx` (same component, new route + header) |
| `DailyUpdate` | Dashboard compact + Settings > Automation | owner: Overview (compact) and Settings > Automation (full); both already exist, nothing removed |
| `BulkFetch` | Dashboard, Collection, Wishlist, Settings > Prices | stays on Collection and Wishlist (context), Overview (compact), Settings > Prices (full); all four render the **same** `BulkFetch` + the shared job hook (section 6) |
| Bundle purchase history (API only) | none | `Trade > Bought` |
| Alerts link | top bar | bell icon; page unchanged |
| Export / Import / Photos | Settings > Data | stay |

## 4. Plan summary and decisions

### 4.1 Phases (details and tests in section 9)

- **19A** shared foundations: `lib/money.ts`, `lib/queryKeys.ts` + `lib/invalidate.ts`, `useSelection`, `useJob`.
- **19B** navigation shell: `nav/sections.ts`, `AppShell`, `PageHeader`, redirects, tests.
- **19C** move pages to the new sections (Collection, Decks, Catalog groups) and split `Collection.tsx`.
- **19D** Trade: backend purchases + report, `Trade` overview / Sold / Bought / Listings / Queue pages, remove the moved sections from Settings > Data.
- **19E** utility area: `+ Add` menu, `JobsPill`, bell, global search box.
- **19F** shared components: bundle dialogs, bulk bar, list scaffolding, drawer pieces.
- **19G** performance: route-level code splitting, polling consolidation, test speed.
- **19H** docs, full test runs, commit, push, restart, summary.

### 4.2 Not changed

All API routes and response shapes (except the new purchases / trade endpoints, additive), data model (additive only), every dialog's behaviour and wording, the phone scan flow, deck builders, pricing, scheduler.

### 4.3 Risks

- Many files move: do it in small commits with the old paths redirected first (19B), then move pages (19C); never leave a broken link: a test walks `sections.ts` and asserts every path renders, and every legacy path redirects.
- Deep links in docs / bookmarks: the redirects table covers them.
- The Collection page has 15 lines over 200 characters and inline drawer components; splitting it must keep `Collection.*.test.tsx` green without editing assertions.

### 4.4 Decisions (answered by the user 2026-12-07: all defaults chosen)

| # | Question | Answer = default |
|---|---|---|
| D1 | Landing page = Overview (Dashboard) instead of Search? | **Yes**; Search stays one click away and in the header search box |
| D2 | Global search box in the header? | **Yes** (goes to `/catalog?q=`) |
| D3 | Section name for sell + buy: "Trade" or "Sales" or "Money"? | **Trade** (`/trade`) |
| D4 | Purchases from stacks + exits only (v1), or also an append-only purchase ledger (exact per transaction, section 5.4)? | **v1 derived**; the ledger (5.4) is not built and not planned in this step |
| D5 | Keyboard shortcuts for sections? | **No** (not built) |
| D6 | Alerts as bell icon instead of a text link? | **Yes** |
| D7 | Should Deck cards live under Decks (default) or stay under Collection? | **Under Decks** |

## 5. Purchases and the sales vs purchases comparison

### 5.1 What the data can answer today

- Each stack has `acquired = {type: purchased|pulled|traded|gift|other, price (per copy, cents), currency, date, source, bundle_id?}`.
- Sold / gifted / removed copies keep a snapshot of `acquired` on their `collection_exits` row (cost basis survives).
- Bundle purchases keep a `collection_bundles` record (`kind: "purchase"`, total, members, source, date).
- Merging copies into one stack uses a weighted average: **individual purchase events inside a stack are not kept** (this is why a ledger would be exact, D4).

### 5.2 Definitions

- **Spent (purchases)** = cost of copies still owned (`acquired.price x quantity`, type `purchased` or `traded`, price > 0) + cost snapshot of copies that left (every exit reason, same filters). `pulled`, `gift` and `other` with no price are **not** spent and are shown as "free / pulled" counts. Unknown cost is counted separately ("n stacks without cost"), never as 0.
- **Received (sales)** = `sold.net` (price - fees - shipping, built in 18J), EUR rows only, like today.
- **Profit realised** = existing `realised` (only rows with a known cost).
- **Net cash** = received - spent (all time or per period); **Still owned at cost** = cost of copies not sold; **Unrecovered** = cost of copies gifted / removed.
- Currency: EUR rows are summed; other currencies are listed separately ("USD 12.00 not converted"), as the report does today.

### 5.3 Backend (additive)

- `services/trade/purchases.py`: `list_purchases(db, game, kind, since, until, source, type, q, limit, cursor)` builds rows from stacks (`status: "owned"`) and exits (`status: "sold" | "gifted" | "removed"`) with `{id, card_id, name, kind, quantity, unit_price, total, currency, date, source, type, bundle_id, status, exit_id?}`; bundle purchases appear as one grouped row (members listed). `report(db, game, since, until)` returns `{spent, received, net_cash, realised, owned_at_cost, unrecovered, free_count, no_cost_count, by_month[{month, spent, received}], by_kind, by_source, by_platform, currency_other{}}`.
- Routes (router `api/trade.py`, prefix `/api/trade`): `GET /purchases`, `GET /report?since&until`. Read-only; the sold side keeps using `/api/collection/exits` and `/api/collection/sales/report`.
- Tests (`tests/trade/test_trade_purchases.py`, `tests/test_trade_report.py`): owned stack with cost, sold exit with snapshot cost, gifted exit (unrecovered), pulled card (free, not spent), stack without cost (counted apart), bundle purchase grouped once with exact total, weighted-merge stack, other currency, period filter, kind filter, month grouping, old exits without `net` (computed on read), the totals add up (`spent = owned_at_cost + cost of exits`).

### 5.4 Optional ledger (not built by default, D4)

`collection_purchases` append-only `{stack_id, card_id, quantity, unit_price, currency, date, source, type, bundle_id?}` written by `collection.add`, `acquisition.apply_patch` (when price set), `buy` (bundle), with a one-off backfill from current stacks. Gives exact per-transaction history including merged stacks. Needs the user's go because it adds a write on every add / edit.

### 5.5 Pages

- `Trade overview` (`/trade`): KPI row (Spent, Received, Net cash, Realised profit, Still owned at cost), a **spent vs received by month** chart (existing chart components), breakdown tables by kind, source and platform, a period selector (all time, this year, last 90 days, custom). Items without cost shown as a warning line linking to Singles with the "cost missing" filter.
- `Sold` (`/trade/sold`): the Sales KPIs and the sold list from Settings > Data (bundles grouped, copy and "was published on", received), with filters (period, platform, kind, search) and pagination instead of the fixed 30 rows.
- `Bought` (`/trade/bought`): purchases table (date, item, qty, unit, total, source, type, status owned / sold; bundle purchases grouped), filters (period, source, type, kind, status), totals footer. Row click opens the stack drawer (owned) or the card page.
- `Listings` (`/trade/listings`): the Reprice page unchanged, with the published summary on top.
- `Queue` (`/trade/queue`): the Vinted publish queue unchanged.

## 6. Component analysis and abstractions

Measured with grep over `web/src` (2026-12-07). Sizes are characters because the code is written with very long lines (`Collection.tsx` 31 KB in 355 lines, `api.ts` 63 KB in 611 lines, 15 lines over 200 characters in `Collection.tsx` alone), so line counts understate the size.

### 6.1 Duplications found

| # | Duplication | Where (evidence) | Proposed abstraction |
|---|---|---|---|
| C1 | **Money parsing** (`euros text -> cents`) re-implemented **12 times** with different behaviour (some return `NaN`, some `null`, some ignore the comma): `cents` in `RemoveStack`, `SalePanel`, `Reprice`, `ListingPackDrawer`, `AddOther`, `MysteryProposer`, `MysteryProduct`, `SellDecks`, `AcquiredForm`; `eurosToCents` in `bundleUtil`, `lib/wishlist`; `eurosToCentsParam` in `lib/collectionList`; inline `Math.round(+x * 100)` in `Collection` and `CardCollection`. | grep `const cents`, `eurosToCents` | `lib/money.ts`: `parseEuros(text): number \| null` (comma or dot, never `NaN`, never 0 for empty), `formatEuros(cents)`, `centsToInput(cents)`; `<MoneyInput>` UI component (label, hint, error, optional clear) used by every form. One test file with the edge cases (comma, empty, negative, 1.005, large). |
| C2 | **Cache invalidation lists** repeated and drifting: `["collection"]` 16x, `["jobs"]` 16x, `["alerts"]` 8x, `["wishlist"]` 7x; `RemoveStack` invalidates 3 keys, `BundleSale` 4, others 1-2, so some actions leave a stale screen (e.g. Sold history after a single sale). | grep `invalidateQueries` | `lib/queryKeys.ts` (typed key factory) + `lib/invalidate.ts` with named groups: `afterStackChange(qc)` (collection, dashboard, exits, sales, trade), `afterPriceFetch(qc)`, `afterWishlistChange(qc)`; actions call the group, never a hand-written list. |
| C3 | **Selection + bulk bar**: `useState<Set<string>>` pick logic in `Collection`, `Wishlist`, `DeckCards`, `Search`, `Places`, `CatalogTab`, `JaSets`, `PriceChart`, `Settings`; each re-implements toggle / select-all / clear and a bar of actions. | grep `useState<Set<string>>` | `hooks/useSelection.ts` (`toggle`, `toggleAll`, `clear`, `has`, `size`, `ids`) and `<BulkBar count actions>` in the UI kit. |
| C4 | **List page scaffolding** (filters in URL params, sort, pagination, table / grid toggle, presets, "n stacks match" summary) in `Collection`, `Wishlist`, `DeckCards`, `Search`, `Sets`. | pages | `hooks/useListState.ts` (URL-backed filters, page, sort) and `<ListToolbar>` / `<ResultSummary>`. Start with Collection + Wishlist + DeckCards; do not force Search. |
| C5 | **Bundle sale / purchase dialogs** are ~70 % the same: total field with default, weights table with source badge, debounced preview query, `stale` / `can` logic, result notice, same `null`-key bug fixed twice in 18K. | `BundleSale.tsx`, `BundlePurchase.tsx` | `hooks/useBundlePreview.ts` (debounce, key, preview query, stale, default total), `<BundleTable>` (rows, weight input, source badge), `<BundleResult>`; the two dialogs keep only what differs (copies chips / net for sale, reference prices / fetch missing for purchase). |
| C6 | **Job progress and polling**: 13 separate `useQuery` polls (`jobs` 3 s in Settings and 5 s in Dashboard under the same key, `fetcher-status` 5 s, `publish-queue` 5 s twice, `alerts/unread` 60 s, scan 2-4 s, `deck-data`, `card-images`, `ja-import`, `daily update`, `pop`); `FetchProgress` rendered by 5 different components. | grep `refetchInterval` | `hooks/useJob.ts` + one shared `useJobs()` poll whose interval adapts (fast only while something runs, slow or off otherwise) and a global `JobsPill`; `FetchProgress` becomes the only renderer. |
| C7 | **Stack drawer pieces inside `Collection.tsx`**: `CostSection`, `Details`, `UnitPrice` (about 100 lines) live in the page file; `Wishlist` and `DeckCards` have their own drawers with the same section layout (`<section className="space-y-1 border-t border-line pt-3 text-sm">`). | `Collection.tsx` lines 54-147 | Move to `components/stack/` (`StackDrawer`, `CostSection`, `UnitPrice`, `StackSection` wrapper for the repeated section markup). |
| C8 | **Inline action forms** (collapsed button -> form -> mutate -> invalidate -> done notice): `RemoveStack`, `MoveOwnership`, `MoveToPlace`, `MoveToDeck`, `OpenProduct`, parts of `SalePanel`. | components | `<InlineAction label title onSubmit>` shell with pending / error / done handling; each form keeps its fields. Do this last and only where it removes code. |
| C9 | **Pickers**: `OwnershipPick` and `OwnershipSwitch` overlap; `PlacePicker` and `MoveToPlace` overlap; `GradeSelector`. | components | Merge `OwnershipPick` + `OwnershipSwitch` into one component with a `variant`; leave the rest. |
| C10 | **Section markup**: `<section className="space-y-1 border-t border-line pt-3 text-sm" aria-label=...><h3 className="font-medium">` repeated in Collection, SalePanel, PhotosPanel, Places. | grep | `StackSection` (C7) / existing `Section`. |
| C11 | **Dense code**: `any` props for rows (`i: any` in the Collection drawer), 63 KB `api.ts` in one file. | files | Type the row once (`CollectionRow`) in `lib/types`; split `api.ts` by domain (`api/collection.ts`, `api/trade.ts`, ...) re-exported from `lib/api.ts` so imports do not change. Optional, last (19F). |

### 6.2 Target structure

```
web/src/
  app/            AppShell, nav/sections.ts, PageHeader, AddMenu, JobsPill, redirects
  pages/
    overview/     (was Dashboard)
    collection/   Singles/Slabs/Sealed/Others use one <CollectionPage kind>; Wishlist; Places
    decks/        DeckCards, Decks, MtgDecks
    trade/        Overview, Sold, Bought, Listings, Queue
    catalog/      Search, Sets, CardDetail
    settings/     Catalog, Prices, Automation, Data, Jobs
  components/
    ui/           existing kit + MoneyInput, BulkBar, PageHeader parts, InlineAction
    stack/        StackDrawer, CostSection, UnitPrice, StackSection
    bundle/       BundleSale, BundlePurchase, BundleTable, BundleResult
  hooks/          useSelection, useListState, useJob(s), useBundlePreview, useDebounced
  lib/            money.ts, queryKeys.ts, invalidate.ts, exits.ts, api (split optional)
```

Moves are done with `git mv` so history follows; imports are updated in the same commit; no behaviour change.

## 7. Performance and test analysis (measured 2026-12-07)

### 7.1 App

| # | Finding | Evidence | Action |
|---|---|---|---|
| P1 | **One 1.16 MB JavaScript bundle**, no code splitting; every page (decks, scan, sets, charts) is parsed on the first load. | `web/dist/assets/index-*.js` 1,164,950 bytes, no `lazy(` in `src` | Route-level `React.lazy` + `Suspense` for every page and for the chart code; expect the initial chunk to drop well below 500 KB. Measure with `vite build` before / after (19G). |
| P2 | **Polling is scattered and partly redundant**: `jobs` is polled every 3 s by Settings and every 5 s by the Dashboard (same query key, two intervals); `publish-queue` every 5 s in two components; `fetcher-status` every 5 s forever; `alerts/unread` every 60 s; none stop when the tab is hidden. | grep `refetchInterval` (13 places) | One adaptive `useJobs()` (3 s only while a job runs, else 30 s, paused while the tab is hidden: `refetchIntervalInBackground: false`), publish queue polls only while the Queue page or the stack drawer is open, fetcher status 15 s. |
| P3 | **API is fast; cold start of the valuation cache is the only slow call**: `/api/collection?kind=singles&size=50` cold 0.34 s, warm 0.02 s; summary, sales report, exits, sets 6-12 ms warm (local, real data). Step 17 already throttled rebuilds (`VALUATION_MIN_REBUILD_S`, prewarm). | curl timings | No backend change. New Trade endpoints must stay O(stacks + exits) with one pass; add a short in-process cache keyed by the valuation cache version if the report takes more than 100 ms on the real data. |
| P4 | **Container memory is within limits**: `moc-app` 125 MB / 512, `moc-web` 224 MB / 1 GB (Vite dev server), `moc-mongo` 300 MB / 768, `moc-mongo-test` 400 MB / 768 (limit 768). | `docker stats` | `moc-mongo-test` sits at 52 % when idle after a run: keep; stop it with `scripts/test.sh stop` when not testing (documented). |
| P5 | **Dev server in daily use** (Vite dev, file watchers, `npm install` at start) instead of the built app. | `docker-compose.yml` | Still a user decision (Step 17J). Not changed here; mention in the summary. |

### 7.2 Tests

Baseline measured 2026-12-07 on the shared Docker VM (vitest 2 workers, JSON reporter), plus what happened while building Step 18:

| Suite | Result |
|---|---|
| Backend `scripts/test.sh all` | 1534 tests, **68 s** (xdist, dedicated tmpfs mongo). Healthy. |
| Frontend `vitest run` (all) | 74 files, 437 tests, 0 failures; the **sum of file times is 100 s**, wall about 55-60 s with 2 workers. **No single test is slow** (slowest 5.1 s in `Scan.test.tsx`, then 2.4 s, 1.8 s, 1.6 s). |
| Pre-commit hook (staged web files) | 85 tests (about 90 s with `tsc`) for a change to one component; **394 tests** when `lib/api.ts` was in the commit. |

Slowest FE files: `pages/Scan.test.tsx` 9.6 s (15 tests), `components/CardWishlist.test.tsx` 6.3 s (4 tests, one 2.4 s), `Collection.bundle-copies` 4.6 s, `pages.test.tsx` 4.6 s (29 tests), `Collection.list` 4.4 s, `Collection.kinds` 3.3 s, `Collection.bundle-purchase` 3.2 s, `Collection.bundle-sale` 3.2 s, `Collection.grading` 2.7 s, `PhotosPanel` 2.6 s. The nine `Collection.*` files together cost 25 s (a quarter of the suite).

| # | Finding | Evidence | Action |
|---|---|---|---|
| T1 | **Cost is per file (import + jsdom), not per test.** 74 files x about 1.3 s average; each page test imports the whole page tree and `lib/api.ts` (63 KB) before the first assertion. | sum of files 100 s vs slowest test 5.1 s; `docs/test-speed.md` measured import 31 s + jsdom 47 s of 172 s | Splitting `Collection.tsx` (19C), `api.ts` by domain (19F) and lazy pages (19G) shrink what each test file imports; measure per-file import time before / after with `--reporter=verbose`. |
| T2 | **The hook picks too many tests for central modules.** The selection rule is "tests importing the staged module or a direct importer", and `lib/api.ts` is imported by almost everything (about 59 files, 394 tests in the 18L commit, about 90 s). Each bundle-dialog tweak in 18K / 18L cost one such run. | commits `7ebb8fb`, `53cb780`, `e0a86fb` | After the `api.ts` split, a change to the trade API only selects trade tests. Until then: when only `lib/api.ts` **types** changed, `tsc` is the real check; add a hook rule "type-only change in `lib/api*` -> run `tsc` and the tests of files that use the changed export names (grep), not every importer". |
| T3 | **Page tests mount whole pages on a mocked `fetch`.** `Collection.*` 25 s for 9 files; several `findBy*` waits are really debounce waits (the bundle dialogs debounce the preview 250 ms, `Filters` search 300 ms). | per-file table above | `useDebounced(ms)` reads a test override (`window.__MOC_DEBOUNCE_MS__ = 0` in `src/test/setup.ts`) so tests do not wait; keep one test that proves the debounce still works. Share `renderPage` + a default `mockApi` for the always-needed routes (`/api/collection/summary`, `/api/dashboard/history`, `/api/admin/jobs`) in `src/test/utils.tsx` (the same three routes are mocked by hand in at least 9 files). |
| T4 | **`Scan.test.tsx` and `CardWishlist.test.tsx` have real waits** (5.1 s and 2.4 s single tests). | per-test durations | Look for real timers (`setTimeout`, polling intervals of 2-4 s in the scan components) and use fake timers there; assertions unchanged. |
| T5 | **A suite run costs the same as the work it protects.** The two-level rule (hook = related tests, full run once at the end) is right; the remaining waste is running the same tests by hand and again in the hook. | this session: tsc + 12 tests run by hand, then 85 in the hook, for the same change | The implementation prompt says: trust the hook for the final check of each commit, run by hand only the first red-green loop of a new test file. |
| T6 | **Backend is fine** (68 s, no flaky test in this session); the hook's backend part is index-snapshot based and skips green content (Step 17D). | runs of 2026-12-07 | No change. |

Targets for 19G: FE `all` wall time at most 45 s with 2 workers, the 18L-style hook run (types-only `api.ts` change) at most 40 s, no test over 3 s, zero timeouts over 3 consecutive runs, assertions unchanged.


## 8. Acceptance (whole step)

- The top bar has **at most 5 sections plus the utility group**; a user can answer "where are my sold items / purchases / the Vinted queue / the daily update / my places" in one click from the bar.
- Every legacy URL redirects to its new place with query and hash kept (tested).
- `Trade` shows spent, received, net cash, realised profit and owned-at-cost for all time and for a period, a month chart, and the Sold and Bought lists with filters; totals add up (tested on fixtures and checked once on the real stack with read-only calls).
- Settings no longer contains Sales, Sold history or the Vinted queue; nothing else changed in Settings.
- No behaviour change: all existing FE and BE tests pass with **unchanged assertions** (only imports / routes in test setup may change; list every touched test in the summary).
- One `parseEuros` in the code base (`grep "const cents"` finds none); no hand-written `invalidateQueries` list in dialogs; one `FetchProgress` renderer.
- Initial JS chunk smaller than today (report before / after); polling reduced as in P2; `scripts/test.sh all` and `fe all` green; no new raw colours, no native selects, no float money.

## 9. Work plan (build in this order, tests first, small commits, trunk-based on `main`)

Every item: write or update the tests first, make them pass, run only the affected tests (`scripts/test.sh <files>`, `scripts/test.sh fe <files>`), one conventional commit per item. Do not edit assertions of existing tests to make them pass; if a test must change because a route moved, change only the route / import and say so in the commit body.

- **19A Foundations (no UI change).** `lib/money.ts` (+ tests: comma, dot, empty -> null, negative -> null, rounding, huge), replace the 12 local `cents` helpers (one commit per 3-4 files, tests of those files stay green), `<MoneyInput>`; `lib/queryKeys.ts` + `lib/invalidate.ts` and switch the dialogs / actions to the named groups (tests: after a single sale the exits and sales queries are invalidated); `hooks/useSelection.ts` (+ tests) used by Collection, Wishlist, DeckCards first.
- **19B Navigation shell.** `app/nav/sections.ts` (table), `AppShell`, `PageHeader`, section bar + secondary tabs, responsive collapse, bell, redirects for every legacy URL (table in 3.3, tests assert each), nav tests generated from the table (every path renders, active state, hidden items follow `decks` / `deck_cards`). The old routes still render until 19C; the new routes initially point to the same page components.
- **19C Move pages into sections.** `git mv` pages into `pages/collection|decks|catalog|overview`; `Collection` kinds share one `CollectionPage`; split `Collection.tsx` (`components/stack/`: `StackDrawer`, `CostSection`, `UnitPrice`, `StackSection`); landing = Overview (D1); header search box (D2); breadcrumbs / `PageHeader` on every page. Tests: all existing `Collection.*`, `Wishlist`, `DeckCards`, `Dashboard`, `Sets`, `Search` tests green with only route / import changes.
- **19D Trade.** Backend first: `services/trade/purchases.py`, `api/trade.py`, tests of 5.3; then FE `pages/trade/*` (Overview, Sold, Bought, Listings, Queue), `lib/api` trade calls, remove the three sections from `DataTab` (their code moves, not rewritten), redirects from `/settings?tab=data` hashes, tests with `mockApi` (KPIs from the server, filters send the right params, bundles grouped, empty states, no-cost warning). Real-stack check with read-only GETs only.
- **19E Utility area.** `AddMenu`, `JobsPill` (reads the shared `useJobs`), alerts bell; tests (menu items open the existing dialogs / pages, pill shows a running job, bell badge).
- **19F Shared components.** `useBundlePreview` + `BundleTable` + `BundleResult` (BundleSale / BundlePurchase keep their tests green), `BulkBar`, `useListState` (Collection, Wishlist, DeckCards), merge `OwnershipPick` / `OwnershipSwitch`, `InlineAction` where it removes code, optional `api.ts` split. Measure lines removed.
- **19G Performance.** Route-level `lazy` + `Suspense` (loading skeleton from the UI kit), `useJobs` adaptive polling + pause when hidden, publish-queue / fetcher polling limits; `vite build` size before / after; test speed items of 7.2. Test speed (T1-T5): debounce test override in `src/test/setup.ts`, shared default `mockApi` routes in `src/test/utils.tsx`, fake timers in `Scan` / `CardWishlist` tests, the hook rule for type-only `lib/api*` changes. Tests: lazy pages still render in tests (wrap with `Suspense` in `renderPage`), the poll interval function returns the expected values, the debounce override does not change the production delay.
- **19H Docs, full runs, push.** Docs of section 11; `scripts/test.sh all` and `scripts/test.sh fe all` once each; commit; `git push origin main` (authorised by the prompt); `docker compose restart app`; summary.
- Not in this step (user decisions D4, D5): purchase ledger (5.4), keyboard shortcuts. Serving the built app instead of Vite dev stays the Step 17J decision.

## 10. Prompt for the implementation session

Paste this into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/ux-navigation-and-refactor.md completely (request, analysis N1-N9, proposed sitemap and route table, decisions D1-D7 with defaults, purchases spec, component duplications C1-C11, performance and test findings, acceptance, work plan 19A-19H). The decisions D1-D7 are answered (all defaults of section 4.4). Implement 19A to 19H exactly as written, trunk-based on main, in that order, one small conventional commit per item (or per 3-4 files for the cents replacement), tests first. NO functionality may change: every existing FE and BE test must pass with unchanged assertions (only routes / imports in test setup may change; list each such test in your summary). Every legacy URL must redirect to its new place keeping query and hash, and a test must assert it. Run only the affected tests while working (scripts/test.sh <files>, scripts/test.sh fe <files>), wrap long runs in `timeout`, run one test command at a time (the pre-commit hook already runs the related FE tests: do not run the same tests again by hand before each commit), never `docker compose down -v`, never read or print .env, never change my real collection data (use fixtures; for the real-stack check use read-only GETs only, and run scripts/backup.sh before anything that writes). Money = integer cents, missing = None never 0, UI kit and theme tokens only (no raw colours, no native selects). Purchases are derived from stacks + exits + bundle records (section 5); do not add the ledger. After 19G measure: vite build size before / after, polling requests per minute on the Overview page before / after, and the slowest test files before / after (section 7.2 has the baseline), and write the numbers into the doc. After the last item: run `scripts/test.sh all` and `scripts/test.sh fe all` once each, update every doc in section 11, commit, `git push origin main` (I authorise this push; it deploys), restart the app container (`docker compose restart app`) and finish with a summary: what changed per item, where I find things now (old place -> new place), the new Trade pages and what they show, deviations from the doc and why, measured performance before / after, anything not done, and what I must do by hand.
```

## 11. Docs to update when built

`docs/ux-navigation-and-refactor.md` (status, what was built, deviations, measured numbers), `docs/README.md` (new navigation: where each thing is, Trade pages, how to read the comparison), `docs/architecture.md` (FE structure `app/`, `hooks/`, `components/stack|bundle`, `lib/money|queryKeys|invalidate`, routes, `/api/trade`, `services/trade/purchases.py`), `docs/decisions.md` ("Navigation and Trade", D1-D7 outcomes, why purchases are derived), `docs/roadmap.md` (Step 19 ticks, priority row, progress log), `docs/performance-and-test-stability.md` and `docs/test-speed.md` (new measurements), `docs/vinted-sell-flow.md` (new locations of the queue, sold list), `docs/bundles.md` (history now under Trade > Sold), `CLAUDE.md` (doc list, layout section: `web/src/app`, `hooks`, `components/stack`, `components/bundle`, new route map).

## 12. What was built, deviations, measurements (2026-12-07)

**Status: built except the items under "Not done".** Decisions D1-D7 = defaults.

### Built
| Item | Result | Commit |
|---|---|---|
| 19A | `lib/money.ts` (`parseEuros`, `centsToInput`) replaces the 12 local helpers; `lib/queryKeys.ts` + `lib/invalidate.ts` named groups used by the stack / listing / wishlist / job dialogs; `hooks/useSelection` used by Collection, Wishlist, DeckCards | 65afff6, 49eb523 |
| 19B | `app/sections.ts` (one table), `AppShell` (5 sections + tab row, bell with unread badge, header search box, hamburger under 900 px), 11 legacy redirects keeping query and hash (tested one by one), Settings > Data hash redirects | 83f5ec5 |
| 19C (routes) | New routes `/collection/*`, `/decks/cards`, `/catalog(/sets)`; Overview is the landing page; Search reads `?q=` set from the header | 83f5ec5 |
| 19D | `services/trade/purchases.py`, `api/trade.py` (9 tests), pages Trade Overview / Sold / Bought / Listings / Queue (5 tests); Sales, Sold history and the Vinted queue left Settings > Data | ff79131, 5edd2c5 |
| 19E | `AddMenu` (links to where each add dialog lives), `JobsPill` (only while a job runs), bell | 63eeb29 |
| 19G | `React.lazy` routes, `useJobs` adaptive poll, fetcher 15 s, background polling paused, debounce test override | 63eeb29, 1320609 |

### Not done (deviations, and why; **continued in Step 20, `docs/ux-followup.md`; Step 20 built 2026-12-07: the page-folder move, `Collection.tsx` split, shared components, `api.ts` split, Sold filters, breadcrumbs and real Add dialogs below are now DONE**)
- **`git mv` of page files into `pages/collection|decks|catalog|overview` and the split of `Collection.tsx` into `components/stack/`**: routes moved, files did not. A 355-line page with 9 test files and no behaviour gain; risk without benefit for this step. Next step if wanted.
- **19F shared components** (`useBundlePreview`/`BundleTable`/`BundleResult`, `BulkBar`, `useListState`, `OwnershipPick`/`Switch` merge, `InlineAction`, `api.ts` split, typed `CollectionRow`) and `<MoneyInput>`, `useJob`, `PageHeader` / breadcrumbs: not built.
- **Sold list filters + pagination**: Sold keeps the existing list (30 rows); Bought has the filters and paging.
- **Hook rule for type-only `lib/api*` changes (T2)**, fake timers in `Scan` / `CardWishlist` (T4), shared default `mockApi` routes (T3 part): not done. A commit touching `lib/api.ts` still runs about 420 tests (73 s).
- Remaining hand-written `invalidateQueries` lists (jobs + one domain key in settings tabs, scan, alerts) were left; the stack, listing, wishlist and job groups are used where the lists overlapped.
- `test_trade_report.py` merged into `tests/trade/test_trade_purchases.py` (same cases).
- Test setup changes (routes / imports only): `lib/game.test.tsx` opens `/collection/singles` and `/decks` so the tab links are visible; `pages/settings/DataTab.bundles.test.tsx` renders `pages/trade/Sold` (the sections moved).
- Behaviour notes of 19A: invalid money input is now `null` instead of `NaN` (same JSON on the wire); comma and dot work in more forms.

### Measured
| | Before | After |
|---|---|---|
| Initial JS chunk (`vite build`) | 1,164,950 B | 374,000 B (recharts 368,820 B and every page load on demand) |
| Polls on Overview, idle (code count, requests / min) | jobs 12 + fetcher 12 + alerts 1 = 25 | jobs 2 + fetcher 4 + alerts 1 = 7 (jobs 30 / min while a job runs) |
| FE `all` | 74 files, 437 tests, wall ~55-60 s | 83 files, 484 tests, 84 s on a loaded VM (target 45 s **not met**); bundle dialog tests 11 s -> 6 s with the debounce override |
| BE `all` | 1534 tests, 68 s | 1543 tests, 38 s |
| Hook, commit touching `lib/api.ts` | 394 tests | 424 tests, 73 s (unchanged) |
| Real stack (read only) | | `/api/trade/report` and `/purchases` 10 ms; `spent = owned_at_cost + exits_cost` holds (spent 595.00, owned at cost 240.00, received 12.00, 121 free cards, 0 stacks without cost) |
