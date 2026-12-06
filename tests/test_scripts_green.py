"""scripts/moc-green.sh (Step 17D): the pre-commit hook remembers content it already verified."""
import subprocess
from pathlib import Path

GREEN_SH = Path(__file__).resolve().parent.parent / "scripts" / "moc-green.sh"


def _run(tmp_path, body: str) -> str:
    r = subprocess.run(["bash", "-c", f'. "{GREEN_SH}"; {body}'], env={"MOC_GREEN_FILE": str(tmp_path / "green"), "PATH": "/usr/bin:/bin:/usr/local/bin"},
                       capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_unknown_hash_is_not_green(tmp_path):
    assert _run(tmp_path, 'moc_green_hit web abc && echo hit || echo miss') == "miss"


def test_marked_hash_is_green_until_it_changes(tmp_path):
    _run(tmp_path, "moc_green_mark web h1")
    assert _run(tmp_path, 'moc_green_hit web h1 && echo hit || echo miss') == "hit"
    assert _run(tmp_path, 'moc_green_hit web h2 && echo hit || echo miss') == "miss"
    assert _run(tmp_path, 'moc_green_hit be h1 && echo hit || echo miss') == "miss"   # kinds are separate


def test_new_mark_replaces_the_old_one_of_its_kind_only(tmp_path):
    _run(tmp_path, "moc_green_mark web h1; moc_green_mark be b1; moc_green_mark web h2")
    assert (tmp_path / "green").read_text().split("\n")[:-1] == ["be b1", "web h2"]


def test_hash_depends_on_content():
    out = lambda s: subprocess.run(["bash", "-c", f'. "{GREEN_SH}"; printf %s "{s}" | moc_hash'], capture_output=True, text=True).stdout.strip()
    assert out("a") == out("a") and out("a") != out("b") and len(out("a")) == 64
