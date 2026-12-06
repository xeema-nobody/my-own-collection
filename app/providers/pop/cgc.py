"""CGC population report (`cgccards.com/population-report/tcg/...`). Public, rendered client side: read through the host
fetcher (site `cgc`). Fixtures: tests/fixtures/pop/cgc_*.html (research: docs/grading-pop-sources.md)."""
import re
from urllib.parse import quote, unquote, urljoin

from bs4 import BeautifulSoup

from app.providers.pop.base import card_number, to_int

BASE = "https://www.cgccards.com"
GAME_URL = f"{BASE}/population-report/tcg/pok%C3%A9mon/2/"
WAIT_SELECTOR = "table.ccg-data-table tbody tr"
SET_TEXT = re.compile(r"^(?P<name>.+?) - (?P<code>[A-Za-z0-9.]+) (?P<lang>[A-Z]{2,3}) - (?P<language>\w+)$")
GRADES = ("1", "2", "3", "4", "5", "6", "7", "8", "9", "10")


def set_url(slug_path: str) -> str:
    return urljoin(BASE, quote(unquote(slug_path), safe="/"))


def parse_links(html: str) -> list[dict]:
    """Anchors of a hierarchy page (series list or set list): `{"text", "url", "id", "set"?}`; `set` = {name, code, lang}
    when the text reads `<name> - <CODE> <LANG> - <Language>`. Count links (digits only) are dropped, duplicates merged."""
    out, seen = [], set()
    for a in BeautifulSoup(html or "", "html.parser").find_all("a", href=True):
        href, text = a["href"], " ".join(a.get_text().split())
        m = re.search(r"/population-report/tcg/.+?/(\d+)/?$", href)
        if not m or not text or text.replace(",", "").isdigit() or href in seen:
            continue
        seen.add(href)
        d = {"text": text, "url": set_url(href), "id": m.group(1)}
        s = SET_TEXT.match(text)
        if s:
            d["set"] = {"name": s["name"], "code": s["code"], "lang": s["lang"]}
        out.append(d)
    return out


def _header(table) -> list[str]:
    return [" ".join(th.get_text().split()) for th in table.find_all("th")]


def parse_set_page(html: str) -> dict:
    """One 50-row slice of a set page -> `{"rows": [...]}`; `[]` rows when the tables are missing (end of the set).
    Left table = number / name + variant / total, right table = the grade columns, row for row.
    `pop["10"]` = Gem Mint 10; Perfect 10 / Pristine 10 in `top`; half grades (9.5 ...) are not part of 1..10 and go to `half`."""
    tables = BeautifulSoup(html or "", "html.parser").select("table.ccg-data-table")
    if len(tables) < 2:
        return {"rows": []}
    left, right = tables[0], tables[1]
    heads = _header(right)
    lrows, rrows = left.select("tbody tr"), right.select("tbody tr")
    rows = []
    for lr, rr in zip(lrows, rrows):
        num = lr.select_one(".card-list__cardNumber")
        name = lr.select_one(".card-list__name")
        if not num or not name:
            continue
        cells = [to_int(td.get_text()) for td in rr.find_all("td")]
        by = {h: cells[i] for i, h in enumerate(heads) if i < len(cells) and h}
        full = " ".join(name.get_text().split())
        m = re.match(r"^(.*?)\s*\((\d{4})\)\s*(.*)$", full)
        nm, year, variant = (m[1], m[2], m[3]) if m else (full, None, "")
        tot = lr.select_one(".card-list__totalGraded")
        pop = {g: by.get(g, 0) for g in GRADES[:9]}
        pop["10"] = by.get("Gem Mint 10", 0)
        rows.append({"number": card_number(num.get_text()), "printed": " ".join(num.get_text().split()),
                     "name": nm, "year": year, "variant": variant,
                     "total": to_int(tot.get_text()) if tot else None, "pop": pop,
                     "top": {"perfect": by.get("Perfect 10", 0), "pristine": by.get("Pristine 10", 0)},
                     "half": {"9.5": by.get("Mint+ 9.5", 0), "8.5": by.get("8.5", 0), "7.5": by.get("7.5", 0)}})
    return {"rows": rows}


def page_url(set_url: str, n: int) -> str:
    return set_url if n <= 1 else f"{set_url}?page={n}"


def valid_set_url(url: str) -> bool:
    """A set page the user pastes to confirm a mapping: our host, https, a numeric set id at the end."""
    from urllib.parse import urlparse
    u = urlparse(url or "")
    return (u.scheme == "https" and (u.hostname or "").lower() in ("www.cgccards.com", "cgccards.com")
            and bool(re.search(r"/population-report/tcg/.+/\d+/?$", u.path)))


def find_series(links: list[dict], series_name: str, norm) -> dict | None:
    """The series link whose text equals our set's series (`Scarlet & Violet`), else None."""
    hit = [l for l in links if "set" not in l and norm(l["text"]) == norm(series_name)]
    return hit[0] if len(hit) == 1 else None


def find_sets(links: list[dict], set_name: str, code: str | None, norm) -> list[dict]:
    """English set links that are ours: printed code equal, else name equal. Several = ambiguous (the user confirms)."""
    en = [l for l in links if l.get("set") and l["set"]["lang"] == "EN"]
    by_code = [l for l in en if code and l["set"]["code"].upper() == code.upper()]
    if len(by_code) == 1:
        return by_code
    by_name = [l for l in en if norm(l["set"]["name"]) == norm(set_name)]
    return by_name if by_name else by_code
