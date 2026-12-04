#!/usr/bin/env bash
# Enable the versioned git hooks (.githooks/pre-commit). Bypass a single commit with: git commit --no-verify
set -euo pipefail
cd "$(dirname "$0")/.."
chmod +x .githooks/* scripts/test.sh
git config core.hooksPath .githooks
echo "hooks enabled: core.hooksPath=.githooks"
