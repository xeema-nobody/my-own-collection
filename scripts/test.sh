#!/usr/bin/env bash
# Backend tests in the app image (throwaway mongo), front-end tests in the web container. Small by default; the full run is opt-in.
#   scripts/test.sh                 fast: only test files changed since HEAD (+ tests/<domain>/test_<module>*.py of changed app files)
#   scripts/test.sh tests/test_x.py [pytest args]   exactly those
#   scripts/test.sh all             whole suite without the slow files (parallel, xdist)
#   scripts/test.sh full            everything incl. slow OCR / accuracy tests (hang-prone: 120 s per-test timeout, 30 min for the accuracy run)
#   scripts/test.sh fe              front end: vitest on the web/ files changed since HEAD (vitest related), nothing if none
#   scripts/test.sh fe <files>      front end: vitest on exactly those files / filters (e.g. src/lib/api.test.ts)
#   scripts/test.sh fe all          front end: whole vitest suite
#   scripts/test.sh lint [files]    ruff on app/ tests/ (or the files), see scripts/lint.sh
#   scripts/test.sh stop            stop + remove the throwaway test mongo now (it starts on demand; after a run it lingers 10 min, then a detached reaper removes it: MOC_TEST_LINGER=<s> (0 = at once), MOC_TEST_KEEP=1 = never)
#   MOC_TEST_MONGO=shared           use the app's own mongo instead of the throwaway one
#   MOC_TEST_N=0|2|auto             force the xdist worker count. Default (scripts/moc-workers.sh): serial for <= 4 test files, else by free RAM of the Docker VM: >= 1.5 GB -> 4, >= 0.8 GB -> 2, less -> serial + warning; fe: vitest 2 workers, 1 below 0.8 GB (MOC_FE_WORKERS forces). With MOC_TEST_MONGO=shared use <= 2: 4+ workers restarted the shared mongo
#   one run at a time: a second one waits (scripts/moc-lock.sh; MOC_TEST_NOLOCK=1 skips, stale locks of dead PIDs are removed)
# Staged-file variant for the pre-commit hook: scripts/test.sh staged (see .githooks/pre-commit, docs/test-speed.md).
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:-fast}"
# one test run at a time (Step 17B); `stop` does not need it
# shellcheck source=scripts/moc-lock.sh
. scripts/moc-lock.sh
. scripts/moc-workers.sh
. scripts/moc-testmongo.sh
[ "$mode" = stop ] || moc_lock
# one exit trap for every mode: staged export, lock, and (backend modes with the throwaway mongo) the Step 24B release
USED_TEST_MONGO=0; SRC_ROOT=""
moc_exit() {
  [ -z "$SRC_ROOT" ] || rm -rf "$SRC_ROOT"
  [ -z "${MOC_LOCK_PATH:-}" ] || rm -rf "$MOC_LOCK_PATH"
  [ "$USED_TEST_MONGO" = 1 ] && moc_testmongo_release
  return 0
}
trap moc_exit EXIT

# changed (or staged) files -> backend test files to run
backend_files() {
  local list="$1" f b
  while IFS= read -r f; do
    case "$f" in
      tests/test_*.py|tests/*/test_*.py) [ -f "$f" ] && echo "$f" ;;
      app/*/*.py|app/*.py) b="$(basename "$f" .py)"; for t in tests/test_"$b"*.py tests/*/test_"$b"*.py; do [ -f "$t" ] && echo "$t"; done ;;
    esac
  done <<< "$list" | sort -u
}

