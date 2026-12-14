# Test speed (roadmap Step 12)

**Follow-up (built 2026-12-06, Step 17):** the fixed worker counts below are superseded: backend workers now follow the free RAM of the Docker VM (>= 1.5 GB -> 4, >= 0.8 GB -> 2, less -> serial; <= 4 files serial; `MOC_TEST_N` forces), vitest uses 2 workers (1 below 0.8 GB), 15 s timeouts, one run at a time (lock), the `app-test` image has the pytest tools baked in. Numbers and deviations: `docs/performance-and-test-stability.md` section 6.
**Status:** 2026-12-04. Part 0 and 12A-12D are built and committed; measured numbers in "Results" below. Decisions: `decisions.md` "Test suite speed".
**Why:** the full backend run took 7.5 min on a quiet machine and up to 19 min under load (shared Docker VM), and runs were repeated and polled, leaving stuck shells. Work is trunk-based on `main` (CLAUDE.md), so the suite has to be cheap enough to run before every commit.

## 0. Done (2026-12-04)

- `tests/conftest.py`: the `db` fixture built a database plus ~50 indexes per test (0.45-1.4 s each, avg 0.86 s; emptying collections costs ~9 ms). Now one session database (`session_db_name`) is indexed once and emptied before / after each test. `fresh_db` keeps the old per-test database for tests that alter indexes or run migrations (`test_indexes.py`, `test_migrate_game.py`, `test_prices_v2.py::test_migration_v2_idempotent`).
- `SLOW_FILES` in `tests/conftest.py` (`test_scan_accuracy.py`, `test_ocr_tesseract.py`) get the `slow` marker; `pytest.ini` runs `-m "not slow"`.
- `scripts/test.sh` (`fast` = changed test files + `tests/test_<service>*.py` of changed app files, files, `all`, `full`), `--timeout=120` through `pytest-timeout`.
- Result: 1322 passed, 15 deselected in **82 s** (was 445 s on a quiet machine). Slowest remaining test 1.1 s: no individual test is slow.
- `scripts/fetcher.sh start` is detached (own process group, no inherited stdin) so a killed caller or a `| tail` never hangs or kills it.

## Follow-ups (2026-12-04, second session)

| What | Before | After |
|---|---|---|
| Backend `all`, mongo | shared `moc-mongo`, 2 workers: 46.2 s | dedicated `moc-mongo-test` (tmpfs 768 MB, no auth, WiredTiger cache 0.25 GB, compose profile `test`): 2 workers 46.2 s, 3 workers 61.5 s (noisy), **4 workers 39.3 s** |
| 3 consecutive runs at 4 workers | - | 37.4 / 37.0 / 55.2 s (pytest time), 1325 passed each; later run with the OCR file 50.8 s, 1338 passed |
| Container restarts (`RestartCount`) | 4 workers restarted moc-mongo | none: moc-app 0, moc-web 0, moc-mongo-test 0, moc-mongo 3 before and after (older, not from these runs) |
| Hook, one backend file | ~10 s, working tree | ~11-12 s, **index snapshot** (verified: unstaged failing test ignored; staged failing test caught) |
| Hook, `web/src/lib/colors.ts` | 332 tests, ~66 s | 43 tests (4 files), **22.7 s** including `tsc` (13 s) |
| `test_ocr_tesseract.py` | 27.5 s, two tests 4-5 s, in `SLOW_FILES` | 8-9 s, slowest 1.3 s (once 2.2 s), **removed from `SLOW_FILES`** |

- The ~25 s target is still not reached (37-51 s): with mongo off the table the cap is CPU on the shared Docker VM (8 CPUs, 4 GB, another project runs there); 3 workers was slower than 4 only because of load noise in that run.
- `mongo-test` starts on demand (`up -d --wait`), stays up (idle) and is removed with `scripts/test.sh stop`. `MOC_TEST_MONGO=shared` goes back to `moc-mongo`.
- Staged mode exports `pytest.ini`, `tests/`, `app/`, `lan/` of the index to `.git/moc-staged-tree` (removed on exit). Web checks cannot use an index export (node_modules and vite live in the web container): the hook warns when a staged web file also has unstaged edits.
- Web test selection = staged test files + tests importing the staged module or one of its direct importers (grep on `from '.../module'`). tsc covers type breakage in all importers. A module imported everywhere (`lib/api.ts`) still selects ~59 test files.
- OCR test speed: the earlier 4-5 s was load; unloaded they were already ~0.6 s. Added `lru_cache` on `table_photo` (12 MP render + JPEG encode shared by four tests). No assertion changed.
- Open: `_slots` semaphore in `app/providers/ocr/tesseract.py` (loop-bound, production has one loop): decision pending with the user, code unchanged.

