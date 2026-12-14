# Performance and test stability (roadmap Step 17)

**Status:** built 2026-12-06 (17A-17I; 17J not built, needs a user decision). User feedback: "tests take a lot of time and fail often; CPU and memory are quite high". Builds on `docs/test-speed.md` (Step 12), which fixed test *time*; this step fixes test *flakiness*, the RAM pressure behind it, and one real app hot spot.
**Rules that apply:** trunk-based on `main` (CLAUDE.md), tests first for behaviour changes, run only affected tests while working, `timeout` on long runs, never `docker compose down -v`, never read `.env`.

## 1. Analysis (measured 2026-12-06)

Environment: one Docker VM, **8 CPUs, 3.8 GB RAM**, shared with another project (`mmr-app`, `mmr-web`, `mmr-mongo`).

| # | Finding | Evidence | Consequence |
|---|---|---|---|
| F1 | **RAM is the bottleneck, not CPU.** | `docker stats`: `mmr-app` 468 MB, `mmr-web` 392 MB, `moc-mongo` 268 MB, `moc-mongo-test` 276 MB, `moc-app` 145 MB, `moc-web` 114 MB, `mmr-mongo` 140 MB (+31 % CPU, 35 GB block I/O): about 1.8 GB idle of 3.8 GB. A backend `all` run adds 4 pytest workers (Python + app import each) and an FE run adds 3 vitest workers with jsdom (300-500 MB each). | Swap / memory pressure: slow runs, timeouts, earlier mongo restarts. Raising worker counts cannot help; it must adapt to free RAM. |
| F2 | **FE tests time out under load, pass alone.** | 2026-12-06: a 9-file FE run failed 2 tests (5 s timeout), a rerun failed 3 *different* tests, the same 3 files alone passed 27/27 in 9.7 s. The pre-commit hook then ran 83 FE tests (46 s) on top. `Collection.*.test.tsx` mount the whole page with a mocked `fetch`. | Failures depend on machine load, not on the code. The 5 s default `testTimeout` is too tight for the page-level tests on this VM. |
| F3 | **Overlapping runs.** | Manual `scripts/test.sh fe` then the hook's `tsc` + `vitest` (13 s + 46 s) run back to back or concurrently; a backend run and an FE run can overlap. | Each extra concurrent suite multiplies F1 and F2. |
| F4 | **Per-run setup cost.** | `scripts/test.sh` runs `pip install pytest pytest-asyncio hypothesis pytest-timeout pytest-xdist` inside `docker compose run` on every backend run; the Dockerfile has no test stage. | Seconds of wasted time per run plus a network dependency (a pip index hiccup = a failed run). |
| F5 | **Hook repeats green work.** | `.githooks/pre-commit` always runs `tsc` + related vitest for staged web files, even if the same staged content was just verified green. | About 45 s per commit, extra load. |
| F6 | **Dev mongo has no cache cap, no container has a memory limit.** | `moc-mongo` has no `--wiredTigerCacheSizeGB` (default = about half of RAM minus 1 GB); `docker-compose.yml` has no `mem_limit` anywhere. | The dev stack can starve the test stack and the other project. |
| F7 | **The valuation cache is dropped too often.** | `valuation_cache.bump()` is called from 33 sites; `pricing.store_card_prices` / `store_scraped_points` bump once **per card**. Measured on the real data: first `/api/collection?size=50` 2.19 s (cold), second 0.54 s, third 0.08 s (warm). Rebuild is O(all stacks). | During a price fetch, refresh or the daily update, every page load triggers a full rebuild (CPU spikes, slow Singles page right after fetches). |
| F8 | **Startup / dev overhead.** | `moc-web` runs `npm install` on every start, then the Vite dev server (file watchers). | Constant 100+ MB and a slow start; fine for development, wasteful for daily use. |

## 2. Decisions

- **D1 (tests):** a test run must *adapt* to the machine (free RAM) and *never overlap* with another run. Timeouts are raised for the FE page tests only; assertions are not weakened.
- **D2 (app):** a user edit must show up immediately (hard invalidate). A *background price write* may be served from a cache at most `VALUATION_MIN_REBUILD_S` (default 20 s) old, so a job that writes 500 cards triggers about one rebuild per 20 s instead of one per read.
- **D3 (memory):** every compose service gets a `mem_limit`; the dev mongo gets a 0.5 GB cache cap. Limits are generous enough that normal use never hits them (values below come from the measurements; the implementer re-measures before committing).
- **D4 (not now):** serving the built web app instead of the Vite dev server for daily use (F8, second half) needs a user decision (it changes how the user opens the app); listed in 3.17J as optional, not built by default.
- Rejected: mongomock for the backend suite (less faithful, many tests rely on real indexes / aggregation); raising the VM RAM (a user setting outside the repo, mention only); deleting the in-process valuation cache (it is the reason warm pages cost 80 ms).

