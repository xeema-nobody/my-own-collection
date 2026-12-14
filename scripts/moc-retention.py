#!/usr/bin/env python3
"""Backup retention (grandfather-father): which archives to delete.
Usage: moc-retention.py <dir> [daily=5] [weekly=5] [--delete]
Keeps, among files named moc-YYYYmmdd-HHMMSS.archive.gz:
  - the newest archive of each of the last `daily` days that have one,
  - the newest archive of each of the last `weekly` completed ISO weeks (the current week is covered by the daily set),
  - always the very newest archive.
Everything else matching the pattern is listed (one path per line), and removed with --delete. Other files are never touched."""
import re
import sys
from datetime import datetime
from pathlib import Path

PAT = re.compile(r"^moc-(\d{8})-(\d{6})\.archive\.gz$")


def plan(names, daily=5, weekly=5):
    """names -> (keep, drop) lists, newest first."""
    stamped = sorted(((datetime.strptime(m.group(1) + m.group(2), "%Y%m%d%H%M%S"), n) for n in names if (m := PAT.match(n))), reverse=True)
    keep: set[str] = set()
    days: list = []
    weeks: list = []
    cur_week = None
    for ts, n in stamped:
        if cur_week is None:
            cur_week = ts.isocalendar()[:2]   # the week of the newest archive stands in for "now"
            keep.add(n)
        d, w = ts.date(), ts.isocalendar()[:2]
        if d not in days and len(days) < daily:
            days.append(d); keep.add(n)
        if w != cur_week and w not in weeks and len(weeks) < weekly:
            weeks.append(w); keep.add(n)
    return [n for _, n in stamped if n in keep], [n for _, n in stamped if n not in keep]


def main(argv):
    args = [a for a in argv if a != "--delete"]
    folder = Path(args[0])
    daily = int(args[1]) if len(args) > 1 else 5
    weekly = int(args[2]) if len(args) > 2 else 5
    _, drop = plan([p.name for p in folder.iterdir()], daily, weekly)
    for n in drop:
        print(folder / n)
        if "--delete" in argv:
            (folder / n).unlink()


if __name__ == "__main__":
    main(sys.argv[1:])