> Sections 12A-12D below are the original spec, kept for reference; what was actually built and measured is under "Results". Follow-ups done 2026-12-04 (see "Follow-ups"): dedicated test mongo + 4 workers, hook on the index, OCR file un-slowed. Still open: app-side `_slots` semaphore bound to one loop.

## 12A. Parallel backend tests (pytest-xdist)

Goal: full `all` run ~25 s (3-4x), safe, deterministic.
- Add `pytest-xdist` to the test image command in `scripts/test.sh` (`-n auto` or `-n 4`; the container has 3.8 GB, mongo shared).
- One shared database PER WORKER: `session_db_name` must include the worker id (`PYTEST_XDIST_WORKER`, `gw0`...) so workers never clear each other's data; drop each at session end.
- Check anything global that would race between workers: the in-process valuation cache (conftest sets TTL 0 and bumps), module-level caches (`scan.reset_names_cache`), files under `settings.publish_dir` / photo dirs (use a per-worker `tmp_path`), fixed ports, `os.environ` changes.
- `fresh_db` names are already unique (uuid).
- Compare `-n 0` vs `-n auto`: same pass count (1322), no flaky test over 3 repeated runs. Keep `-p no:randomly` unless adding random order on purpose.
- Keep `fast` mode serial for tiny selections (xdist start-up ~2 s), parallel for `all` / `full`.

## 12B. Front-end suite speed (vitest)

Facts (2026-12-03, `npx vitest run --testTimeout=30000 --no-file-parallelism`): 66 files, 385 tests, **172 s wall**; cumulative: transform 4.4 s, setup 8.2 s, import 31 s, tests 74 s, environment (jsdom per file) 47 s. CLAUDE.md says to use `--no-file-parallelism --testTimeout=30000` when 5 s timeouts appear under load.
- Measure first: default (parallel) wall time and the 15 slowest test files / tests (`--reporter=verbose`, `--reporter=json`); what is actually slow (real timers / `waitFor` with long timeouts, debounce 300 ms in Filters search, userEvent.type delays, heavy imports of pages, Radix Select / Drawer rendering, `mockApi` fetch chains).
- Likely wins to try, measure each: `pool: "threads"` / `"forks"` choice, `isolate: false` for pure-logic `lib/*.test.ts` files (separate `environment: node` project for them), `userEvent.setup({ delay: null })` and fake timers for the debounce tests, a shared lightweight `renderPage` / QueryClient, avoiding repeated `findBy*` with 1 s default timeouts on elements that exist, `maxWorkers`.
- Target: whole suite < 60 s wall with default parallelism and NO timeout workaround; no flaky test over 3 runs. Do not weaken assertions.
- Also add `scripts/test.sh fe [files]` (vitest on changed files via `vitest related` / `--changed`) so the same "changed files only" rule exists for the front end.

## 12C. The slow files (`slow` marker)

