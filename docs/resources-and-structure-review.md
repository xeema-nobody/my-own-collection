# Resources, DB writes and code structure review (roadmap Step 24)

**Status:** built 2026-12-14 (all of it except 24K e2e and 24L built web app, skipped by decision, see sections 6 and 8); results in section 5, deviations in section 8. Builds on `performance-and-test-stability.md` (Step 17: memory limits, test lock, worker count) and `ux-followup.md` (Step 20: FE split). Nothing here changes behaviour the user sees; it is resource tuning plus structure refactors.
**Rules that apply:** trunk-based on `main`, small verified commits, tests first for behaviour changes, run only the affected tests (`scripts/test.sh`), `timeout` on long runs, **never `docker compose down -v`, never delete or reset `moc-mongo` / the `owncollection` database** (user rule 2026-12-14), never read `.env`. Run `scripts/backup.sh` before any step that restarts `moc-mongo`.

## 1. Situation (measured 2026-12-14)

### 1.1 What runs (VM: 8 CPUs, 3.8 GB RAM, shared with another project)

| Container | CPU (idle samples) | RAM / limit | Notes |
|---|---|---|---|
| `moc-mongo` | 1-5 % | 141 MB / 768 MB | the real DB (volume `moc_mongo_data`, up 3 days). Block I/O 1.3 GB read / 1.7 GB written, net out 1.9 GB |
| `moc-mongo-test` | 1-2 % idle, **60-80 % spikes** | 125 MB / 768 MB | throwaway test DB (RAM storage). Up 23 h because `scripts/test.sh` starts it and never stops it |
| `moc-app` | 0.5-3.5 % | 85 MB / 512 MB | FastAPI, 3 h of logs show only health checks + UI polling |
| `moc-web` | 0 % | 20 MB / 1 GB | Vite dev server; 1.3 GB read / 459 MB written over its life (`npm install` + watchers) |
| `moc-lan` | 0 % | 19 MB | Caddy phone gate, opt-in profile |
| `mmr-app`, `mmr-web`, `mmr-mongo` | 4-5 % | 277 + 172 MB | **another project** (make-me-rich) in the same VM; not ours, but it competes for the same 3.8 GB |

Total of ours at idle: about 390 MB RAM. The "a lot of resources" feeling in Docker Desktop comes mostly from the spikes (test runs, daily price jobs) and from the other project, not from steady load.

### 1.2 Why Mongo writes a lot

Measured on `moc-mongo` (uptime 3 days): 13 093 updates, 29 inserts, 34 deletes, 17 759 queries, 113 582 commands. That is about 3 updates per minute on average: **application writes are small**. Where the disk traffic comes from:

1. **Health checks (biggest steady source).** Both mongos run `mongosh --eval ping` as health check, `moc-mongo` every 10 s, `moc-mongo-test` every 5 s. Each probe starts a Node.js `mongosh` process (about 100 MB, 0.3-0.5 s of CPU), opens and closes a connection, and mongod logs it: **629 log lines in 5 minutes (464 NETWORK + 137 ACCESS "Connection not authenticating")**. Those lines are written to the Docker log file and are the visible spam in the screenshot. This also explains the `Block I/O` growth.
2. **Daily price jobs.** `price_fetch` ran 190 times (each run upserts scraped sales and price points). Collection write counters since start: `sales` 7 458, `prices` 3 788, `jobs` 399, `cards` 181, `fetch_log` 179. `sales` is re-upserted with `bulk_write` (`services/pricing/sales.py`), including rows that did not change, and the `jobs` collection grows without limit (190 + 39 other job rows, never pruned).
3. **WiredTiger journal and checkpoints** (every 60 s a checkpoint, `WTCHKPT` lines): normal for any mongod, small.
4. **Test suite on the throwaway DB** (not on the real one): `moc-mongo-test` counted 102 523 deletes, 25 430 updates, 9 249 inserts in 23 h: the fixtures clear collections per test. Harmless for the disk (it is a RAM disk) but it is the 60-80 % CPU spike you saw when a run was active.
5. **Leak found: test databases inside the real mongo.** `moc-mongo` contains `moc_test_gw2_9fa9ded5` (0.4 MB) and `moc_test_gw6_3a15708a` (0.27 MB) next to `owncollection` (113 MB) and `owncollection_demo`. A past run used `MOC_TEST_MONGO=shared`, or an old runner pointed at the real mongo, and left them. Small, but they must not be there. They are **not** touched by this plan until the implementer lists them and the user confirms (step 24C).

