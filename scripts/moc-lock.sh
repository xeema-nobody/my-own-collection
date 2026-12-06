#!/usr/bin/env bash
# Single test lock (Step 17B): only one test run (backend, fe, pre-commit hook) at a time, so runs never multiply RAM pressure.
# Source it, then call `moc_lock`. mkdir is atomic on macOS and Linux (no flock needed); the PID inside tells a live holder from a
# stale lock (Ctrl-C, kill -9): a dead PID is removed. Waits up to MOC_LOCK_WAIT seconds (default 600), polling every 2 s.
#   MOC_TEST_NOLOCK=1      skip the lock
#   MOC_TEST_LOCK_HELD=1   a parent (the pre-commit hook) already holds it: skip; set by moc_lock itself for its children
#   MOC_LOCK_DIR           lock folder (tests)
moc_lock() {
  [ "${MOC_TEST_NOLOCK:-}" = 1 ] || [ "${MOC_TEST_LOCK_HELD:-}" = 1 ] && return 0
  local dir="${MOC_LOCK_DIR:-$(git rev-parse --absolute-git-dir)/moc-test.lock}" waited=0 limit="${MOC_LOCK_WAIT:-600}" pid
  while ! mkdir "$dir" 2>/dev/null; do
    pid="$(cat "$dir/pid" 2>/dev/null || true)"
    if [ -n "$pid" ] && ! kill -0 "$pid" 2>/dev/null; then rm -rf "$dir"; continue; fi   # holder is dead: stale
    if [ -z "$pid" ] && [ "$waited" -ge 4 ]; then rm -rf "$dir"; continue; fi            # holder died between mkdir and writing the PID
    if [ "$waited" -ge "$limit" ]; then echo "tests: gave up after ${limit}s waiting for test run PID ${pid:-?} (remove $dir if it is stuck)" >&2; exit 1; fi
    [ "$waited" -eq 0 ] && echo "tests: waiting for test run PID ${pid:-?}" >&2
    sleep 2; waited=$((waited + 2))
  done
  echo "$$" > "$dir/pid"
  MOC_LOCK_PATH="$dir"; export MOC_TEST_LOCK_HELD=1
  trap 'rm -rf "$MOC_LOCK_PATH"' EXIT
  trap 'exit 130' INT
  trap 'exit 143' TERM
}