- `tests/scan/test_scan_accuracy.py`: NOT a hang, just very slow: it reads `tests/private/scan_samples/` (git-ignored, 76 files on the user's machine, `labels.json`) and runs real Tesseract serially (`scan.read_until_match` = several OCR passes per photo, then `read_fields` for every photo again), inside the amd/arm container. Tens of minutes. Roadmap lists "`test_scan_accuracy` OCR timeout" as parked; this item only makes it practical, it does not change the scan algorithm or the thresholds (`MIN_HIT_RATE` / `MIN_NUMBER_RATE` 0.8).
  - Ideas: run photos concurrently (`asyncio.gather` + a thread pool / `asyncio.to_thread`, bounded to the CPU count); cache the OCR result per (file hash, tesseract / code version) in `tests/private/.ocr_cache/` (git-ignored) so a re-run with unchanged code is instant; add a `--sample N` / env `SCAN_ACCURACY_SAMPLE` for a quick subset; print progress with `capsys.disabled()`; give it its own timeout (`@pytest.mark.timeout(1800)`).
  - Keep it `slow`: runs only with `scripts/test.sh full` or `-m slow`.
- `tests/scan/test_ocr_tesseract.py`: 13 tests, ~15 s each on synthetic images. Profile why (tesseract start-up per call, large 630x880 images, repeated `find_card` / `read_fields` passes); try smaller images, a module-scoped rendered image, one OCR call shared by several assertions. If each drops under ~2 s, remove it from `SLOW_FILES` so it joins the default run.
- Report before / after per test.

## 12D. Pre-commit safety net (trunk-based)

- `.githooks/pre-commit` (versioned): staged files -> if backend changed run `scripts/test.sh` (fast mode, changed files only, parallel from 12A); if `web/` changed run `npx tsc --noEmit` and vitest on the related files (12B). Fails the commit on any failure; `git commit --no-verify` stays the explicit escape hatch (say so in the docs).
- Enable with `git config core.hooksPath .githooks` (document it in CLAUDE.md and README; a one-line `scripts/setup-hooks.sh` is fine). Must work without a TTY (Claude Code runs commits), never poll, never spawn background shells, total budget target < 60 s for a typical change.
- Never run the whole suite in the hook; `all` / `full` stay opt-in.

## Results (2026-12-04, measured on the shared Docker VM, which also runs another project's containers)

| What | Before | After |
|---|---|---|
| Backend `all` (1322 tests) | 82 s serial (445 s before Part 0) | **46.2 / 45.7 / 43.6 s**, 2 xdist workers, 1322 passed each time |
| Frontend whole suite (385 tests) | 172 s with `--no-file-parallelism --testTimeout=30000`; 105 s with default workers and 4 timeouts | **57 / 49 / 49 s**, `maxWorkers: 3`, 385 passed each time, no timeout flag |
| `test_scan_accuracy.py` | tens of minutes, serial | cold 3 m 40 s (42 photos names, 15 numbers), warm (cache) 11 s; same 36/42 = 86 % and 14/15 = 93 % |
| `test_ocr_tesseract.py` | 94.7 s serial; two tests 40.5 s and 32.0 s | 27.5 s; those two 5.4 s and 3.7 s; rest 0.9-2.4 s |
| Pre-commit hook | none | one backend test file ~10 s; a widely imported web file (e.g. `lib/colors.ts`) pulls 332 related tests, ~66 s |

### 12A notes
- `session_db_name` = `moc_test_<PYTEST_XDIST_WORKER|main>_<uuid>`, dropped at session end. Race check: no cross-worker globals found (xdist workers are separate processes; module caches and `settings` monkeypatches are per process; `publish_dir` tests already use `tmp_path`; no fixed ports).
- The ~25 s target was NOT reached. Worker count is limited by the single shared mongo, not CPU: `-n auto` (7 workers) made `test_artmatch.py` time out (120 s; it takes 4 s alone) and aborted the run; 4 workers restarted the mongo container mid-run (250 connection errors). 2 workers is stable, so it is the default (`MOC_TEST_N` overrides). `OMP_NUM_THREADS=1` / `OPENBLAS_NUM_THREADS=1` are set for the image-heavy tests.
- Not done: a separate `-n 0` run this session (the 82 s / 1322 baseline is from Part 0). Three consecutive `-n 2` runs gave 1322 passed.

### 12B notes
- Cause measured: the same test file takes 2 s alone and 17 s in a default parallel run. Default `maxWorkers` (cpus - 1 = 7) oversubscribes the VM. No test was changed, no assertion touched. A `node` environment project for `src/lib/*.test.ts` was tried (75 s that run, noisy) and dropped; the shim for `userEvent({delay: null})` was not needed.

### 12C notes
- The accuracy hang: the OCR provider has a module-level `_slots = asyncio.Semaphore(2)`. Under contention it binds to the first test's event loop, so the second test failed with a different-loop error and left tasks running (process never exited; one run was stuck for ~2 h). It also capped OCR at 2 concurrent. Fix is test-only: a fresh `Semaphore(WORKERS)` per test and `asyncio.TaskGroup`. The app code is unchanged. Cache: `tests/private/.ocr_cache` (inside the git-ignored `tests/private/`), key = file hash + hash of `scan.py`, `tesseract.py`, decoys / label names, `tesseract --version`.
- `test_ocr_tesseract.py` stays in `SLOW_FILES`: the two table-photo tests still take 4-5 s (decoding / locating a 12 MP photo). They now use `stages()` with an early exit instead of `read_lines()` (which ran every stage); `read_lines()` stays covered by the other tests.

### 12D notes
- `.githooks/pre-commit` runs `scripts/test.sh staged` (staged backend files; "only slow tests selected" counts as success) and, for staged `web/src` files, `tsc --noEmit` + `vitest related --run`. Enable with `scripts/setup-hooks.sh`. Superseded: backend runs on an index snapshot, web on the working tree with a warning (see "Follow-ups").

## Rules while doing this (lessons from 2026-12-04)

- No polling / wait loops, no `| tail` on long commands (the pipe stays open and the shell hangs), no second copy of a run that is still going. Use `run_in_background` once and wait for its notification.
- Run only the affected tests while iterating; run `all` once at the end.
- Never `docker compose down -v`. Never touch `.env`.

## Docs to update after the build

`docs/test-speed.md` (status + measured numbers), `docs/README.md` (testing line), `docs/architecture.md` (test setup if it has a section), `docs/decisions.md` ("Test suite speed": what was measured, deviations), `docs/roadmap.md` (tick 12A-12D, progress-log line, priority queue row), `CLAUDE.md` (commands: `scripts/test.sh` modes incl. `fe`, hook setup, vitest flags).

## Step 19 (2026-12-07)
`useDebounced` reads `globalThis.__MOC_DEBOUNCE_MS__` (0 in `src/test/setup.ts`); the three bundle dialog test files went from about 11 s to 6 s. Still open: hook rule for type-only `lib/api*` changes (a change to `lib/api.ts` selects ~420 tests, 73 s), fake timers in Scan / CardWishlist tests.

## Step 20 (2026-12-07)

- Hook: `scripts/hook-web-tests.sh` (tested in `tests/system/test_hook_web_tests.py`). A type-only diff of `lib/api.ts` / `lib/api/*.ts` runs only the tests that mention a changed type name (`tsc` always runs); a runtime diff of a domain file runs the tests mentioning its exports or `/api/<segment>` + `lib/api.test.ts`. Type-only commit: 70 files / 73 s -> 0-few files / ~20 s.
- `Scan.test` fake timers (9.2 s -> 1.4 s), `CardWishlist.test` `userEvent` delay 0 (6 s -> 0.6 s), shared `DEFAULT_ROUTES` mock layer.
- FE `all`: 122 s (load 17) -> 83 s after 20A -> 100 s at the end (89 files / 502 tests, load 5). Target 55 s not met: import 37 s + environment 59 s of CPU over 2 workers.

## Step 24 (2026-12-14)

- The throwaway `moc-mongo-test` is no longer left running: `scripts/test.sh` stamps the end of a backend run and a detached reaper removes the container after `MOC_TEST_LINGER` seconds (default 600) unless a newer run happened or a run holds the lock (`scripts/moc-testmongo.sh`, tested in `tests/system/test_scripts_testmongo.py`). `MOC_TEST_LINGER=0` removes it right away, `MOC_TEST_KEEP=1` never, runs with `MOC_TEST_NOLOCK=1` never. Cold start cost: 3-file run 3.6 s warm vs 11.8 s cold; with the 10 minute linger only the first run after a pause pays it.
- `db` fixture no longer clears every collection after the test as well (the next test clears first, the session fixture drops the database): half the deletes on the test mongo.
- `MOC_TEST_MONGO=shared` is refused with more than 2 workers; the `fresh_db` and session fixtures drop their `moc_test_*` database in `finally`.
- Backend tests live in `tests/<domain>/` (collection, trade, decks, mtg, catalog, pricing, scan, system) mirroring `app/services/`; `scripts/test.sh` maps a changed `app/**/<module>.py` to `tests/*/test_<module>*.py`. `scripts/test.sh lint` runs ruff; the hook runs ruff on the staged python files and ESLint on the staged web files.
- `all`: 1 786 passed, 4 skipped, about 63-72 s (4 workers). FE `all`: 98 files / 564 tests, 105 s.