What does **not** cause writes: the UI. Polling (12 `refetchInterval` hooks) stops when the tab is in the background and the heavy ones only run while a job is running; the app log shows about 75 health requests per 30 min and a few UI GETs per minute.

### 1.3 Should the test mongo be off?

**Yes, off by default.** It only matters while tests run. Today `scripts/test.sh` starts it on demand and leaves it up forever (`stop` is manual), costing a 25-30 % share of the RAM budget during normal work plus a 5 s health probe. Decision D1: the runner stops it when the run ends, unless `MOC_TEST_KEEP=1`. Cost: about 5 s extra at the start of the next run (measure it, 24B). The real `moc-mongo` is never stopped, restarted or reset by any test or script in this plan.

### 1.4 Code structure and architecture today

Backend `app/` (21 800 lines, 80 service files, 25 routers):

| Layer | State | Problem |
|---|---|---|
| `api/` routers | `cards.py` 233 lines with 19 direct `db.` calls, `collection.py` 7, `admin.py` 1. **24 of 25 routers import the db** | CLAUDE.md says routers thin -> services -> providers/db; reality: query logic lives in routers (`cards.py` search / detail / sales) |
| `services/` | **80 files in one flat folder**, domains mixed: collection, decks (Pokémon + MTG), grading, pricing, trade, scan, catalog | hard to see what belongs together; `deck_*` (9 files), `mtg_*` (5), `catalog_*` (6) are domains without a folder |
| big files | `deck_proposals.py` **1 051**, `db/models.py` **766** (all request models, 13 classes + validators), `scan.py` 677, `deck_trainers.py` 577, `bundles.py` 498, `collection.py` 446, `publish_queue.py` 420 | several responsibilities per file (deck_proposals: card pool, scoring, plan selection, build loop, notes) |
| shared helpers | `_oid` defined 6 times (`places`, `openings`, `photos`, `ledger`, `publish_queue`, ...), `datetime.now(timezone.utc)` written **130 times**, 61 raw `ObjectId(` uses, `_cents` / `now` copies in providers | no `app/core/` (ids, time, money) module; each file re-invents it |
| providers | clean (only place that calls httpx) | none |
| tooling | `ruff` configured in `pyproject.toml` (line length 100) but **not run by the hook or `scripts/test.sh`**; no type check; no size guard | style drifts silently |

Frontend `web/src` (17 500 lines incl. tests, 98 test files):

| Area | State | Problem |
|---|---|---|
| pages | in folders per section (Step 19-20), all files < 310 lines, lazy routes in `App.tsx`, 1.5 MB build | good; keep |
| API client | `lib/api.ts` re-exports `lib/api/<domain>.ts` | 3 files still call `fetch(` directly outside it (`QueryState.tsx`, `lib/scan.ts`, `pages/settings/JaSets.tsx`) |
| polling | 12 `refetchInterval` hooks; the publish queue is polled by 3 components with 3 query keys at 5 s | merge into one shared hook; no change to behaviour |
| tooling | `tsc` + vitest only; **no ESLint**; no `exhaustive-deps` check | |

Tests: 136 backend test files, flat folder (`tests/`), no mirror of the package layout; 98 FE test files beside the code. **No end-to-end tests** (no browser, no test that boots the real compose stack). Backend integration tests run against a real MongoDB (good), the suite takes about 70 s (`all`).

Deploy: there is **no CI and no deploy pipeline** in the repo (no `.github/`). "Push so it gets deployed" only publishes to `origin` (`git@github.com:xeema-nobody/my-own-collection.git`); the local stack keeps running from the working tree (`app` is bind-mounted, restart needed). If a deploy target exists outside the repo, the user has to tell us (see section 6).

