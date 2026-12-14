#!/usr/bin/env bash
# Backend lint (Step 24I): ruff, rules in pyproject.toml ([tool.ruff.lint]: pyflakes, syntax-level pycodestyle, import order).
#   scripts/lint.sh                 app/ and tests/
#   scripts/lint.sh <files...>      those files only (the pre-commit hook passes the staged ones)
#   scripts/lint.sh --fix [...]     apply the safe fixes
# ruff runs on the host through uv (nothing to install in the images); without uv or ruff the check is skipped with a warning.
set -euo pipefail
cd "$(dirname "$0")/.."
args=(); files=()
for a in "$@"; do case "$a" in --*) args+=("$a") ;; *) files+=("$a") ;; esac; done
[ ${#files[@]} -gt 0 ] || files=(app tests)
if command -v ruff >/dev/null 2>&1; then exec ruff check "${args[@]+"${args[@]}"}" "${files[@]}"
elif command -v uv >/dev/null 2>&1; then exec uv run --quiet --with ruff ruff check "${args[@]+"${args[@]}"}" "${files[@]}"
else echo "lint: neither ruff nor uv found, skipped" >&2; exit 0; fi