## 3. Work plan (build in this order; each item = tests first when it changes behaviour, one small commit)

Measure the baseline first (section 4) and write it in the "Results" section of this file.

### 17A Test image stage (F4)
- `Dockerfile`: add a `test` target (`FROM <runtime stage>`; `pip install pytest pytest-asyncio hypothesis pytest-timeout pytest-xdist`). Keep the default (last) stage the runtime image so `docker compose up --build` is unchanged: use a named `runtime` stage and `target: runtime` in the `app` service, or order the stages so runtime is last.
- `docker-compose.yml`: new service `app-test` (profile `test`, `build.target: test`, `image: moc-app-test`, `depends_on: mongo-test`), same env / mounts that `scripts/test.sh` passes today.
- `scripts/test.sh run_backend`: use `app-test`, remove the inline `pip install`. First run builds the image (cached afterwards); document `docker compose --profile test build app-test` for a forced rebuild.
- Accept: second backend run has no `pip` step; `scripts/test.sh tests/test_pricing.py` works offline.

### 17B Single test lock (F3)
- `scripts/test.sh` (all modes, backend and `fe`) and `.githooks/pre-commit` take a lock before running: `mkdir .git/moc-test.lock` (atomic, works on macOS without `flock`), write the PID inside, `trap` removes it on exit. If the lock exists and its PID is dead, remove it; if alive, wait (poll every 2 s, max 10 min, print "waiting for test run PID n") then fail with a clear message. `MOC_TEST_NOLOCK=1` skips (for the hook calling `scripts/test.sh staged`, which already holds the lock: pass the lock through an env var `MOC_TEST_LOCK_HELD=1` instead of re-locking).
- Accept: starting two `scripts/test.sh` at once runs them one after the other; killing one (Ctrl-C, `kill -9`) never leaves a permanent lock.

### 17C FE stability (F2)
- `web/vitest.config.ts`: `testTimeout: 15000`, `hookTimeout: 15000`, `maxWorkers: 2` (was 3), keep a comment with the measurements. Do **not** use `--no-file-parallelism`.
- Share one page-render helper for the page-level tests (`Collection.*`, `Wishlist`, `Reprice`, ...) in `web/src/test/utils.tsx` if the setup (QueryClient, router, mocked fetch) is duplicated; measure whether it removes real time before refactoring more than a few files (do not rewrite 60 files for nothing).
- Find the slowest page tests (`vitest run --reporter=verbose`), replace fixed `findBy*` waits on elements that are already there and long `userEvent.type` delays (`userEvent.setup({ delay: null })`) where assertions stay identical.
- Accept: 3 consecutive `scripts/test.sh fe all` runs, 0 timeouts, all tests passing, wall time not worse than 60 s.

