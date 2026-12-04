#!/usr/bin/env bash
# Backend tests in the app image (throwaway mongo). Small by default; the full run is opt-in.
#   scripts/test.sh                 fast: only test files changed since HEAD (+ tests/test_<service>*.py of changed app files)
#   scripts/test.sh tests/test_x.py [pytest args]   exactly those
#   scripts/test.sh all             whole suite without the slow files (~1.5 min)
#   scripts/test.sh full            everything incl. slow OCR / accuracy tests (hang-prone: 120 s per-test timeout)
# FE: docker compose exec web npx tsc --noEmit && docker compose exec web npx vitest run <files>
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:-fast}"
case "$mode" in
  all) args=(tests) ;;
  full) args=(-m "slow or not slow" --timeout=120 tests) ;;
  fast)
    files=()
    while IFS= read -r f; do
      case "$f" in
        tests/test_*.py) [ -f "$f" ] && files+=("$f") ;;
        app/*/*.py|app/*.py) b="$(basename "$f" .py)"; for t in tests/test_"$b"*.py; do [ -f "$t" ] && files+=("$t"); done ;;
      esac
    done < <({ git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u)
    if [ ${#files[@]} -eq 0 ]; then echo "no changed tests / matching services: pass files, or use 'all'" >&2; exit 0; fi
    args=($(printf '%s\n' "${files[@]}" | sort -u)) ;;
  *) args=("$@") ;;
esac
exec docker compose run --rm -v "$PWD/tests:/code/tests" -v "$PWD/lan:/code/lan" -v "$PWD/pytest.ini:/code/pytest.ini" -v "$PWD/app:/code/app" app \
  sh -c 'pip install -q pytest pytest-asyncio hypothesis pytest-timeout 2>&1 | tail -0; python -m pytest --timeout=120 "$@"' sh "${args[@]}"
