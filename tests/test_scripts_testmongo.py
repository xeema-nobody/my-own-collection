"""scripts/moc-testmongo.sh (Step 24B): the throwaway test mongo is released after a run, lingers, and is never pulled from under a newer run."""
import subprocess
import time
from pathlib import Path

SH = Path(__file__).resolve().parent.parent / "scripts" / "moc-testmongo.sh"


def _run(tmp_path, body, **env):
    log = tmp_path / "docker.log"
    fake = tmp_path / "docker"
    fake.write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n')
    fake.chmod(0o755)
    e = {"PATH": f"{tmp_path}:/usr/bin:/bin", "MOC_TESTMONGO_STAMP": str(tmp_path / "stamp"), "MOC_LOCK_DIR": str(tmp_path / "lock"), **env}
    r = subprocess.run(["bash", "-c", f'. "{SH}"; {body}'], env=e, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return log.read_text() if log.exists() else ""


def test_linger_zero_stops_at_once(tmp_path):
    assert "rm -sf mongo-test" in _run(tmp_path, "moc_testmongo_release", MOC_TEST_LINGER="0")


def test_keep_never_stops(tmp_path):
    assert _run(tmp_path, "moc_testmongo_release", MOC_TEST_KEEP="1", MOC_TEST_LINGER="0") == ""


def test_nolock_runs_never_stop_it(tmp_path):
    assert _run(tmp_path, "moc_testmongo_release", MOC_TEST_NOLOCK="1", MOC_TEST_LINGER="0") == ""


def test_default_linger_does_not_stop_right_away(tmp_path):
    assert _run(tmp_path, "moc_testmongo_release") == ""
    assert (tmp_path / "stamp").exists()


def test_reaper_stops_after_the_linger_when_idle(tmp_path):
    (tmp_path / "stamp").write_text(str(int(time.time()) - 5))
    assert "rm -sf mongo-test" in _run(tmp_path, "moc_testmongo_reap 1")


def test_reaper_leaves_it_when_a_newer_run_happened(tmp_path):
    (tmp_path / "stamp").write_text(str(int(time.time()) + 5))   # stamped by a run that started during the sleep
    assert _run(tmp_path, "moc_testmongo_reap 2") == ""


def test_reaper_leaves_it_while_a_run_holds_the_lock(tmp_path):
    (tmp_path / "stamp").write_text(str(int(time.time()) - 5))
    (tmp_path / "lock").mkdir()
    holder = subprocess.Popen(["sleep", "10"])
    try:
        (tmp_path / "lock" / "pid").write_text(str(holder.pid))
        assert _run(tmp_path, "moc_testmongo_reap 1") == ""
    finally:
        holder.kill()
