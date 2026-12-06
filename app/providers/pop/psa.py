"""PSA population report (`psacard.com/pop/tcg-cards/...`). Read in the user's own Chrome through the extension (the
report is behind Cloudflare / the user's session); the extension sends the rendered table, this module parses it.
Pages: category (one row per year) -> year (one row per set, `table#tableSets`) -> set (one row per print,
`table#tablePSA`). Fixtures: tests/fixtures/pop/psa_*.html (research: docs/grading-pop-sources.md). Never raises."""
import re
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from app.providers.pop.base import card_number, to_int

BASE = "https://www.psacard.com"
CATEGORY_URL = f"{BASE}/pop/tcg-cards/156940"
HOST_OK = ("www.psacard.com", "psacard.com")
GRADE_COLS = ("Auth", "1", "1.5", "2", "3", "4", "5", "6", "7", "8", "9", "10", "Total")
LANG_WORDS = {"japanese", "korean", "french", "german", "italian", "spanish", "portuguese", "thai", "indonesian",
              "chinese", "traditional", "simplified", "dutch", "polish", "russian"}


def valid_set_url(url: str) -> bool:
    from urllib.parse import urlparse
    u = urlparse(url or "")
    return u.scheme == "https" and (u.hostname or "").lower() in HOST_OK and bool(re.match(r"^/pop/tcg-cards/[^/]+/[^/]+/\d+/?$", u.path))


def _abs(href: str) -> str:
    return urljoin(BASE, href)


def parse_years(html: str) -> list[dict]:
    """Category page -> `[{"year": "2023", "url": ...}]` (rows without a link are skipped)."""
    out = []
    for a in BeautifulSoup(html or "", "html.parser").select("table a[href]"):
        if re.match(r"^/pop/tcg-cards/[^/]+/\d+$", a["href"]):
            out.append({"year": " ".join(a.get_text().split()), "url": _abs(a["href"])})
    return out


def parse_year_sets(html: str) -> list[dict]:
    """Year page -> `[{"name": "Pokemon Mew EN-151", "url": ..., "total": 860432}]`."""
    out = []
    for tr in BeautifulSoup(html or "", "html.parser").select("table tbody tr"):
        a = tr.select_one("a[href*='/pop/tcg-cards/']")
        if not a or not re.search(r"/\d+/?$", a["href"]):
            continue
        cells = [td.find("div").get_text() if td.find("div") else td.get_text() for td in tr.find_all("td")]
        out.append({"name": " ".join(a.get_text().split()), "url": _abs(a["href"]), "total": to_int(cells[-1]) if cells else None})
    return out


def english_set_code(name: str) -> tuple[str, str] | None:
    """`Pokemon Mew EN-151` -> ("mew", "151"); `Pokemon Japanese Sv2a-...` and other languages -> None."""
    m = re.match(r"^Pokemon\s+([A-Za-z0-9.]+)\s+EN-(.+)$", name.strip(), re.I)
    if not m or m[1].lower() in LANG_WORDS:
        return None
    return m[1].lower(), m[2].strip()


def find_sets(sets: list[dict], set_name: str, code: str | None, norm) -> list[dict]:
    """English PSA sets that are ours: printed code equal (`Pokemon <CODE> EN-...`) and/or name after `EN-` equal.
    Both = best. Several or none = the caller asks the user."""
    scored = []
    for s in sets:
        parsed = english_set_code(s["name"])
        if not parsed:
            continue
        c, n = parsed
        score = (2 if code and c == code.lower() else 0) + (2 if norm(n) == norm(set_name) else 0)
        if score:
            scored.append((score, s))
    if not scored:
        return []
    best = max(sc for sc, _ in scored)
    return [s for sc, s in scored if sc == best]


def parse_set_page(html: str) -> dict:
    """Set page -> `{"rows": [...]}`. Row: number, name, variant (the text after the name: rarity or `Reverse Holo`,
    `Best Buy Exclusive`), `pop` = grades 1..10 (the first div of each column = plain grade, never the `+` or `Q` lines),
    `total`, `half` (1.5), `auth`. `pop["10"]` = PSA 10. The TOTAL POPULATION row is skipped."""
    t = BeautifulSoup(html or "", "html.parser").select_one("table#tablePSA")
    if t is None:
        return {"rows": []}
    heads = [" ".join(th.get_text().split()) for th in t.select("thead th")]
    first_grade = heads.index("Auth") if "Auth" in heads else 4
    rows = []
    for tr in t.select("tbody tr"):
        tds = tr.find_all("td", recursive=False)
        if len(tds) < first_grade + len(GRADE_COLS):
            continue
        no = tds[1].get_text().strip()
        strong = tds[2].find("strong")
        if not no or not strong:
            continue
        for junk in tds[2].select("a"):
            junk.decompose()
        name = " ".join(strong.get_text().split())
        strong.decompose()
        variant = " ".join(tds[2].get_text(" ").split())
        vals = {}
        for i, col in enumerate(GRADE_COLS):
            d = tds[first_grade + i].find("div")
            vals[col] = to_int(d.get_text()) if d else 0
        rows.append({"number": card_number(no), "printed": no, "name": name, "variant": variant, "total": vals["Total"],
                     "pop": {str(g): vals[str(g)] for g in range(1, 11)}, "half": {"1.5": vals["1.5"]}, "auth": vals["Auth"]})
    return {"rows": rows}
