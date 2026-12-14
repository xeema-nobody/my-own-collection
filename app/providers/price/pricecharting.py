"""PriceCharting adapter. Grades are company-agnostic buckets (G1..G9, G9.5) except 10s, which are
per company (PSA10, CGC10, BGS10Black ...). Last verified against tests/fixtures: 2026-10-27."""
import json
import re
from datetime import date, datetime, timezone
from urllib.parse import quote_plus, urljoin

from bs4 import BeautifulSoup

from app.core.time import utcnow
from app.providers.fetcher import FetcherClient
from app.providers.price import PricePoint
from app.providers.price.base import (
    GRADER_RE,
    JAPANESE_RE,
    AdapterResult,
    Candidate,
    Sale,
    grade_from_title,
    parse_money,
    sold_points,
)
from app.providers.price.match import language_of, search_name, variant_candidates
from app.providers.price.resolve import find_product, safe_fetch

SOURCE = "pricecharting"
BASE = "https://www.pricecharting.com"
CHART_RE = re.compile(r"VGPC\.chart_data\s*=\s*(\{.*?\});", re.S)
POP_RE = re.compile(r"VGPC\.pop_data\s*=\s*(\{.*?\});", re.S)
POP_GRADERS = ("PSA", "BGS", "CGC", "SGC", "ACE")


def search_url(card: dict) -> str:
    if card.get("kind") == "sealed":   # 'pokemon obsidian flames booster box': title = type, console = 'Pokemon <set>'
        return f"{BASE}/search-products?type=prices&q={quote_plus('pokemon ' + card['name'])}"
    q = f"{search_name(card['name'])} {card['number']} {(card.get('set') or {}).get('name') or ''}".strip()
    return f"{BASE}/search-products?type=prices&q={quote_plus(q)}"


def parse_search(html: str) -> list[Candidate]:
    out = []
    for row in BeautifulSoup(html, "html.parser").select("table#games_table tr[data-product]"):
        a = row.select_one("td.title a[href]")
        if a is None:
            continue
        title = a.get_text(" ", strip=True)
        name, _, number = title.rpartition("#")
        console = row.select_one(".console-in-title a")
        set_name = console.get_text(" ", strip=True) if console else ""
        out.append(Candidate(url=urljoin(BASE, a["href"]), title=title, name=(name or title).strip(),
                             set_name=set_name, number=number.strip(),
                             language=language_of(set_name)))
    return out


def grade_key_for_label(label: str) -> str | None:
    label = label.strip()
    if label == "Ungraded":
        return "raw"
    m = re.fullmatch(r"Grade (\d(?:\.5)?)", label)
    if m:
        return f"G{m.group(1)}"
    return grade_from_title(label) if GRADER_RE.fullmatch(label) else None


def parse_prices(html: str, url: str) -> list[PricePoint]:
    out: list[PricePoint] = []
    fp = BeautifulSoup(html, "html.parser").select_one("#full-prices")
    for tr in (fp.select("tr") if fp else []):
        tds = tr.find_all("td")
        if len(tds) != 2:
            continue
        key, cents = grade_key_for_label(tds[0].get_text(strip=True)), parse_money(tds[1].get_text())
        if key and cents is not None:
            out.append({"source": SOURCE, "kind": "market", "grade_key": key, "variant": None,
                        "currency": "USD", "as_of": None, "market": cents, "low": None, "avg": None,
                        "high": None, "sample_size": None, "url": url})
    return out


def parse_sales(html: str) -> list[Sale]:
    """Sold rows (eBay/TCGplayer). Japanese listings are dropped: PriceCharting mixes them in."""
    sales, seen = [], set()
    for tr in BeautifulSoup(html, "html.parser").select("tr[id^=ebay-], tr[id^=tcgplayer-]"):
        lid = tr["id"]
        date_td, title_td = tr.select_one("td.date"), tr.select_one("td.title")
        price = tr.select_one("td.numeric .js-price")
        if lid in seen or not (date_td and title_td and price):
            continue
        title = title_td.get_text(" ", strip=True)
        cents = parse_money(price.get_text())
        if cents is None or JAPANESE_RE.search(title):
            continue
        seen.add(lid)
        sales.append(Sale(SOURCE, lid, grade_from_title(title), cents, "USD",
                          date.fromisoformat(date_td.get_text(strip=True)), title))
    return sales