changed() { { git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u; }
staged() { git diff --cached --name-only --diff-filter=ACMR; }

# vitest in the web container (no TTY: works from hooks and Claude Code)
fe() {
  local w free
  if [ -n "${MOC_FE_WORKERS:-}" ]; then w="$MOC_FE_WORKERS"; else free="$(moc_free_mb)"; w="$(moc_workers_fe "$free")"; echo "tests: $w vitest worker(s), $(moc_gb "$free") GB free" >&2; fi
  docker compose exec -T web npx vitest "$@" --maxWorkers "$w"
}

# Dedicated throwaway mongo (compose profile "test", tmpfs): the shared moc-mongo restarted under 4+ xdist workers.
# MOC_TEST_MONGO=shared uses the app's own mongo instead. Stops after the run (lingers MOC_TEST_LINGER s, see scripts/moc-testmongo.sh); `scripts/test.sh stop` removes it at once.
TEST_MONGO_URL="mongodb://mongo-test:27017"
ensure_test_mongo() {
  [ "${MOC_TEST_MONGO:-}" = shared ] && return 0
  USED_TEST_MONGO=1
  docker compose --profile test up -d --wait mongo-test >/dev/null
}

run_backend() {   # run_backend <workers|""> <pytest args...>
  local n="$1"; shift
  local src="${SRC_ROOT:-$PWD}"   # the working tree, or an export of the git index (staged mode)
  local mounts=(-e SCAN_ACCURACY_SAMPLE -e SCAN_ACCURACY_WORKERS -e SCAN_ACCURACY_NO_CACHE -v "$src/tests:/code/tests" -v "$src/lan:/code/lan" -v "$src/pytest.ini:/code/pytest.ini" -v "$src/app:/code/app" -v "$src/scripts:/code/scripts:ro")
  [ ! -d "$src/web/src" ] || mounts+=(-v "$src/web/src:/code/web/src:ro")   # tests/system/test_file_size.py counts front-end lines
  local run='n="$1"; shift; OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 python -m pytest -n "$n" --timeout=120 "$@"'
  if [ "${MOC_TEST_MONGO:-}" = shared ]; then
    # Step 24C: 4+ workers restarted the real mongo; refuse instead of trusting a note in CLAUDE.md
    if [ "$n" = "" ] || [ "$n" -gt 2 ]; then echo "tests: MOC_TEST_MONGO=shared allows at most 2 workers (got ${n:-auto}); set MOC_TEST_N=0 or 2" >&2; return 2; fi
    # the app's own mongo (credentials only known to the `app` service): runtime image, tools installed per run
    docker compose run --rm -T "${mounts[@]}" app sh -c "pip install -q pytest pytest-asyncio hypothesis pytest-timeout pytest-xdist >/dev/null 2>&1; $run" sh "$n" "$@"
  else
    # `app-test`: image with the tools baked in (Dockerfile stage `test`, built on first use; rebuild: docker compose --profile test build app-test)
    ensure_test_mongo
    docker compose --profile test run --rm -T "${mounts[@]}" app-test sh -c "$run" sh "$n" "$@"
  fi
}

workers_for() {   # workers_for <number of test files>; "all"-type runs pass 99
  if [ -n "${MOC_TEST_N:-}" ]; then echo "$MOC_TEST_N"; return; fi
  if [ "$1" -le 4 ]; then echo 0; return; fi   # small selection: serial, no need to measure
  local free n; free="$(moc_free_mb)"; n="$(moc_workers_be "$1" "$free")"
  if [ "$1" -gt 4 ] && [ "$n" -eq 0 ]; then echo "tests: WARNING only $(moc_gb "$free") GB RAM free, running serial" >&2; fi
  echo "tests: $n worker(s) (0 = serial), $(moc_gb "$free") GB free" >&2
  echo "$n"
}

case "$mode" in
  stop) docker compose --profile test rm -sf mongo-test ;;
  lint) shift; scripts/lint.sh "$@" ;;
  all) run_backend "$(workers_for 99)" tests ;;
  full) run_backend "$(workers_for 99)" -m "slow or not slow" --timeout=120 tests ;;
  fast|staged)
    if [ "$mode" = fast ]; then list="$(changed)"; else list="$(staged)"; fi
    if [ "$mode" = staged ]; then
      # Test what will be committed, not the working tree: export the index (tests/, app/, lan/, scripts/, pytest.ini) to a temp dir
      # inside .git (always a Docker-shared path, never committed) and mount that instead of the live folders.
      SRC_ROOT="$(git rev-parse --absolute-git-dir)/moc-staged-tree"; export SRC_ROOT
      rm -rf "$SRC_ROOT"; mkdir -p "$SRC_ROOT"
      git checkout-index --prefix="$SRC_ROOT/" -- pytest.ini $(git ls-files tests app lan scripts)
      # tests/private is git-ignored (slow OCR samples only); lan/ may hold only ignored files: mounts need the folders
      mkdir -p "$SRC_ROOT/lan"
    fi
    files=(); while IFS= read -r f; do [ -n "$f" ] && files+=("$f"); done < <(backend_files "$list")
    if [ ${#files[@]} -eq 0 ]; then echo "no changed tests / matching services: pass files, or use 'all'" >&2; exit 0; fi
    # pytest exit 5 = everything deselected (e.g. only `slow` files changed): not a failure for fast / staged
    rc=0; run_backend "$(workers_for ${#files[@]})" "${files[@]}" || rc=$?
    if [ "$rc" -eq 5 ]; then echo "only slow tests selected: skipped (use 'full' or -m slow)" >&2; exit 0; fi
    exit "$rc" ;;
  fe)
    shift || true
    if [ "${1:-}" = all ]; then fe run
    elif [ $# -gt 0 ]; then fe run "$@"
    else
      files=(); while IFS= read -r f; do case "$f" in web/src/*) files+=("${f#web/}") ;; esac; done < <(changed)
      if [ ${#files[@]} -eq 0 ]; then echo "no changed web/src files: pass files, or use 'fe all'" >&2; exit 0; fi
      fe related --run --passWithNoTests "${files[@]}"
    fi ;;
  *) run_backend "$(workers_for $(printf '%s\n' "$@" | grep -c '^tests/.*\.py' || true))" "$@" ;;
esac
