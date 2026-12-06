"""scripts/moc-lock.sh (Step 17B): one test run at a time, stale locks of dead PIDs are cleaned, no permanent lock."""
import os
import signal
import subprocess
import time
from pathlib import Path

LOCK_SH = Path(__file__).resolve().parent.parent / "scripts" / "moc-lock.sh"


def _sh(lock_dir: Path, body: str, **env) -> subprocess.Popen:
    e = {**os.environ, "MOC_LOCK_DIR": str(lock_dir), **env}
    e.pop("MOC_TEST_LOCK_HELD", None)
    e.pop("MOC_TEST_NOLOCK", None)
    return subprocess.Popen(["bash", "-c", f'. "{LOCK_SH}"; moc_lock; {body}'], env=e,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def test_lock_released_on_normal_exit(tmp_path):
    d = tmp_path / "l"
    p = _sh(d, "echo ran")
    out, _ = p.communicate(timeout=20)
    assert p.returncode == 0 and "ran" in out
    assert not d.exists()


def test_second_run_waits_for_the_first(tmp_path):
    d = tmp_path / "l"
    first = _sh(d, "sleep 5")
    for _ in range(50):
        if (d / "pid").exists():
            break
        time.sleep(0.1)
    t0 = time.time()
    second = _sh(d, "echo second")
    out, err = second.communicate(timeout=30)
    assert "waiting for test run PID" in err and str(first.pid) in err
    assert "second" in out and time.time() - t0 >= 2
    first.wait(timeout=20)
    assert not d.exists()


def test_stale_lock_of_dead_pid_is_removed(tmp_path):
    d = tmp_path / "l"
    d.mkdir()
    (d / "pid").write_text("999999")   # no such process
    p = _sh(d, "echo ok")
    out, _ = p.communicate(timeout=20)
    assert p.returncode == 0 and "ok" in out


def test_killed_holder_leaves_no_permanent_lock(tmp_path):
    d = tmp_path / "l"
    first = _sh(d, "sleep 30")
    for _ in range(50):
        if (d / "pid").exists():
            break
        time.sleep(0.1)
    first.send_signal(signal.SIGKILL)   # trap cannot run: the lock stays, but its PID is dead
    first.wait(timeout=10)
    p = _sh(d, "echo after")
    out, _ = p.communicate(timeout=20)
    assert p.returncode == 0 and "after" in out and not d.exists()


def test_held_flag_and_nolock_skip(tmp_path):
    d = tmp_path / "l"
    d.mkdir()
    (d / "pid").write_text(str(os.getpid()))   # alive holder
    for env in ({"MOC_TEST_LOCK_HELD": "1"}, {"MOC_TEST_NOLOCK": "1"}):
        e = {**os.environ, "MOC_LOCK_DIR": str(d), **env}
        r = subprocess.run(["bash", "-c", f'. "{LOCK_SH}"; moc_lock; echo through'], env=e, capture_output=True, text=True, timeout=10)
        assert r.returncode == 0 and "through" in r.stdout
    assert d.exists()   # untouched


def test_gives_up_after_wait_limit(tmp_path):
    d = tmp_path / "l"
    d.mkdir()
    (d / "pid").write_text(str(os.getpid()))
    p = _sh(d, "echo never", MOC_LOCK_WAIT="2")
    out, err = p.communicate(timeout=20)
    assert p.returncode == 1 and "gave up" in err and "never" not in out
