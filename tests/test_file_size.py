"""Size guard (Step 24I): no backend file above 600 lines, no front-end page / component above 350. The allow-lists may only shrink."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BACKEND_MAX = 600
FRONT_MAX = 350

# file -> lines at the time of the guard; remove an entry when the file is split. Never add one.
ALLOWED_BACKEND: dict[str, int] = {}
ALLOWED_FRONT: dict[str, int] = {}


def lines(p: Path) -> int:
    return len(p.read_text().splitlines())


def test_backend_files_stay_under_the_limit():
    big = {p.relative_to(ROOT).as_posix(): lines(p) for p in (ROOT / "app").rglob("*.py") if lines(p) > BACKEND_MAX}
    grown = {f: n for f, n in big.items() if n > ALLOWED_BACKEND.get(f, BACKEND_MAX)}
    assert not grown, f"split these (limit {BACKEND_MAX}): {grown}"


def test_front_end_pages_and_components_stay_under_the_limit():
    web = ROOT / "web" / "src"
    if not web.exists():       # the test image only carries the backend
        return
    files = [p for d in ("pages", "components") for p in (web / d).rglob("*.tsx") if ".test." not in p.name]
    big = {p.relative_to(ROOT).as_posix(): lines(p) for p in files if lines(p) > FRONT_MAX}
    grown = {f: n for f, n in big.items() if n > ALLOWED_FRONT.get(f, FRONT_MAX)}
    assert not grown, f"split these (limit {FRONT_MAX}): {grown}"


def test_allow_lists_only_name_files_that_still_exceed():
    for allowed, limit in ((ALLOWED_BACKEND, BACKEND_MAX), (ALLOWED_FRONT, FRONT_MAX)):
        for rel, n in allowed.items():
            assert (ROOT / rel).exists() and lines(ROOT / rel) > limit, f"{rel} is back under the limit: remove it from the allow-list"
