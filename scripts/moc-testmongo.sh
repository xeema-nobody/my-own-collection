#!/usr/bin/env bash
# Throwaway test mongo lifecycle (Step 24B): it is not left running while you work.
# Source it, then call `moc_testmongo_release` when a backend run ends (scripts/test.sh does, from its exit trap).
#   MOC_TEST_KEEP=1        leave it running (no stop at all)
#   MOC_TEST_LINGER=<s>    keep it up this long after the run so back-to-back runs skip the ~8 s cold start (default 600);
#                          0 = stop right away
# After the linger a detached reaper removes the container, but only when no newer run happened (stamp file) and no run holds
# the lock. A newer run starts its own reaper, so there is never more than the last one that counts.
moc_testmongo_stamp() { echo "${MOC_TESTMONGO_STAMP:-$(git rev-parse --absolute-git-dir)/moc-testmongo.stamp}"; }
moc_testmongo_stop() { docker compose --profile test rm -sf mongo-test >/dev/null 2>&1 || true; }

moc_testmongo_reap() {   # moc_testmongo_reap <linger seconds>: run detached, after the sleep
  local linger="$1" stamp lock now ts pid
  stamp="$(moc_testmongo_stamp)"; lock="${MOC_LOCK_DIR:-$(git rev-parse --absolute-git-dir)/moc-test.lock}"
  sleep "$linger"
  now="$(date +%s)"; ts="$(cat "$stamp" 2>/dev/null || echo 0)"
  [ $((now - ts)) -ge "$linger" ] || return 0                       # a newer run happened: its reaper decides
  pid="$(cat "$lock/pid" 2>/dev/null || true)"
  [ -z "$pid" ] || ! kill -0 "$pid" 2>/dev/null || return 0         # a run holds the lock right now
  moc_testmongo_stop
}

moc_testmongo_release() {
  [ "${MOC_TEST_KEEP:-}" = 1 ] && return 0
  [ "${MOC_TEST_NOLOCK:-}" = 1 ] && return 0   # unlocked parallel runs: never pull the mongo from under another one
  local linger="${MOC_TEST_LINGER:-600}"
  if [ "$linger" -le 0 ]; then moc_testmongo_stop; return 0; fi
  date +%s > "$(moc_testmongo_stamp)"
  ( moc_testmongo_reap "$linger" >/dev/null 2>&1 & ) >/dev/null 2>&1
}
