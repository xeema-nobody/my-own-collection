"""scripts/moc-retention.py: last 5 days (newest per day) + last 5 completed weeks (newest per week), other files untouched."""
import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("moc_retention", Path(__file__).resolve().parent.parent / "scripts" / "moc-retention.py")
mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(mod)


def name(d, t="053000"):
    return f"moc-{d}-{t}.archive.gz"


def test_one_per_day_for_five_days_and_one_per_week_for_five_weeks():
    # daily archives for 60 days ending Monday 2026-12-14
    from datetime import date, timedelta
    files = [name((date(2026, 12, 14) - timedelta(days=i)).strftime("%Y%m%d")) for i in range(60)]
    keep, drop = mod.plan(files)
    days = {n[4:12] for n in keep}
    assert {"20261214", "20261213", "20261212", "20261211", "20261210"} <= days    # last 5 days
    weekly = days - {"20261214", "20261213", "20261212", "20261211", "20261210"}
    assert weekly == {"20261206", "20261129", "20261122", "20261115"}  # Sundays; week 50 (Dec 13) is already a daily one: 5 completed weeks
    assert len(keep) + len(drop) == 60 and len(keep) == 9


def test_two_archives_a_day_keep_the_newest_and_foreign_files_are_ignored():
    files = [name("20261214", "181345"), name("20261214", "054043"), "notes.txt", "moc-latest.bak"]
    keep, drop = mod.plan(files)
    assert keep == [name("20261214", "181345")] and drop == [name("20261214", "054043")]


def test_empty_and_single():
    assert mod.plan([]) == ([], [])
    assert mod.plan([name("20261201")]) == ([name("20261201")], [])


def test_delete_flag_removes_only_dropped(tmp_path):
    for n in (name("20261214", "181345"), name("20261214", "054043"), "keep.txt"):
        (tmp_path / n).write_text("x")
    mod.main([str(tmp_path), "5", "5", "--delete"])
    assert sorted(p.name for p in tmp_path.iterdir()) == ["keep.txt", name("20261214", "181345")]