## 2. Decisions (defaults; the user can overrule before the build)

- **D1:** test mongo is stopped when a run ends (`MOC_TEST_KEEP=1` keeps it). Real mongo untouched.
- **D2:** health checks stop starting `mongosh`: use a TCP probe plus a lighter interval (30 s). Mongod connection-log noise is reduced with `--setParameter` log settings / Docker `logging` limits; the implementer picks what measurably works.
- **D3:** write reduction only where the data is unchanged (skip no-op upserts, prune old `jobs`); no change to what is stored or shown.
- **D4:** refactors are **behaviour-preserving** and mechanical: `git mv` + import rewrite, public names re-exported from the old module for one commit, then removed. Existing tests must pass **unchanged** (only imports in tests may change). Each domain = one commit.
- **D5:** layering rule is enforced by a test (an import-graph test: `api/*` must not import `app.db.mongo` except through `Depends`; see 24F), not by convention only.
- **D6:** e2e: no always-on browser suite (RAM). A small Playwright smoke project under a compose profile `e2e`, run on demand (`scripts/test.sh e2e`), never in the hook. Optional, needs the user's OK (24K).
- **D7:** serving the built web app instead of the Vite dev server (saves about 100 MB and the `npm install` on start) stays **not built by default** (same reason as Step 17 D4: it changes how the app is opened). Listed as 24L, optional.
- Rejected: mongomock for the suite, a second prod-like mongo, lowering `wiredTigerCacheSizeGB` further (0.5 GB is already measured as enough), splitting into microservices.

## 3. Work plan (build in this order, tests first when behaviour changes, one small commit each)

Measure the baseline first (section 4) and write it in "Results" (section 5).

### 24A Cheaper health checks and quieter logs (1.2 #1)
- `docker-compose.yml`: replace `mongosh --eval ping` health checks of `mongo` and `mongo-test` with a TCP probe (`bash -c ':> /dev/tcp/127.0.0.1/27017'`; if the image lacks bash use `mongosh` with `interval: 30s`), `interval: 30s` for `mongo` (keep `start_period`), `5s` only for `mongo-test` during start (`start_period`) then 15 s.
- Add `logging: { driver: json-file, options: { max-size: "10m", max-file: "3" } }` to every service of this project (caps the Docker log files).
- Quiet mongod connection logs: try `--setParameter logComponentVerbosity='{network:{verbosity:-1}}'` or `systemLog.quiet`; keep the change only if the NETWORK / ACCESS lines per 5 min drop (target < 30).
- **Before restarting `moc-mongo`: `scripts/backup.sh`.** Restart with `docker compose up -d mongo` (never `down -v`); verify `/health/ready` and document counts of `cards`, `collection_items`, `sales` before / after (must match).
- Accept: log lines per 5 min and idle CPU of `moc-mongo` before / after in Results; `app` stays `healthy`; the app waits for mongo healthy on cold start.

### 24B Test mongo off when not testing (1.3)
- `scripts/test.sh`: after any backend mode (`all`, `full`, files, `staged`) except when `MOC_TEST_KEEP=1`, run `docker compose --profile test rm -sf mongo-test` in the existing exit trap (after the lock logic, not before the tests finish; staged hook runs too). Keep `stop`.
- Measure the cold start cost (`up -d --wait mongo-test`) and the effect on a 3-file run; if > 8 s, keep it up for 10 minutes instead (a `sleep 600 && rm` detached watcher that checks for a newer run via the lock) and document the choice.
- `app-test` container is already `--rm`; confirm no leftover `moc-app-test` / `mongo-test` after a Ctrl-C and after `kill -9` of the runner (extend `tests/system/test_scripts_workers.py`-style shell self-test).
- Reduce the delete storm: check `tests/conftest.py` cleanup; if it runs `delete_many({})` on every collection per test, clear only collections written by the test file or drop the per-worker database once at the end of the module. Accept: same results, `all` not slower.
- Never point any test at `moc-mongo`: `tests/system/test_conftest_guard.py` already guards; extend it so `MOC_TEST_MONGO=shared` is refused unless the DB name starts with `moc_test_` and the run ends by dropping it.