def parse_chart(html: str) -> list[tuple[date, int]]:
    """Monthly ungraded history (free chart seed)."""
    m = CHART_RE.search(html)
    if not m:
        return []
    try:
        series = json.loads(m.group(1)).get("used") or []
    except ValueError:
        return []
    return [(datetime.fromtimestamp(ms / 1000, timezone.utc).date(), int(c)) for ms, c in series if c]


def parse_pop(html: str) -> dict[str, dict[str, int]]:
    """Population report: `{"PSA": {"1": n, ..., "10": n}}`. One list of ten counts (grades 1..10 ascending)
    per grader; unknown graders, wrong length and non-int / negative values are skipped. Never raises."""
    m = POP_RE.search(html or "")
    if not m:
        return {}
    try:
        data = json.loads(m.group(1))
    except ValueError:
        return {}
    out: dict[str, dict[str, int]] = {}
    for key, arr in (data.items() if isinstance(data, dict) else []):
        company = str(key).upper()
        if (company not in POP_GRADERS or not isinstance(arr, list) or len(arr) != 10
                or any(type(n) is not int or n < 0 for n in arr)):
            continue
        out[company] = {str(g): n for g, n in enumerate(arr, 1)}
    return out


def parse_product(html: str, url: str, today: date) -> AdapterResult:
    sales = parse_sales(html)
    points = parse_prices(html, url) + sold_points(sales, SOURCE, today, url)
    return AdapterResult("ok" if points else "not_found", points=points, sales=sales, url=url,
                         chart=parse_chart(html), pop=parse_pop(html), detail=None if points else "no prices on page")


async def discover_variants(card: dict, client: FetcherClient) -> dict[str, str] | None:
    """One search page -> `{variant: url}` of the tagged prints of this card; None when the page could not be read.
    Used by the card's "Find variants" action (Step 16B); normal fetches get it for free when they search."""
    r = await safe_fetch(client, "pricecharting", search_url(card))
    return None if isinstance(r, AdapterResult) else variant_candidates(card, parse_search(r.html))


class PriceChartingProvider:
    """Base print always; Reverse / Poke Ball / Master Ball pages only for variants the user owns or wishlists
    (`card["_wanted_variants"]`, set by the fetch job) so page loads stay flat. Discovery (Step 16B) reads the search page once
    per card: `card["_variants_known"]` (dict, set by the job when discovery already ran) skips it."""
    source, site = SOURCE, "pricecharting"

    async def fetch(self, card: dict, client: FetcherClient, known_url: str | None = None,
                    today: date | None = None) -> AdapterResult:
        seen: list = []

        def parse(html: str):
            seen.extend(parse_search(html))
            return seen

        s_url = search_url(card)
        url, fail = await find_product(card, client, self.site, s_url, parse, known_url, product_marker="/game/")
        if fail:
            return fail
        r = await safe_fetch(client, self.site, url)
        if isinstance(r, AdapterResult):
            return r
        res = parse_product(r.html, url, today or utcnow().date())
        known = card.get("_variants_known")
        if known is None and known_url and card.get("_wanted_variants"):   # matched earlier, a variant is wanted: search once
            sr = await safe_fetch(client, self.site, s_url)
            if not isinstance(sr, AdapterResult):
                seen.extend(parse_search(sr.html))
                known = {}
        found = variant_candidates(card, seen) if seen else {}
        if known is not None or seen or not known_url:
            res.variants = {**(known or {}), **found}
            res.variants_checked = known is not None or bool(seen) or not known_url
        wanted = [v for v in (card.get("_wanted_variants") or []) if v in res.variants]
        for v in wanted:
            vr = await safe_fetch(client, self.site, res.variants[v])
            if isinstance(vr, AdapterResult):
                continue                          # that variant is unavailable now; the base price is unaffected
            for p in parse_prices(vr.html, res.variants[v]):
                res.points.append({**p, "variant": v})
        return res