### 17D Hook skips already-green work (F5)
- `.githooks/pre-commit`: for staged web files compute `sha256` of the staged blobs (`git ls-files -s` + `git cat-file`, or `git diff --cached` hash) plus the selected test list; if it equals the hash stored in `.git/moc-hook-green` for the same HEAD, skip `tsc` and vitest and print "pre-commit: web checks already green for this content". Write the hash only after both pass. Same idea for backend (`scripts/test.sh staged` hash of the exported tree).
- `scripts/test.sh fe` and `scripts/test.sh` (non-staged modes) do **not** write the marker (only the hook's own run proves the staged content).
- Accept: committing twice with identical staged content runs the checks once; any change to a staged file, the test list or HEAD reruns them; `--no-verify` still works.

### 17E Memory-aware worker count (F1)
- `scripts/test.sh workers_for`: if `MOC_TEST_N` is unset, read available RAM from the VM (`docker stats --no-stream --format '{{.MemUsage}}'` summed vs `docker info --format '{{.MemTotal}}'`; one call, about 1-2 s) and choose: available >= 1.5 GB -> 4 workers (backend), 3 (unchanged for small selections: serial for <= 4 files); 0.8-1.5 GB -> 2; < 0.8 GB -> serial plus a printed warning. Same rule picks vitest `maxWorkers` via `--maxWorkers` (2 default, 1 under 0.8 GB). Print the chosen numbers ("tests: 3 workers, 1.9 GB free").
- Accept: with `MOC_TEST_N` set, behaviour is unchanged; the computation is a small pure shell function covered by a script test (`tests/system/test_scripts_workers.py` or a bats-free shell self-test invoked from pytest) using injected memory numbers.

### 17F Memory limits and mongo cap (F1, F6)
- `docker-compose.yml`: `moc-mongo` `command: ["mongod", "--wiredTigerCacheSizeGB", "0.5"]` (the image entrypoint still handles auth init), `mem_limit` (starting values, re-measure under a full `all` + `fe all` run and a price fetch): `mongo` 768m, `mongo-test` 512m, `app` 512m, `web` 512m, `app-test` 1g.
- **Before restarting the real mongo run `scripts/backup.sh`** (docs/backup.md). Restart with `docker compose up -d mongo` (volume survives; never `down -v`). Verify `/health/ready` and the collection count before / after.
- Accept: `docker stats` shows each container under its limit during the heaviest workflow (full test run + manual daily update); no OOM kill (`docker inspect -f '{{.State.OOMKilled}}'`).

### 17G Throttled valuation rebuild for background writes (F7) — behaviour change, tests first
- `app/services/pricing/valuation_cache.py`: `bump(soft: bool = False)`. Hard bump = today's behaviour (drop rows, bump version). Soft bump keeps the cached rows and sets `_dirty = True`; `get_rows` rebuilds only when `_dirty` and `now - _built_at >= settings.valuation_min_rebuild_s` (new setting, default 20; `0` = always rebuild = old behaviour, used by the tests). A hard bump always wins (clears `_dirty`).
- Soft callers (background price / catalog writes only): `pricing.store_card_prices`, `pricing.store_scraped_points`, `fx.py`, `catalog_import.py`, `catalog_enrich.py`, `catalog_images.py`, `catalog_ja.py`. All user-edit paths (stacks, sales, places, ownership, acquisition, scan, others, mystery, deck cards, portability, publish queue) stay hard.
- Do not break "a build started before a bump is not stored": the version counter still increments on both kinds.
- Tests (`tests/pricing/test_valuation_cache.py`): soft bump within the interval keeps serving the old rows; after the interval one rebuild; hard bump drops immediately; hard bump during a pending soft one wins; interval 0 equals old behaviour; the existing suite stays green (conftest keeps TTL 0 / interval 0).
- Accept: a price fetch of N cards while the list is polled triggers about one rebuild per 20 s (log or counter), the list endpoint stays warm (about 80 ms), a stack edit is visible at once.

### 17H Prewarm the cache (F7)
- Start-up (`app/main.py` lifespan): schedule `valuation_cache.get_rows` once in a background task (never blocks readiness, errors swallowed and logged). After the daily update, a fetch job and a refresh job end: one prewarm call.
- Accept: first `/api/collection` after a restart or after a job is warm (about 80 ms, not 0.5-2 s); a failing prewarm never breaks start-up.

### 17I Web container start (F8, first half)
- `docker-compose.yml` `web.command`: run `npm install` only when `package-lock.json` is newer than a stamp in the `node_modules` volume (`[ node_modules/.moc-stamp -nt package-lock.json ] || (npm install --no-audit --no-fund && touch node_modules/.moc-stamp)`), then Vite. Accept: restart of `web` with no dependency change does not run npm; changing the lockfile still installs.

### 17J Optional, needs a user decision (not built by default)
- Daily use from the built app (`npm run build` + a static server, or the `lan` Caddy that already serves `web/dist`) instead of the Vite dev server: saves the dev server's RAM / CPU, costs a rebuild per change. Write the trade-off in `decisions.md` and ask the user before touching `docker-compose.yml` for it.

## 4. Measurements (baseline now, same commands after; fill "Results" below)

Run each on a quiet machine, note what else runs (`docker stats`):

```bash
docker stats --no-stream                                   # idle memory per container
for i in 1 2 3; do timeout 600 scripts/test.sh all; done    # backend wall time + failures
for i in 1 2 3; do timeout 600 scripts/test.sh fe all; done # FE wall time + timeouts
# peak memory during a run: in a second terminal  while sleep 2; do docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'; done
curl -s -o /dev/null -w '%{time_total}\n' 'http://127.0.0.1:8100/api/collection?size=50'   # right after `docker compose restart app` (cold) and again (warm)
```

Targets: FE and backend suites 3 runs in a row with **0 failures / 0 timeouts**; backend `all` <= 45 s, FE `all` <= 60 s; no container over its `mem_limit`; first list request after a job or restart <= 0.2 s (prewarm); idle RAM of the moc-* stack lower than the 1.0 GB it uses now (mongo 268 -> <= 200 MB cache-capped is expected, report the real number).

## 5. Docs to update when built
`docs/performance-and-test-stability.md` (status + Results), `docs/test-speed.md` (pointer + the worker rule that replaced "2 workers" / "4 workers"), `docs/architecture.md` (valuation cache: soft vs hard bump, prewarm), `docs/decisions.md` ("Performance and test stability"), `docs/roadmap.md` (Step 17 ticks, priority row, progress log), `docs/README.md` (testing line: lock, test image, worker rule), `CLAUDE.md` (commands: test image, lock, `MOC_TEST_N`, hook skip), `docs/backup.md` only if the backup step changes.

## 6. Results

Baseline measured 2026-12-06 before any Step 17 change (shared VM, 8 CPUs, 3.8 GB; `mmr-*` containers running).

| Measure | Baseline | After |
|---|---|---|
| Idle RAM `docker stats` (moc-*) | mongo 267 MB, mongo-test 277 MB, app 147 MB, web 136 MB, lan 14 MB = 841 MB; `mmr-*` 1011 MB; VM total 3.83 GB | mongo 535 MB (cache cap 0.5 GB, right after the test runs; was 267 MB idle before, so no saving there: the cap only bounds growth), mongo-test 313, app 79, web 207, lan 19 = 1153 MB; `mmr-*` 790 MB (measured just after the runs, caches warm; not comparable to the cold idle baseline) |
| Backend `all`, 3 runs | 1438 passed each, pytest time 138 / 126 / 66 s, wall 202 / 144 / 83 s, 0 failures (docs say 40-50 s: the VM is slower now) | 1486 passed each, pytest time 72.5 / 70.2 / 70.9 s, wall 81 / 80 / 78 s, 0 failures. Target 45 s **not met** (VM CPU, see deviations); variance gone (baseline 66-138 s) |
| FE `all`, 3 runs | 417 passed each (69 files), wall 118 / 134 / 135 s, 0 failures / timeouts this time (F2 flakiness shows under extra load only) | 418 passed each (69 files), wall 87 / 80 / 79 s, 0 failures, 0 timeouts. Target 60 s **not met** (baseline 118-135 s) |
| Peak RAM during the runs (2 s sampling) | app test runs 906-995 MB each (3 runs, one container per run), mongo-test 549 MB, moc-mongo 430 MB, mmr-app 583 MB, mmr-mongo 315 MB | app test runs 863-976 MB (limit 1536m), mongo-test 469 MB (768m), moc-mongo 468 MB (768m), moc-web 756 MB (1024m), moc-app 92 MB (512m); no OOM kill, 0 restarts |
| `/api/collection?size=50` after `restart app`: cold / 2nd / 3rd | 0.53 / 0.032 / 0.025 s (the 2.19 s in the analysis was a bigger first build) | 0.136 / 0.041 / 0.016 s (cold request is a prewarm hit; target <= 0.2 s met, baseline 0.53 s) |

17F limits as built (measured peaks in a full `all` + `fe all` run, no OOM kill, 0 restarts): `mongo` 768m (peak 477 MB), `mongo-test` 768m (peak 604 MB; the plan's 512m would have been killed, tmpfs counts as memory), `app` 512m (96 MB), `app-test` 1536m (944 MB; plan said 1g, too tight), `web` 1024m (763 MB: vitest runs in it; plan said 512m).

Deviations from the plan:
- **Time targets not met.** Backend `all` 70-72 s (target 45 s) and FE `all` 79-87 s (target 60 s). The VM is slower than when `test-speed.md` was measured (backend then 37-51 s, FE 49-57 s; the same commit at baseline now takes 66-138 s / 118-135 s). What improved is stability and spread: 3 runs of each, identical times, 0 failures, 0 timeouts, no OOM. Vitest cost is spread over jsdom start-up (about 60 s summed), imports (about 45 s) and the tests themselves (about 90 s summed, longest 5 s = two Scan tests that wait for real 2.5 s polls). `pool: threads` was measured and is no faster (119 s vs 107 s forks at 2 workers then). Not rewritten: the 60 Collection-style tests (the shared helper `web/src/test/utils.tsx` already exists, no duplicated setup to remove).
- 17A: `MOC_TEST_MONGO=shared` keeps the old path (runtime image + per-run pip), because only the `app` service knows the real mongo credentials (`.env` is not read).
- 17B: lock helper is `scripts/moc-lock.sh`; `scripts/test.sh` mounts `scripts/` into the test container so the shell scripts have pytest tests (`tests/test_scripts_*.py`).
- 17C: vitest default pool stays forks.
- 17D: the web marker is only written when the staged web files have no unstaged edits (otherwise the run may have tested other bytes).
- 17F: limits differ from the plan, from measurement: mongo-test 768m (tmpfs counts as memory, peak 604 MB), app-test 1536m (peak 976 MB), web 1024m (vitest runs there, peak 763 MB). Mongo restart: backup first, collection counts identical before / after.
- 17G: a soft bump during a build still stores the rows (marked dirty); only a hard bump during a build drops them. The plan's strict reading (any bump discards the build) would keep the cache empty for the whole length of a price job. `catalog_images.restore_images` (user rollback) stays hard; the job-end bumps of the catalog jobs are soft and followed by a fresh prewarm.
- 17H: the prewarm after a job (types price_fetch, price_refresh, daily_update, catalog_*) does a hard bump first, so the last throttled writes are visible.
- Extra (user request, same session): Singles got a sortable `Fetched` column next to Value (commit `feat(singles)`), the caption moved out of the Value cell.

## 7. Prompt for the implementation session

Paste this into a fresh Claude Code session in the repo:

```
Read CLAUDE.md, then docs/performance-and-test-stability.md (Step 17: analysis, decisions, work plan 17A-17I, measurements, docs list) and docs/test-speed.md. Implement Step 17 exactly as written, trunk-based on main, in this order: baseline measurements (section 4, write them into section 6), 17A, 17B, 17C, 17D, 17E, 17F (run scripts/backup.sh before restarting the real mongo), 17G (tests first), 17H, 17I. Skip 17J unless I ask. One small conventional commit per item, run only the affected tests while working (scripts/test.sh, scripts/test.sh fe <files>), wrap long runs in `timeout`, never `docker compose down -v`, never read or print .env. After the last item: run the section 4 measurements again and fill section 6 (before / after, deviations), run `scripts/test.sh all` and `scripts/test.sh fe all` once each (3 consecutive green runs each is the acceptance target), then update every doc in section 5 (and CLAUDE.md commands), commit, `git push origin main` (I authorise this push; it deploys), and finish with a summary: what changed per item, measured before / after numbers, anything not done and why, and what I must do by hand (for example docker compose up -d to apply the new limits).
```

## Step 19 numbers (2026-12-07)
Initial JS 1,164,950 -> 374,000 B (lazy routes). Idle polls on Overview 25 -> 7 per minute (`useJobs`: 2 s while a job runs, else 30 s, paused in a hidden tab; fetcher 15 s). Suite: BE 1543 tests 38 s; FE 484 tests 84 s on a loaded VM. See `ux-navigation-and-refactor.md` section 12.

## Step 20 numbers (2026-12-07)

FE `all` 122 s -> 83 s (after 20A) -> 100 s (end, 89 files / 502 tests); BE `all` 1570 passed, 4 skipped, 47 s; initial JS chunk 377.65 -> 381.60 kB; type-only `lib/api` hook commit 73 s -> ~20 s. Details: `docs/ux-followup.md` section 7.

## Step 24 numbers (2026-12-14)

Follow-up on resources, DB writes and structure: `docs/resources-and-structure-review.md` (section 5 has the before / after table). Changes to what is described above: the test mongo is removed 10 minutes after the last run instead of staying up (D1 of Step 24), health checks are TCP probes every 30 s, every service caps its Docker log at 3 x 10 MB, `MOC_TEST_MONGO=shared` is refused above 2 workers. Memory limits and worker counts are unchanged.