### 24C Stray databases in the real mongo (1.2 #5)
- Read-only first: list `moc_test_*` databases in `moc-mongo` with sizes and show them to the user.
- After backup **and the user's OK**, drop **only** names matching `^moc_test_`. Never `owncollection`, never `owncollection_demo`, never `admin` / `config` / `local`.
- Fix the cause: the conftest teardown must drop its database in a `finally` (also when a worker dies), and `scripts/test.sh` refuses shared mode with more than 2 workers (already stated in CLAUDE.md; make it enforced).
- Accept: `listDatabases` of `moc-mongo` shows no `moc_test_*` after a shared-mode run (run it once with 1 file).

### 24D Fewer unchanged writes (1.2 #2)
- Measure first: `top` counters (`writeLock.count` per namespace) before and after one manual daily update; record in Results.
- `services/pricing/sales.py`: build `bulk_write` ops with `UpdateOne(filter, {"$setOnInsert": doc}, upsert=True)` for rows that cannot change after insert; for mutable fields use `$set` only when a hash of the row differs (store `row_hash`). Test: running the same import twice gives `modified_count == 0` the second time and identical data.
- Same check for `pricing._obs_op` price points (unique key already; only `$set` when `price` changed).
- `jobs` collection: TTL index on `finished_at` (90 days) in `db/mongo.py init_indexes`, keeps running rows; `test_indexes.py` updated. Do not prune `fetch_log` rows that the Reprice digest reads (check `services/trade/reprice.py` first).
- Accept: writes per daily update drop (number in Results), no change in `/api/collection` totals, `scripts/test.sh tests/pricing/test_import_refresh.py tests/system/test_jobs.py tests/system/test_indexes.py` green.

### 24E Shared core helpers (1.4 duplicates)
- New `app/core/` (or `app/util/`): `time.py` (`utcnow()`, tz-aware), `ids.py` (`to_oid(value, what=...)` raising the same `HTTPException` / `ValueError` types the 6 existing `_oid` copies raise today: check each, there are differences), `money.py` (`cents(v)`; only the provider copy and a service copy).
- Replace the 6 `_oid` copies and the 130 `datetime.now(timezone.utc)` with the helpers (mechanical, one commit per 15-20 files; use a codemod script in `temp/` or `scripts/`, not by hand). Keep `datetime.now(timezone.utc)` in `core/time.py` only.
- Tests: unit tests for the three helpers (bad id, None, already an ObjectId). The whole backend suite must stay green with no test edited except imports.

### 24F Routers thin, layers enforced (1.4)
- `api/cards.py` (19 `db.` calls) -> new `services/catalog/catalog_query.py` (`search_cards`, `card_detail`, `card_sales`, `add_manual_sale`); same for the 7 calls in `api/collection.py` and the one in `api/admin.py`. Routers keep: parse request, call one service function, map to response / HTTP errors.
- New test `tests/system/test_layering.py`: parses imports with `ast` and fails if a module in `app/api/` imports `app.db.mongo` directly (only `Depends(get_db)` from `app/api/deps.py` allowed), if `app/services/` imports `app.api`, if `app/providers/` imports `app.services`, and if anything except `providers/` imports `httpx`. Start with an explicit allow-list of the remaining offenders (target: empty after 24F).
- Accept: endpoint responses identical (existing API tests unchanged), layering test green.

