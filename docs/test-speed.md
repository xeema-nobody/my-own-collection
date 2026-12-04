# Test speed (roadmap Step 12)

**Status:** 2026-12-04. Part 0 is done and committed; 12A-12D are planned (spec only, no code yet). Decisions: `decisions.md` "Test suite speed".
**Why:** the full backend run took 7.5 min on a quiet machine and up to 19 min under load (shared Docker VM), and runs were repeated and polled, leaving stuck shells. Work is trunk-based on `main` (CLAUDE.md), so the suite has to be cheap enough to run before every commit.

## 0. Done (2026-12-04)

- `tests/conftest.py`: the `db` fixture built a database plus ~50 indexes per test (0.45-1.4 s each, avg 0.86 s; emptying collections costs ~9 ms). Now one session database (`session_db_name`) is indexed once and emptied before / after each test. `fresh_db` keeps the old per-test database for tests that alter indexes or run migrations (`test_indexes.py`, `test_migrate_game.py`, `test_prices_v2.py::test_migration_v2_idempotent`).
- `SLOW_FILES` in `tests/conftest.py` (`test_scan_accuracy.py`, `test_ocr_tesseract.py`) get the `slow` marker; `pytest.ini` runs `-m "not slow"`.
- `scripts/test.sh` (`fast` = changed test files + `tests/test_<service>*.py` of changed app files, files, `all`, `full`), `--timeout=120` through `pytest-timeout`.
- Result: 1322 passed, 15 deselected in **82 s** (was 445 s on a quiet machine). Slowest remaining test 1.1 s: no individual test is slow.
- `scripts/fetcher.sh start` is detached (own process group, no inherited stdin) so a killed caller or a `| tail` never hangs or kills it.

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

- `tests/test_scan_accuracy.py`: NOT a hang, just very slow: it reads `tests/private/scan_samples/` (git-ignored, 76 files on the user's machine, `labels.json`) and runs real Tesseract serially (`scan.read_until_match` = several OCR passes per photo, then `read_fields` for every photo again), inside the amd/arm container. Tens of minutes. Roadmap lists "`test_scan_accuracy` OCR timeout" as parked; this item only makes it practical, it does not change the scan algorithm or the thresholds (`MIN_HIT_RATE` / `MIN_NUMBER_RATE` 0.8).
  - Ideas: run photos concurrently (`asyncio.gather` + a thread pool / `asyncio.to_thread`, bounded to the CPU count); cache the OCR result per (file hash, tesseract / code version) in `tests/private/.ocr_cache/` (git-ignored) so a re-run with unchanged code is instant; add a `--sample N` / env `SCAN_ACCURACY_SAMPLE` for a quick subset; print progress with `capsys.disabled()`; give it its own timeout (`@pytest.mark.timeout(1800)`).
  - Keep it `slow`: runs only with `scripts/test.sh full` or `-m slow`.
- `tests/test_ocr_tesseract.py`: 13 tests, ~15 s each on synthetic images. Profile why (tesseract start-up per call, large 630x880 images, repeated `find_card` / `read_fields` passes); try smaller images, a module-scoped rendered image, one OCR call shared by several assertions. If each drops under ~2 s, remove it from `SLOW_FILES` so it joins the default run.
- Report before / after per test.

## 12D. Pre-commit safety net (trunk-based)

- `.githooks/pre-commit` (versioned): staged files -> if backend changed run `scripts/test.sh` (fast mode, changed files only, parallel from 12A); if `web/` changed run `npx tsc --noEmit` and vitest on the related files (12B). Fails the commit on any failure; `git commit --no-verify` stays the explicit escape hatch (say so in the docs).
- Enable with `git config core.hooksPath .githooks` (document it in CLAUDE.md and README; a one-line `scripts/setup-hooks.sh` is fine). Must work without a TTY (Claude Code runs commits), never poll, never spawn background shells, total budget target < 60 s for a typical change.
- Never run the whole suite in the hook; `all` / `full` stay opt-in.

## Rules while doing this (lessons from 2026-12-04)

- No polling / wait loops, no `| tail` on long commands (the pipe stays open and the shell hangs), no second copy of a run that is still going. Use `run_in_background` once and wait for its notification.
- Run only the affected tests while iterating; run `all` once at the end.
- Never `docker compose down -v`. Never touch `.env`.

## Docs to update after the build

`docs/test-speed.md` (status + measured numbers), `docs/README.md` (testing line), `docs/architecture.md` (test setup if it has a section), `docs/decisions.md` ("Test suite speed": what was measured, deviations), `docs/roadmap.md` (tick 12A-12D, progress-log line, priority queue row), `CLAUDE.md` (commands: `scripts/test.sh` modes incl. `fe`, hook setup, vitest flags).
