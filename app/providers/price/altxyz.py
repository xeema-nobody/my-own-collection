"""alt.xyz adapter: sold listings with per-company grades, anonymous. No product matching step:
the search page is filtered to tiles with the card's number, set and rarity.
Last verified against tests/fixtures: 2026-10-27."""
import re
from datetime import date, datetime, timedelta
from urllib.parse import quote

from bs4 import BeautifulSoup

from app.config import settings
from app.core.time import utcnow
from app.core.variants import SEARCH_WORDS, title_variant
from app.providers.fetcher import FetcherClient
from app.providers.price.base import (
    GRADER_RE,
    AdapterResult,
    Sale,
    grade_from_title,
    parse_money,
    sold_points,
)
from app.providers.price.match import (
    PROMO_PREFIXES,
    STAR,
    _tokens,
    language_of,
    norm,
    promo_number,
    same_number,
    search_name,
    strip_variant,
)
from app.providers.price.resolve import safe_fetch

SOURCE = "altxyz"
BASE = "https://alt.xyz"
SPA_WAIT_MS = 5000
NEXT_PAGE = "Go to next page"   # the list pages client-side (no URL param): the fetcher clicks it in one tab


def search_url(card: dict) -> str:
    # name + number + set only: rarity labels ('Double Rare', 'Rare Holo') are ours, not in alt titles, and
    # a wrong word empties the search. Rarity is still checked on tiles in parse_sold when they name it.
    set_name = ((card.get("set") or {}).get("name") or "").replace(":", " ")
    number = card["number"]
    if promo_number(number):    # promo: alt tiles say '#SWSH294' and the set words only narrow it to nothing
        set_name = ""            # the code alone ('Hisuian Electrode V swsh294') finds them
    parts = [search_name(card["name"]), number, " ".join(set_name.split())]
    if card.get("_variant"):             # a picked print: its words narrow the search ("Raichu 56 Ascended Heroes Poke Ball")
        parts.append(SEARCH_WORDS.get(card["_variant"], ""))
    return f"{BASE}/browse?query={quote(' '.join(p for p in parts if p))}"


def _tile(link):
    """Smallest ancestor of a tile's text link that holds exactly this listing."""
    node = link
    while node.parent is not None and len({a["href"] for a in node.parent.select('a[href$="/sold"]')}) == 1:
        node = node.parent
    return node


GRADER_WORD_RE = re.compile(r"(PSA|BGS|CGC|SGC|TAG|ACE|AGS)\b", re.I)
PRISTINE_RE = re.compile(r"(CGC|TAG|ACE|AGS)\s+PRI(?:STINE)?", re.I)   # alt labels a CGC Pristine 10 "CGC PRI"


def _grade_label(strings: list[str]) -> str | None:
    """Grade key from a tile's slab label, "raw" when the tile has none, None when a slab label is
    unreadable: that tile is skipped, never counted as raw (a slab would inflate the raw price)."""
    for x in strings:
        if GRADER_RE.fullmatch(x):
            return grade_from_title(x)
        if m := PRISTINE_RE.fullmatch(x):
            return f"{m.group(1).upper()}10Pristine"
    return None if any(GRADER_WORD_RE.match(x) for x in strings) else "raw"


def parse_tiles(html: str) -> list[dict]:
    """Raw sold tiles: {id, title, name, number, grade_key, price, sold_on, strings}."""
    out, seen = [], set()
    for a in BeautifulSoup(html, "html.parser").select('a[href^="/itm/"][href$="/sold"]'):
        lid = a["href"].split("/")[2]
        if lid in seen or not a.get_text(strip=True):
            continue
        seen.add(lid)
        s = list(_tile(a).stripped_strings)
        try:
            sold_on = datetime.strptime(s[-1], "%b %d, %Y").date()
        except ValueError:
            continue
        ident = next((x for x in s if "#" in x), "")
        price = next((parse_money(x) for x in s if x.startswith("$")), None)
        grade_key = _grade_label(s[1:])      # s[0] is the listing title
        if price is None or grade_key is None:
            continue
        out.append({"id": lid, "title": s[0], "name": ident.rpartition("#")[0].strip(),
                    "number": ident.rpartition("#")[2].strip(), "grade_key": grade_key,
                    "price": price, "sold_on": sold_on})
    return out


