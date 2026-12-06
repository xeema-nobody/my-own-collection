#!/usr/bin/env bash
# Memory-aware worker counts for scripts/test.sh (Step 17E). RAM, not CPU, is the limit on the shared 3.8 GB Docker VM.
#   free RAM = docker info MemTotal - sum of all containers' MemUsage (docker stats, one call, ~1-2 s)
#   backend (all-type runs, > 4 test files): free >= 1536 MB -> 4 workers, >= 800 -> 2, else serial (0) + warning; <= 4 files: serial
#   vitest maxWorkers: 2, or 1 below 800 MB free
# MOC_TEST_N (backend) / MOC_FE_WORKERS (fe) force a value and skip the measurement; MOC_FREE_MB injects the free RAM (tests).
moc_free_mb() {
  if [ -n "${MOC_FREE_MB:-}" ]; then echo "$MOC_FREE_MB"; return; fi
  local total used
  total="$(docker info --format '{{.MemTotal}}' 2>/dev/null || echo 0)"
  used="$(docker stats --no-stream --format '{{.MemUsage}}' 2>/dev/null | awk '{
      v=$1; u=v; sub(/[0-9.]+/, "", u); sub(/[A-Za-z]+$/, "", v)
      m=1; if (u=="KiB") m=1/1024; else if (u=="MiB") m=1; else if (u=="GiB") m=1024; else if (u=="kB") m=1/1048.576; else if (u=="MB") m=1/1.048576; else if (u=="GB") m=1000/1.048576; else if (u=="B") m=1/1048576
      s+=v*m } END { printf "%d", s }')"
  echo $(( total / 1048576 - ${used:-0} ))
}
moc_workers_be() {   # moc_workers_be <test files> <free_mb>
  if [ "$1" -le 4 ]; then echo 0; elif [ "$2" -ge 1536 ]; then echo 4; elif [ "$2" -ge 800 ]; then echo 2; else echo 0; fi
}
moc_workers_fe() {   # moc_workers_fe <free_mb>
  if [ "$1" -ge 800 ]; then echo 2; else echo 1; fi
}
moc_gb() { awk -v m="$1" 'BEGIN { printf "%.1f", m / 1024 }'; }