### 24G Split the big files (1.4)
Behaviour-preserving; the old module becomes a package whose `__init__.py` re-exports the public names, then the callers are switched and the re-exports kept only if a test needs them.
- `services/decks/proposals.py` (1 051) -> package `services/decks/decks/proposals/`: `pool.py` (`Cards`, `fits`, `_castable`), `scoring.py` (`attack_score`, `_value`, `_rate`, `_print_key`), `plans.py` (`_theme_chains`, `_plans`, `_dual_plan`, `_select`), `build.py` (`_Build`, `_add_*`, `_fill_*`, `_repair`, `_build`), `notes.py` (`odds_note`, `repair_note`, `basic_energy_note`). Each file < 300 lines.
- `db/models.py` (766) -> package `db/models/` by domain (`collection.py`, `bundles.py`, `decks.py`, `scan.py`, `catalog.py`, `trade.py`); `models/__init__.py` re-exports everything so `from app.db.models import X` keeps working.
- `services/scan/scan.py` (677), `deck_trainers.py` (577), `bundles.py` (498), `collection.py` (446), `publish_queue.py` (420): split only where a file has two responsibilities (list in the commit message); stop at < 400 lines per file as the target, not a hard rule.
- Accept: `scripts/test.sh all` green and not slower; the size guard (24I) lists no file > 600 lines.