def _set_tokens(text: str) -> set[str]:
    """Set words without promo abbreviations ('SWSH'), plural folded ('Promos' = 'Promo')."""
    return {t.removesuffix("s") for t in _tokens(text) if t not in PROMO_PREFIXES}




def tile_matches(card: dict, t: dict, check_rarity: bool = True) -> bool:
    """Same card and print: number + base name, set tokens and rarity inside the tile title."""
    if not same_number(card["number"], t["number"]):
        return False
    # the star is "Gold Star" in the tile title, not in its name field
    star = STAR in card["name"]
    name = strip_variant(card["name"].replace(STAR, ""))[0]
    if strip_variant(t["name"])[0] != name or star != ("gold star" in norm(t["title"])):
        return False
    if language_of(t["title"]) != (card.get("language") or "en"):
        return False
    # a Poké Ball / Master Ball / Energy / Reverse slab is another print: the base print only takes untagged tiles, a picked print only its own
    if title_variant(t["title"]) != card.get("_variant"):
        return False
    if not _set_tokens((card.get("set") or {}).get("name") or "") <= _set_tokens(t["title"]):
        return False
    rarity = norm(card.get("rarity"))
    return not (check_rarity and rarity) or rarity in norm(t["title"])


def parse_sold(html: str, card: dict) -> list[Sale]:
    tiles = parse_tiles(html)
    # alt titles name the rarity only for some prints ("Hyper Rare"); filter on it only when they do
    rarity = norm(card.get("rarity"))
    check = any(tile_matches(card, t, False) and rarity in norm(t["title"]) for t in tiles)
    return [Sale(SOURCE, t["id"], t["grade_key"], t["price"], "USD", t["sold_on"], t["title"], card.get("_variant"))
            for t in tiles if tile_matches(card, t, check)]


def _stop_paging(tiles: list[dict], seen: set[str], cutoff: date) -> bool:
    """Last page read when it brought nothing new or its oldest listing is outside the window
    (the list is newest first)."""
    new = [t for t in tiles if t["id"] not in seen]
    return not new or min(t["sold_on"] for t in tiles) < cutoff


class AltXyzProvider:
    source, site = SOURCE, "altxyz"

    async def fetch(self, card: dict, client: FetcherClient, known_url: str | None = None,
                    today: date | None = None) -> AdapterResult:
        url = known_url or search_url(card)
        today = today or utcnow().date()
        cutoff = today - timedelta(days=settings.altxyz_max_age_days)
        sales: list[Sale] = []
        seen: set[str] = set()
        r = await safe_fetch(client, self.site, url, wait_selector='a[href^="/itm/"]',   # SPA hydrated
                             click_text="Sold listings", pages=max(settings.altxyz_max_pages, 1),
                             next_label=NEXT_PAGE, wait_ms=SPA_WAIT_MS)
        if isinstance(r, AdapterResult):
            if "wait_for_selector" in (r.detail or ""):    # no sold tile ever rendered: nothing sold
                return AdapterResult("not_found", url=url, detail="no sold listings for this search")
            return r
        for html in r.htmls or [r.html]:    # old fetcher: no htmls, first page only
            tiles = parse_tiles(html)
            fresh = [s for s in parse_sold(html, card) if s.listing_id not in seen]
            sales += [s for s in fresh if s.sold_on >= cutoff]
            stop = _stop_paging(tiles, seen, cutoff)
            seen |= {t["id"] for t in tiles}
            if stop:
                break
        points = sold_points(sales, SOURCE, today, url)
        if card.get("_variant"):    # a picked print: its prices and sales carry the variant, the base print never sees them
            points = [{**p, "variant": card["_variant"]} for p in points]
        if not points:
            return AdapterResult("not_found", sales=sales, url=url,
                                 detail="no graded sold listings for this print")
        return AdapterResult("ok", points=points, sales=sales, url=url)
