"""scripts/moc-workers.sh (Step 17E): worker counts follow the free RAM of the Docker VM (numbers injected here)."""
import subprocess
from pathlib import Path

import pytest

SH = Path(__file__).resolve().parent.parent / "scripts" / "moc-workers.sh"


def _sh(body: str, **env) -> str:
    r = subprocess.run(["bash", "-c", f'. "{SH}"; {body}'], env={"PATH": "/usr/bin:/bin:/usr/local/bin", **env}, capture_output=True, text=True, timeout=20)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.mark.parametrize("free,expected", [(4000, "4"), (1536, "4"), (1535, "2"), (800, "2"), (799, "0"), (0, "0")])
def test_backend_workers_follow_free_ram(free, expected):
    assert _sh(f"moc_workers_be 99 {free}") == expected


@pytest.mark.parametrize("files", [1, 3, 4])
def test_small_selection_is_always_serial(files):
    assert _sh(f"moc_workers_be {files} 9000") == "0"


def test_five_files_use_the_ram_rule():
    assert _sh("moc_workers_be 5 2000") == "4"


@pytest.mark.parametrize("free,expected", [(4000, "2"), (800, "2"), (799, "1"), (0, "1")])
def test_vitest_workers(free, expected):
    assert _sh(f"moc_workers_fe {free}") == expected


def test_free_ram_can_be_injected():
    assert _sh("moc_free_mb", MOC_FREE_MB="1234") == "1234"


def test_gb_label():
    assert _sh("moc_gb 1946") == "1.9"


def test_docker_stats_units_are_summed(tmp_path):
    """A fake `docker` prints MemUsage lines in mixed units: free = total - sum."""
    fake = tmp_path / "docker"
    fake.write_text('#!/bin/sh\nif [ "$1" = info ]; then echo 4294967296; else printf "%s\\n" "512MiB / 3.8GiB" "1GiB / 3.8GiB" "1024KiB / 3.8GiB"; fi\n')
    fake.chmod(0o755)
    # 4096 MB total - (512 + 1024 + 1) = 2559
    assert _sh("moc_free_mb", PATH=f"{tmp_path}:/usr/bin:/bin") == "2559"
