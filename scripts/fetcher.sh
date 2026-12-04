#!/usr/bin/env bash
# Start/stop the host price fetcher (real Chrome over CDP) on 127.0.0.1:8110.
# Usage: scripts/fetcher.sh [start|stop|restart|status|logs]
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STATE="$HOME/.moc-fetcher"
PIDFILE="$STATE/fetcher.pid"
LOG="$STATE/fetcher.log"
URL="http://127.0.0.1:${FETCHER_PORT:-8110}"
mkdir -p "$STATE"

healthy() { curl -fsS -m 2 "$URL/health" >/dev/null 2>&1; }

case "${1:-start}" in
  start)
    if healthy; then echo "fetcher already up at $URL"; exit 0; fi
    PY="$ROOT/fetcher/.venv/bin/python"
    if [ ! -x "$PY" ]; then
      echo "no venv: cd fetcher && python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'" >&2; exit 1
    fi
    CHROME="${FETCHER_CHROME_PATH:-/Applications/Google Chrome.app}"
    [ -e "$CHROME" ] || [ -n "${FETCHER_CHROME_PATH:-}" ] || { echo "Google Chrome not found in /Applications" >&2; exit 1; }
    # own session / process group, no inherited stdin or pipes: killing the calling shell (or a `| tail` waiting on it) must not take the fetcher down or hang
    (cd "$ROOT/fetcher" && set -m && nohup "$PY" -m fetcher </dev/null >>"$LOG" 2>&1 3>&- 4>&- & echo $! >"$PIDFILE") </dev/null
    for _ in $(seq 1 20); do healthy && {
      lsof -nP -iTCP:"${FETCHER_PORT:-8110}" -sTCP:LISTEN -t 2>/dev/null | head -1 >"$PIDFILE" || true
      echo "fetcher up at $URL (log: $LOG)"; exit 0; }; sleep 0.5; done
    echo "fetcher did not become healthy; see $LOG" >&2; exit 1 ;;
  stop)
    # the process listening on the port is the real fetcher; the pidfile can hold a stale / wrapper PID
    PORT="${FETCHER_PORT:-8110}"
    PID="$(lsof -nP -iTCP:"$PORT" -sTCP:LISTEN -t 2>/dev/null | head -1 || true)"
    if [ -z "$PID" ] && [ -f "$PIDFILE" ]; then
      PID="$(cat "$PIDFILE")"; kill -0 "$PID" 2>/dev/null || PID=""
    fi
    if [ -n "$PID" ] && kill "$PID" 2>/dev/null; then
      for _ in $(seq 1 40); do healthy || break; sleep 0.25; done
      if healthy; then echo "fetcher still answering after kill $PID" >&2; exit 1; fi
      echo stopped
    else echo "not running"; fi
    rm -f "$PIDFILE" ;;
  restart) "$0" stop; for _ in $(seq 1 40); do healthy || break; sleep 0.25; done; exec "$0" start ;;
  status)
    if healthy; then echo "up: $(curl -fsS -m 2 "$URL/status")"; else echo "down"; exit 1; fi ;;
  logs) tail -n 50 "$LOG" ;;
  *) echo "usage: $0 [start|stop|restart|status|logs]" >&2; exit 2 ;;
esac