### 24H Services into domain packages (1.4)
Target layout (move with `git mv`, rewrite imports with a script, one domain per commit, run the domain's tests after each):

```
app/services/
  collection/   collection, collection_query, copies, owned, ownership, ownership_move, origins, ledger, portfolio, openings, reservation, placement, places, mystery, mystery_pick, sealed, wishlist, grade_upside, variants, price_matrix
  trade/        bundles, sale, sold, sales, purchases, exits, acquisition, publish_queue, listing_pack, reprice, pop_*, deck_sale
  decks/        decks, deck_*, playtest, presets, proposals/ (24G)
  mtg/          mtg_*
  catalog/      catalog_*, sets, search, matching, artmatch, ja_suggest, completion, others
  pricing/      pricing, price_fetch, fx, refresh, snapshots, valuation, valuation_cache, movers
  scan/         scan, slab, photos
  system/       jobs, alerts, daily_update, portability
```
(The implementer adjusts the exact membership after reading each file's imports; a file used by 3+ domains goes to `app/core/` or stays at the root of `services/`.) No behaviour change; tests keep their names but move into a mirror folder (24J).
- Accept: `ruff check` clean, `scripts/test.sh all` green, `docs/architecture.md` file map updated.

### 24I Tooling guards (1.4)
- Backend: run `ruff check` (+ `ruff format --check` on changed files only) in `.githooks/pre-commit` and `scripts/test.sh staged`; fix or `per-file-ignores` the existing findings in the same commit (measure the count first; if > 300 findings, enable the rule families `E,F,I,B,UP` only).
- `tests/system/test_file_size.py`: fail when a backend file > 600 lines or an FE page / component > 350 lines, with an allow-list that must shrink (start with what exists after 24G).
- FE: add ESLint (flat config, `typescript-eslint`, `react-hooks`, no style rules; Prettier not added) as `npm run lint`; hook runs it on staged FE files only. Keep the extra hook time < 10 s.

### 24J Tests layout
- Move backend tests into folders that mirror 24H (`tests/collection/`, `tests/trade/`, `tests/decks/`, `tests/mtg/`, `tests/catalog/`, `tests/pricing/`, `tests/scan/`, `tests/system/`); `conftest.py`, `fixtures/`, `private/` stay at the root. Update `tests/conftest.py` `SLOW_FILES`, `scripts/test.sh` file mapping (changed-file -> test file), `.githooks/pre-commit`, `test_hook_web_tests.py` paths.
- Add the missing layers cheaply: a contract smoke test `tests/test_api_smoke.py` that calls every GET route without path params against the ASGI app and the test DB and asserts `status < 500` (catches broken wiring after the moves in 24F-H).
- FE: keep tests beside the code; no change except import fixes.

### 24K E2E (optional, needs the user's OK, D6)
- `e2e/` with Playwright, compose profile `e2e` (own container with the browser, started only by `scripts/test.sh e2e`), runs against `app` + the `mongo-test` seeded from `tests/fixtures` (never the real data). 5 flows: add card to collection, open a stack drawer, sell flow, bundle buy, search. Runs about 60-90 s and about 600 MB RAM, so never together with `all` (the test lock already serializes).

### 24L Serve the built web app (optional, D7)
- Compose profile `prod-web`: `vite build` once, served by Caddy / nginx (20 MB) instead of the dev server. The dev server stays the default. Needs the user's decision; skip otherwise.

### 24M Front end small items
- Move the 3 direct `fetch(` calls (`QueryState.tsx`, `lib/scan.ts`, `pages/settings/JaSets.tsx`) into `lib/api/<domain>.ts`.
- One `usePublishQueue(scope)` hook replacing the three 5 s polls of the publish queue (`PublishQueue.tsx`, `ListingPackDrawer.tsx`, `SalePanel.tsx`) with a shared query key and `select`.
- Nothing else: pages are already small and in folders.

### 24N Docs
Update at the end: `docs/architecture.md` (new file map, layering rule, `app/core`), `docs/README.md` (test commands, `MOC_TEST_KEEP`), `docs/performance-and-test-stability.md` (pointer + new numbers), `docs/test-speed.md` (stop-on-exit), `docs/decisions.md` (D1-D7 as final), `docs/roadmap.md` (tick Step 24 items, numbers), `CLAUDE.md` (layout, commands, the layering rule and the size guard). Keep each file consistent with the code as built, with deviations listed in section 5.

## 4. Baseline to measure before changing anything (write into section 5)

`docker stats --no-stream` x5 over 2 min idle (CPU of `moc-mongo`, `moc-mongo-test`, `moc-app`); `docker logs --since 5m moc-mongo | wc -l` and the `"c":` split; mongo `top` writeLock counters per namespace before / after one "Run daily update"; `scripts/test.sh all` wall time and `scripts/test.sh tests/test_pricing.py tests/system/test_jobs.py tests/system/test_alerts.py` wall time (cold and warm mongo-test); `find app -name '*.py' | xargs wc -l | sort -rn | head -10`; count of `_oid` defs and `datetime.now(timezone.utc)`; `ruff check app | tail -1`.

## 5. Results (measured 2026-12-14)

| Metric | Before | After |
|---|---|---|
| `moc-mongo` log lines / 5 min | 621 (489 NETWORK, 144 ACCESS) | **5** (all WTCHKPT checkpoints) |
| `moc-mongo` idle CPU | 1-5 % (`mongosh` every 10 s) | 0.6-2 % (0.64-0.87 % typical) |
| `moc-mongo-test` running when idle | yes (23 h) | no: removed 10 min after the last run (cold start +8 s on the first run after a pause: 3-file run 3.6 s warm, 11.8 s cold) |
| writes per daily update | not measurable offline | re-fetch of unchanged `sales` / `prices` rows: 0 modified rows (`tests/pricing/test_unchanged_writes.py`); before, every row was rewritten by `fetched_at` (7 458 `sales` + 3 788 `prices` writes in 3 days). Not measured against the live sites |
| `jobs` rows | 229 and growing | 229, TTL index `jobs_finished_ttl` (90 days) live on the real DB since the app restart |
| stray `moc_test_*` DBs in `moc-mongo` | 2 | 0 (dropped with the user's OK; a shared-mode run with `test_jobs.py` leaves none) |
| largest backend file | 1 051 lines (`deck_proposals.py`) | 577 (`decks/deck_trainers.py`); `deck_proposals` = 10 files <= 224 lines, `db/models` = 10 files <= 199 lines |
| routers querying a collection / importing `app.db.mongo` | 24 of 25 imported the db (`cards.py` 19 calls, `collection.py` 7, `dashboard.py` 1, `admin.py` 3) | 0 / 0 (`tests/system/test_layering.py`, allow-lists empty) |
| `_oid` copies / `datetime.now(timezone.utc)` | 6 (11 id parsers with `oid`, `_id`) / 130 | 0 copies (`app/core/ids.py`) / 1 (`app/core/time.py`) |
| ruff in hook | no (268 findings in `app/` under the default rules) | yes: pyflakes + syntax + import order on staged files, 0 findings in `app/` and `tests/`; ESLint in the hook too (0 errors, 5 `exhaustive-deps` warnings) |
| `all` wall time | 68 s (1 678 passed) | 63-72 s (1 786 passed: +108 tests = API smoke 80, retention, layering, size, core, test mongo, unchanged writes) |
| FE `all` | not re-measured before | 98 files / 564 tests, 105 s |
| `moc-mongo` / `moc-mongo-test` / `moc-app` / `moc-web` idle RAM | 169 / 169 / 129 / n.m. MB | 226 (cache warmed after the restart) / 0 (not running) / 136 / 33 MB |

## 6. Open questions for the user (defaults in bold)

1. E2E browser suite (24K): **skip for now** (user: plan it as a later step after the roadmap items already planned).
2. Built web app instead of Vite (24L): user said yes only if it improves performance; measured `moc-web` idle 33 MB / 0 % CPU, a static server would save about 13 MB: **not built**.
3. Deploy target: **none** (user: local use only). No CI or deploy exists in the repo; `git push origin main` only publishes.
4. Dropping the 2 stray `moc_test_*` databases (24C): **yes**, only those names, never the volume data. Done after `scripts/backup.sh`.
5. (asked by the user while answering) backups: they existed (daily 05:30, newest 14). Changed to the newest archive of each of the last 5 days + each of the last 5 completed weeks.

## 7. Implementation prompt (paste into a fresh session)

```
Implement Step 24 of this repo (my-own-collection): read CLAUDE.md, then docs/resources-and-structure-review.md (the spec: situation, decisions D1-D7, work plan 24A-24N, baseline, results table) and docs/performance-and-test-stability.md for context.

Rules: work directly on main in small verified commits (conventional messages), no branches. Never run `docker compose down -v`, never delete, drop, reset or restart-without-backup the real mongo (`moc-mongo`, database `owncollection`, also `owncollection_demo`); run scripts/backup.sh before restarting it. Never read .env. Run only the affected tests while working (scripts/test.sh, wrapped in `timeout`, one run at a time); the whole suite (`scripts/test.sh all`) and `scripts/test.sh fe all` once before the final report. Refactors are behaviour-preserving: existing tests must pass unchanged except imports.

Order: measure the baseline (section 4) and fill the "Before" column first. Then 24A, 24B, 24C (list the stray moc_test_* databases and ask me before dropping them), 24D, 24E, 24F, 24G, 24H, 24I, 24J, 24M. Skip 24K and 24L unless I say yes (section 6). Tests first when behaviour changes. After each step run its affected tests and commit.

At the end: fill the Results table and the deviations in section 5, update every doc listed in 24N (architecture, README, performance-and-test-stability, test-speed, decisions, roadmap, CLAUDE.md) so they match the code as built, run `scripts/test.sh all` and `scripts/test.sh fe all`, commit, then `git push origin main` (I ask for the push here; there is no CI/deploy in the repo, say so if you find none). Finish with a summary: what changed per step, before / after numbers, deviations, anything left undone and why.
```

## 8. Deviations from the plan (as built)

- **24A** `--quiet` alone removed the connection lines, so no `logComponentVerbosity` tuning; `start_interval` (Docker 25+) gives 2-3 s probes while starting, 30 s after. The app waits for mongo healthy as before.
- **24B** the test mongo is not stopped at the end of the run but 10 minutes later by a detached reaper (cold start 8.2 s is above the plan's 8 s threshold). Runs with `MOC_TEST_NOLOCK=1` never remove it. The `db` fixture skips the second `clear()`; the extension of `test_conftest_guard` was not needed: `_assert_test_db` already refuses non-`moc_test_` names and shared mode with more than 2 workers is now refused by `scripts/test.sh`.
- **24C** the leak could not be reproduced after the fixes (shared-mode run leaves no database); a worker killed with `kill -9` can still leave a `moc_test_*` database in the throwaway mongo, which is removed with the container.
- **24D** TTL on `jobs.finished_at` instead of a prune of old rows: running rows have no `finished_at`, so they are never touched. `last_success` of a job type that did not finish for 90 days now reads "never". `sales.fetched_at` / `prices.fetched_at` now mean first fetched (nothing reads them). The live write count of a daily update was not measured (needs the live sites); the unit tests prove 0 modified rows for unchanged data.
- **24E** only one `_cents` copy existed (provider); `app/core/money.cents` keeps its "0 / None = missing" rule. `to_oid(value, error_factory)` / `parse_oid` replace 11 parsers (5 `_oid`, 5 `oid`, `_id`); `ObjectId(None)` used to mint a fresh id, now `None` is invalid (same 404 result). The codemod was a one-off and is not kept.
- **24F** the "24 of 25 routers import the db" in section 1 counted `app.db.models`; routers never imported `app.db.mongo`. The layering test therefore checks `db.<collection>.<op>` calls in routers instead, plus the three import rules. Fixing it also moved `clean` (card doc for the API) to `catalog/catalog_query.py` (services/scan imported it from `api/deps`), and `variants` to `app/core/variants.py` (providers imported it from services). `PATCH /api/collection/{id}` moved wholesale to `collection/collection_edit.py` (still raises `HTTPException`, like the other services).
- **24G** `deck_proposals.py` became `decks/proposals/` (10 files; the entry module is `entry.py` because a `propose.py` module would be shadowed by the `propose` function re-exported from the package). `db/models` got an extra `types.py` for the shared Literal aliases (cycle breaker). `scan.py` split into `scan.py` + `scan_sessions.py`. `deck_trainers.py` (577), `bundles.py` (497), `collection.py`, `publish_queue.py` are under the 600-line guard and have one responsibility each: not split. Tests changed beyond imports: 4 `monkeypatch.setattr` calls now target the module that reads the constant (`deck_proposals.build.BOUNDS` / `SHORT_P_MAX` / `REPAIR_*`, `deck_pokemon.DUAL_HARD`), and session helpers are called as `scan_sessions.*`.
- **24H** memberships adjusted after reading imports: `pop_*` -> `pricing/` (not `trade/`), `photos`, `presets`, `completion`, `others` -> `collection/`, `alerts` -> `system/`, `deck_sale` -> `trade/`, `mtg_*` keep their file names, `deck_proposals` -> `decks/proposals/`; the JSON rule files moved with their modules and two `Path(__file__)` roots got one level deeper (`ja_suggest`, `mystery`). No re-export shims were kept: every import was rewritten by a one-off codemod (`from app.services import x` -> `from app.services.<pkg> import x`).
- **24I** `ruff format` is not used (the code base is dense by design; it would reformat everything); the rule set is F, E4, E7, E9, I (E741 / E731 ignored, F841 / E402 / E702 ignored in `tests/`), not E, F, I, B, UP. Ruff runs from the host through `uv` (it is not in the test image), in the hook on the staged python files and as `scripts/test.sh lint`, not inside `scripts/test.sh staged`. ESLint: typescript-eslint recommended minus `no-explicit-any`, `react-hooks/rules-of-hooks` as error, `exhaustive-deps` as warning (5 left), run on staged web files only.
- **24J** `conftest.py`, `fixtures/`, `private/` and `mtg_fx.py` stay at the root of `tests/`; the smoke test reads the routes from the OpenAPI document because FastAPI keeps included routers as `_IncludedRouter` objects (80 routes, all < 500). FE tests untouched.
- **24M** the three direct `fetch(` calls named in the plan did not exist (the grep matched `refetch(`); the only direct `fetch` is inside `lib/api/`. `usePublishQueue(scope)` keeps one server-side filter per scope instead of one shared list because the server caps a list at 200 oldest-first rows; it is the single place that sets the 5 s poll.
- **Extra (user request):** backup retention 5 daily + 5 weekly (`scripts/moc-retention.py`, `docs/backup.md`); the launchd job was re-installed with the new env. Old archives beyond the rule are pruned by the next backup run (05:30), not by hand.
- **Not done:** 24K e2e (user: later step), 24L built web app (no gain, see section 6).
