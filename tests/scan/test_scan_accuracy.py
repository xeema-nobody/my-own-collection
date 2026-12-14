"""Local OCR accuracy on real phone photos. The photos are private and git-ignored (tests/private/scan_samples/ with
a labels.json of file -> {name, number, total}; a bare string is just the name); without them this module is skipped, so CI and fresh clones pass.
Run with `-s` to see the hit rate. Card names come from the labels plus decoys (no database needed).

Slow, so made practical without touching the algorithm or the thresholds:
- photos are read concurrently (bounded by the CPU count, env SCAN_ACCURACY_WORKERS);
- each result is cached in tests/private/.ocr_cache (git-ignored) keyed by (file hash, code version = hash of the scan
  service, the OCR provider, the decoys / label names and `tesseract --version`): an unchanged re-run is instant;
- env SCAN_ACCURACY_SAMPLE=N runs an evenly spread subset of N photos; SCAN_ACCURACY_NO_CACHE=1 ignores the cache;
- progress goes to the terminal (capsys disabled) and the module has its own 30 min timeout."""
import asyncio
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from app.providers.ocr.tesseract import TesseractOcr
from app.services.scan import scan

DIR = Path(__file__).resolve().parents[1] / "private" / "scan_samples"
_RAW = json.loads((DIR / "labels.json").read_text()) if (DIR / "labels.json").exists() else {}
LABELS = {f: (v if isinstance(v, dict) else {"name": v}) for f, v in _RAW.items()}
DECOYS = ["lampent", "litwick", "drakloak", "dreepy", "poliwhirl", "poliwrath", "pikachu v", "ferrothorn", "iris",
          "clive", "grant", "barry", "piers", "lisia", "choy", "ralts", "tulip", "eevee", "charizard"]
MIN_HIT_RATE = 0.8
MIN_NUMBER_RATE = 0.8  # collector number read right (measured 14/15 on the first set)

pytestmark = [pytest.mark.skipif(not LABELS or not shutil.which("tesseract"), reason="no private photos / tesseract"),
              pytest.mark.timeout(1800)]

@pytest.fixture(autouse=True)
def one_tesseract_thread(monkeypatch):
    """Concurrency comes from running several photos at once; each tesseract process stays single-threaded.
    The provider's module-level `_slots = asyncio.Semaphore(2)` (a production guard) would cap this at 2 and, once
    contended, stays bound to the FIRST test's event loop ("bound to a different event loop" in the second test, which then
    hung the run). Each test gets a fresh one sized to WORKERS, bound to its own loop."""
    from app.providers.ocr import tesseract
    monkeypatch.setenv("OMP_THREAD_LIMIT", "1")
    monkeypatch.setattr(tesseract, "_slots", asyncio.Semaphore(WORKERS))


CACHE_DIR = DIR.parent / ".ocr_cache"
ROOT = Path(__file__).resolve().parents[2]
WORKERS = int(os.environ.get("SCAN_ACCURACY_WORKERS", os.cpu_count() or 2))


def _sample(items: dict) -> dict:
    n = int(os.environ.get("SCAN_ACCURACY_SAMPLE", 0))
    keys = sorted(items)
    if n and n < len(keys):
        keys = [keys[int(i * len(keys) / n)] for i in range(n)]
    return {k: items[k] for k in keys}


def _code_version() -> str:
    h = hashlib.sha256()
    for f in ("app/services/scan/scan.py", "app/providers/ocr/tesseract.py"):
        h.update((ROOT / f).read_bytes())
    h.update(json.dumps([DECOYS, sorted({v["name"] for v in LABELS.values()})]).encode())
    h.update(subprocess.run(["tesseract", "--version"], capture_output=True, text=True).stdout.encode())
    return h.hexdigest()[:16]


async def _cached(kind: str, fname: str, compute):
    """compute() result (JSON-able) cached per (kind, file hash, code version)."""
    data = (DIR / fname).read_bytes()
    key = hashlib.sha256(data).hexdigest()[:20] + "-" + _code_version()
    path = CACHE_DIR / f"{kind}-{key}.json"
    if path.exists() and not os.environ.get("SCAN_ACCURACY_NO_CACHE"):
        return json.loads(path.read_text())
    result = await compute(data)
    CACHE_DIR.mkdir(exist_ok=True)
    path.write_text(json.dumps(result))
    return result


async def _map_concurrently(items, fn, label: str, capsys):
    """Run fn(item) for all items, at most WORKERS at a time, printing progress."""
    sem, done, out = asyncio.Semaphore(WORKERS), 0, {}

    async def one(item):
        nonlocal done
        async with sem:
            out[item] = await fn(item)
        done += 1
        with capsys.disabled():
            print(f"\r{label}: {done}/{len(items)}", end="", flush=True)
    async with asyncio.TaskGroup() as tg:     # a failure cancels the sibling photos instead of leaving them running
        for i in items:
            tg.create_task(one(i))
    return out


class NamesDb:
    class cards:  # noqa: N801
        @staticmethod
        async def distinct(*_a, **_k):
            return sorted({v['name'] for v in LABELS.values()} | set(DECOYS) | {"dragapult", "dragapult v", "chandelure v"})


async def test_hit_rate_on_real_photos(capsys):
    scan.reset_names_cache()
    labels = _sample(LABELS)

    async def found_names(fname):
        async def compute(data):
            _, matches = await scan.read_until_match(NamesDb, TesseractOcr(), data)
            found = {n for n, _ in matches}
            found |= {n for n, _ in scan.with_suffix_variants(await NamesDb.cards.distinct(), [(m, 1.0) for m in found])}
            return sorted(found)
        return set(await _cached("names", fname, compute))

    results = await _map_concurrently(list(labels), found_names, "scan OCR names", capsys)
    hits, misses = 0, []
    for fname, label in labels.items():
        if label["name"] in results[fname]:
            hits += 1
        else:
            misses.append((fname, label["name"], sorted(results[fname])))
    rate = hits / len(labels)
    with capsys.disabled():
        print(f"\nscan OCR hit rate: {hits}/{len(labels)} = {rate:.0%}; misses: {misses}")
    scan.reset_names_cache()
    assert rate >= MIN_HIT_RATE


async def test_collector_number_read_rate_on_real_photos(capsys):
    labelled = _sample({f: v for f, v in LABELS.items() if v.get("number")})
    if not labelled:
        pytest.skip("no numbers in labels.json")

    async def number(fname):
        async def compute(data):
            return (await TesseractOcr().read_fields(data)).number
        return await _cached("number", fname, compute)

    results = await _map_concurrently(list(labelled), number, "scan OCR numbers", capsys)
    hits, misses = 0, []
    for fname, label in labelled.items():
        if results[fname] == str(label["number"]).lstrip("0"):
            hits += 1
        else:
            misses.append((fname, label["number"], results[fname]))
    rate = hits / len(labelled)
    with capsys.disabled():
        print(f"\ncollector number read rate: {hits}/{len(labelled)} = {rate:.0%}; misses: {misses}")
    assert rate >= MIN_NUMBER_RATE
