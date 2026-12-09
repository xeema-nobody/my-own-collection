from datetime import date
from pathlib import Path

import httpx
import pytest

from app.providers.fetcher import FetcherClient, FetcherUnavailable
from app.providers.price import get_provider, registry
from app.providers.price import altxyz, cardmarket, pricecharting
from app.providers.price.base import grade_from_title, parse_money, sold_points, Sale
from app.providers.price.match import pick

FX = Path(__file__).parent / "fixtures"
CARD = {"_id": "pokemon:sv3pt5-205", "name": "Mew ex", "number": "205", "language": "en",
        "rarity": "Hyper Rare", "set": {"id": "sv3pt5", "name": "151"}}
TODAY = date(2026, 10, 27)


def fx(rel):
    return (FX / rel).read_text()


def by(points, **kw):
    return [p for p in points if all(p.get(k) == v for k, v in kw.items())]


def test_parse_money():
    assert parse_money("$1,450.00") == 145000
    assert parse_money("24,56 €") == 2456
    assert parse_money("2.400,00 €") == 240000
    assert parse_money("$53") == 5300
    assert parse_money("-") is None and parse_money("") is None


def test_grade_from_title():
    assert grade_from_title("... MEW EX PSA 9 #205") == "PSA9"
    assert grade_from_title("CGC 8.5") == "CGC8.5"
    assert grade_from_title("BGS 10 Black Label") == "BGS10Black"
    assert grade_from_title("Mew ex Near Mint English") == "raw"


# --- PriceCharting
def test_pc_search_picks_plain_card():
    cands = pricecharting.parse_search(fx("pricecharting/search_mew_ex_205.html"))
    assert len(cands) == 5
    best, _ = pick(CARD, cands)
    assert best and best.url.endswith("/pokemon-scarlet-&-violet-151/mew-ex-205")


def test_pc_product():
    res = pricecharting.parse_product(fx("pricecharting/product_mew_ex_205.html"), "u", TODAY)
    assert res.status == "ok"
    mk = {p["grade_key"]: p["market"] for p in by(res.points, kind="market")}
    assert mk["raw"] == 2567 and mk["G9"] == 4331 and mk["G9.5"] == 9475 and mk["PSA10"] == 22275
    assert mk["BGS10Black"] == 145000 and mk["CGC10Pristine"] == 27389 and "G1" not in mk
    assert all(p["currency"] == "USD" for p in res.points)
    assert len(res.sales) > 100 and len({s.listing_id for s in res.sales}) == len(res.sales)
    assert not any("JP" in s.title.split() for s in res.sales)
    sold = {p["grade_key"]: p for p in by(res.points, kind="sold")}
    assert sold["PSA9"]["sample_size"] <= 10 and sold["PSA9"]["median"] > 0
    assert res.chart and res.chart[0][0] < res.chart[-1][0]


# --- Cardmarket
def test_cm_search_three_versions_is_ambiguous():
    cands = cardmarket.parse_search(fx("cardmarket/search_mew_ex_205.html"))
    ja = [c for c in cands if c.language == "ja"]
    assert len(ja) == 1 and "sv2a" in ja[0].url
    best, ranked = pick(CARD, cands)
    assert best is None and len(ranked) == 3          # V3 / V4 / V5 -> user confirms
    assert all("MEW205" in c.url for c in ranked)


def test_cm_product():
    res = cardmarket.parse_product(fx("cardmarket/product_mew_ex_205.html"), "u")
    mk, ask = by(res.points, kind="market")[0], by(res.points, kind="ask")[0]
    assert (mk["market"], mk["avg"], ask["low"]) == (2456, 2372, 1498)
    assert mk["source"] == "cardmarket_web" and mk["currency"] == "EUR" and mk["grade_key"] == "raw"


# --- alt.xyz
def test_alt_search_url_is_name_number_set_without_rarity():
    assert altxyz.search_url(CARD).endswith("query=Mew%20ex%20205%20151")
    double_rare = {**CARD, "name": "Noivern ex", "number": "91", "rarity": "Double Rare",
                   "set": {"name": "Prismatic Evolutions"}}
    assert altxyz.search_url(double_rare).endswith("query=Noivern%20ex%2091%20Prismatic%20Evolutions")


def test_alt_sold_filtered_to_print():
    html = fx("altxyz/sold_mew_ex_205.html")
    tiles = altxyz.parse_tiles(html)
    assert len(tiles) == 15 and len({t["id"] for t in tiles}) == 15
    sales = altxyz.parse_sold(html, CARD)
    assert 0 < len(sales) < len(tiles)                # Ultra Premium Collection tiles dropped
    assert all("Hyper Rare" in s.title and "Ultra Premium" not in s.title for s in sales)
    pts = sold_points(sales, "altxyz", TODAY)
    assert {p["grade_key"] for p in pts} >= {"PSA10"}
    assert all(p["kind"] == "sold" and p["currency"] == "USD" for p in pts)


def test_sold_points_window_and_sample():
    mk = lambda i, d, p: Sale("s", str(i), "PSA9", p, "USD", d, "t")
    sales = [mk(i, date(2026, 10, 1 + i % 20), 1000 + i) for i in range(15)] + [mk(99, date(2025, 1, 1), 1)]
    (p,) = sold_points(sales, "s", TODAY)
    assert p["sample_size"] == 10 and p["low"] > 1             # old sale excluded
    assert sold_points([Sale("s", "1", "raw", 5, "USD", TODAY, "t")], "s", TODAY) == []


# --- provider flows with a fake fetcher
class FakeFetcher(FetcherClient):
    def __init__(self, pages=None, **resp):
        self.pages, self.resp, self.calls = pages or {}, resp, []

    async def fetch(self, site, url, **kw):
        from app.providers.fetcher import FetchResponse
        self.calls.append((site, url, kw))
        if self.resp:
            return FetchResponse(**self.resp)
        key = next((k for k in self.pages if k in url), None)
        return FetchResponse("ok", url, "t", self.pages[key]) if key else FetchResponse("error", detail="404")


PC_PAGES = {"search-products": fx("pricecharting/search_mew_ex_205.html"),
            "mew-ex-205": fx("pricecharting/product_mew_ex_205.html")}


async def test_pc_flow_search_then_product():
    f = FakeFetcher(PC_PAGES)
    res = await get_provider("pricecharting").fetch(CARD, f, today=TODAY)
    assert res.status == "ok" and len(f.calls) == 2 and res.url.endswith("mew-ex-205")


async def test_pc_known_url_skips_search():
    f = FakeFetcher(PC_PAGES)
    await get_provider("pricecharting").fetch(CARD, f, known_url="https://x/mew-ex-205", today=TODAY)
    assert len(f.calls) == 1


async def test_cm_ambiguous_returns_candidates():
    f = FakeFetcher({"Products/Search": fx("cardmarket/search_mew_ex_205.html")})
    res = await get_provider("cardmarket_web").fetch(CARD, f)
    assert res.status == "needs_match" and len(res.candidates) == 3 and not res.points


async def test_alt_flow_requests_sold_toggle():
    f = FakeFetcher({"browse": fx("altxyz/sold_mew_ex_205.html")})
    res = await get_provider("altxyz").fetch(CARD, f, today=TODAY)
    assert res.status == "ok" and f.calls[0][2]["click_text"] == "Sold listings"


ALT_PAGES = [fx("altxyz/sold_mew_ex_205.html"), fx("altxyz/sold_mew_ex_205_p2.html"),
             fx("altxyz/sold_mew_ex_205_p3.html")]


class PagedFetcher(FakeFetcher):
    """One call returns a snapshot per list page, as the fetcher does (at most `pages` of them)."""

    def __init__(self, pages=ALT_PAGES, fail=False, legacy=False):
        super().__init__()
        self.pages, self.fail, self.legacy = pages, fail, legacy

    async def fetch(self, site, url, **kw):
        from app.providers.fetcher import FetchResponse
        self.calls.append((site, url, kw))
        if self.fail:
            return FetchResponse("error", detail="boom")
        got = self.pages[:kw.get("pages", 1)]
        return FetchResponse("ok", url, "t", got[0], htmls=None if self.legacy else got)


def test_alt_fixture_pages_are_distinct_and_newest_first():
    ids = [{t["id"] for t in altxyz.parse_tiles(h)} for h in ALT_PAGES]
    assert all(ids) and not (ids[0] & ids[1]) and not (ids[1] & ids[2])
    dates = [max(t["sold_on"] for t in altxyz.parse_tiles(h)) for h in ALT_PAGES]
    assert dates == sorted(dates, reverse=True)


async def test_alt_reads_pages_up_to_the_cap_in_one_fetch(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "altxyz_max_pages", 3)
    f = PagedFetcher()
    res = await get_provider("altxyz").fetch(CARD, f, today=TODAY)
    assert len(f.calls) == 1
    kw = f.calls[0][2]
    assert kw["pages"] == 3 and kw["next_label"] == "Go to next page" and kw["click_text"] == "Sold listings"
    one = await get_provider("altxyz").fetch(CARD, PagedFetcher(ALT_PAGES[:1]), today=TODAY)
    assert res.status == "ok" and len(res.sales) > len(one.sales)
    assert len({s.listing_id for s in res.sales}) == len(res.sales)         # deduped


async def test_alt_page_cap_is_sent_to_fetcher(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "altxyz_max_pages", 2)
    f = PagedFetcher()
    res = await get_provider("altxyz").fetch(CARD, f, today=TODAY)
    assert f.calls[0][2]["pages"] == 2
    monkeypatch.setattr(settings, "altxyz_max_pages", 3)
    three = await get_provider("altxyz").fetch(CARD, PagedFetcher(), today=TODAY)
    assert len(res.sales) < len(three.sales)


async def test_alt_old_fetcher_without_htmls_reads_first_page(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "altxyz_max_pages", 3)
    res = await get_provider("altxyz").fetch(CARD, PagedFetcher(legacy=True), today=TODAY)
    one = await get_provider("altxyz").fetch(CARD, PagedFetcher(ALT_PAGES[:1]), today=TODAY)
    assert res.status == "ok" and {s.listing_id for s in res.sales} == {s.listing_id for s in one.sales}


async def test_alt_stops_paging_once_listings_leave_the_recency_window(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "altxyz_max_pages", 3)
    monkeypatch.setattr(settings, "altxyz_max_age_days", 180)
    late = date(2027, 4, 20)       # cutoff Oct 21 2026: page 2 reaches past it, so page 3 is not read
    res = await get_provider("altxyz").fetch(CARD, PagedFetcher(), today=late)
    p3 = {t["id"] for t in altxyz.parse_tiles(ALT_PAGES[2])}
    assert res.sales and not ({s.listing_id for s in res.sales} & p3)
    assert all(s.sold_on >= date(2026, 10, 21) for s in res.sales)


async def test_alt_drops_sales_older_than_window(monkeypatch):
    from app.config import settings
    monkeypatch.setattr(settings, "altxyz_max_pages", 1)
    monkeypatch.setattr(settings, "altxyz_max_age_days", 3)
    res = await get_provider("altxyz").fetch(CARD, PagedFetcher(), today=TODAY)
    assert res.sales and all(s.sold_on >= date(2026, 10, 24) for s in res.sales)


async def test_alt_short_htmls_keep_earlier_pages_and_failure_is_error():
    res = await get_provider("altxyz").fetch(CARD, PagedFetcher(ALT_PAGES[:1]), today=TODAY)
    assert res.status == "ok" and res.sales
    bad = await get_provider("altxyz").fetch(CARD, PagedFetcher(fail=True), today=TODAY)
    assert bad.status == "error"


@pytest.mark.parametrize("status,expect", [("login_timeout", "login_timeout"), ("blocked", "blocked"),
                                           ("error", "error")])
async def test_fetch_failures_are_results_not_exceptions(status, expect):
    for src in ("pricecharting", "cardmarket_web", "altxyz"):
        res = await get_provider(src).fetch(CARD, FakeFetcher(status=status, detail="x"))
        assert res.status == expect and not res.points


async def test_fetcher_down_is_error_result():
    class Down(FetcherClient):
        async def fetch(self, *a, **k):
            raise FetcherUnavailable("down")
    res = await get_provider("altxyz").fetch(CARD, Down())
    assert res.status == "error" and "down" in res.detail


# --- client
async def test_client_maps_http():
    def handler(req):
        assert req.url.path == "/fetch/altxyz"
        return httpx.Response(200, json={"status": "ok", "html": "<p/>", "title": "t", "final_url": "u"})
    c = FetcherClient("http://f", httpx.MockTransport(handler))
    assert (await c.fetch("altxyz", "https://alt.xyz")).html == "<p/>"

    def paged(req):
        import json
        body = json.loads(req.content)
        assert body["pages"] == 3 and body["next_label"] == "next"
        return httpx.Response(200, json={"status": "ok", "html": "a", "htmls": ["a", "b"]})
    r = await FetcherClient("http://f", httpx.MockTransport(paged)).fetch("altxyz", "https://alt.xyz", pages=3, next_label="next")
    assert r.htmls == ["a", "b"]
    bad = FetcherClient("http://f", httpx.MockTransport(lambda r: httpx.Response(422, text="no")))
    with pytest.raises(FetcherUnavailable):
        await bad.fetch("altxyz", "https://x")

    def boom(req):
        raise httpx.ConnectError("refused")
    with pytest.raises(FetcherUnavailable):
        await FetcherClient("http://f", httpx.MockTransport(boom)).fetch("altxyz", "https://x")


async def test_client_sends_unattended_flag():
    bodies = []

    def handler(req):
        bodies.append(__import__("json").loads(req.content))
        return httpx.Response(200, json={"status": "ok"})
    await FetcherClient("http://f", httpx.MockTransport(handler), unattended=True).fetch("altxyz", "https://alt.xyz")
    await FetcherClient("http://f", httpx.MockTransport(handler)).fetch("altxyz", "https://alt.xyz")
    assert [b["unattended"] for b in bodies] == [True, False]


def test_registry_ids_are_stored_ids():
    ids = {s.id for s in registry()}
    assert ids == {"tcgplayer", "cardmarket", "pricecharting", "cardmarket_web", "altxyz", "manual"}


def test_alt_rarity_not_in_titles_is_not_filtered():
    tile = lambda i, title: {"id": str(i), "title": title, "name": "Galarian Slowking V", "number": "179",
                             "grade_key": "PSA10", "price": 30000, "sold_on": TODAY}
    card = {"name": "Galarian Slowking V", "number": "179", "set": {"name": "Chilling Reign"},
            "rarity": "Rare Ultra"}
    t = tile(1, "2021 Pokemon Sword and Shield Chilling Reign")
    assert altxyz.tile_matches(card, t, check_rarity=False)
    assert not altxyz.tile_matches(card, t, check_rarity=True)


# --- star (Gold Star) prints
STAR_CARD = {"_id": "pokemon:cel25c-17_A", "name": "Umbreon ★", "number": "17", "language": "en",
             "rarity": "Classic Collection", "set": {"id": "cel25c", "name": "Celebrations: Classic Collection"}}


def test_alt_search_url_star_card():
    # star -> "Gold Star" (the raw star char returns no sold tiles), rarity already in the set name
    assert altxyz.search_url(STAR_CARD).endswith(
        "query=Umbreon%20Gold%20Star%2017%20Celebrations%20Classic%20Collection")


def test_pricecharting_search_url_star_card():
    assert "q=Umbreon+Gold+Star+17+Celebrations%3A+Classic+Collection" in pricecharting.search_url(STAR_CARD)


def test_alt_sold_star_card():
    html = fx("altxyz/sold_umbreon_gold_star_17.html")
    sales = altxyz.parse_sold(html, STAR_CARD)
    assert len(sales) == 10 and all("Gold Star" in s.title for s in sales)


def test_alt_pristine_label_is_graded_not_raw():
    # alt writes a CGC Pristine 10 as "CGC PRI"; it used to fall through to raw ($288-355 vs raw ~$60)
    html = fx("altxyz/sold_umbreon_gold_star_17.html")
    sales = altxyz.parse_sold(html, STAR_CARD)
    assert "raw" not in {s.grade_key for s in sales}
    assert {s.price for s in sales if s.grade_key == "CGC10Pristine"} >= {28800, 35500}


def test_alt_unreadable_slab_label_is_dropped():
    assert altxyz._grade_label(["Umbreon #17", "BGS ???", "$300"]) is None
    assert altxyz._grade_label(["Umbreon #17", "$30"]) == "raw"
    assert altxyz._grade_label(["CGC PRISTINE"]) == "CGC10Pristine"


def test_alt_tile_matches_star_and_language():
    t = {"title": "2021 Pokemon Celebrations Classic Collection Pop Series 5 Gold Star", "name": "Umbreon",
         "number": "17"}
    assert altxyz.tile_matches(STAR_CARD, t)
    it = {**t, "title": "2021 Pokemon Celebrations Classic Collection Italian Gold Star Holo"}
    assert not altxyz.tile_matches(STAR_CARD, it)                                   # other language
    assert not altxyz.tile_matches(STAR_CARD, {**t, "title": t["title"].replace("Gold Star", "")})
    assert not altxyz.tile_matches({**STAR_CARD, "name": "Umbreon"}, t)            # non-star card, star tile


async def test_alt_no_sold_tiles_is_not_found():
    class Timeout:
        async def fetch(self, *a, **k):
            from app.providers.fetcher import FetchResponse
            return FetchResponse("error", detail="TimeoutError: Page.wait_for_selector a[href^=\"/itm/\"]")
    res = await get_provider("altxyz").fetch(STAR_CARD, Timeout(), today=TODAY)
    assert res.status == "not_found"


# --- promo numbers (SWSH135): shops write '#135' / file the reprint under Celebrations
ZACIAN = {"_id": "pokemon:swshp-SWSH135", "name": "Zacian LV.X", "number": "SWSH135", "language": "en",
          "rarity": "Promo", "set": {"id": "swshp", "name": "SWSH Black Star Promos"}}


def test_alt_search_url_promo_is_name_and_full_code_without_set():
    assert altxyz.search_url(ZACIAN).endswith("query=Zacian%20LV.X%20SWSH135")
    hisuian = {**ZACIAN, "name": "Hisuian Electrode V", "number": "SWSH294"}
    assert altxyz.search_url(hisuian).endswith("query=Hisuian%20Electrode%20V%20SWSH294")


def test_alt_tile_matches_promo_number_and_set_words():
    t = {"title": "2021 Pokemon Sword and Shield Black Star Promo Celebrations Collection Holo",
         "name": "Zacian Lv X", "number": "135"}
    assert altxyz.tile_matches(ZACIAN, t)
    assert not altxyz.tile_matches(ZACIAN, {**t, "number": "136"})
    assert not altxyz.tile_matches(ZACIAN, {**t, "title": t["title"].replace("Black Star Promo", "Basics")})


def test_pricecharting_promo_reprint_in_other_set_is_matched():
    from app.providers.price.base import Candidate
    c = Candidate("https://pc/zacian-lv-swsh135", "Zacian LV #SWSH135", "Zacian LV", "Pokemon Celebrations",
                  "SWSH135", "en")
    assert pick(ZACIAN, [c])[0] is c
    plain = {**ZACIAN, "number": "135"}                 # not a promo code: set still has to match
    assert pick(plain, [Candidate("u", "Zacian LV", "Zacian LV", "Pokemon Celebrations", "135", "en")])[0] is None
    other = Candidate("u", "Zacian V #SWSH135", "Zacian V", "Pokemon Promo", "SWSH135", "en")
    assert pick(ZACIAN, [other])[0] is None


# ---- Step 13: population report on the product page ---------------------------------------------------

def _pop_page(js):
    return f"<script>VGPC.pop_data = {js};</script>"


def test_parse_pop_real_fixture():
    pop = pricecharting.parse_pop(fx("pricecharting/product_mew_ex_205.html"))
    assert pop["PSA"]["10"] == 5563 and pop["PSA"]["9"] == 8985 and pop["PSA"]["1"] == 1
    assert pop["CGC"]["10"] == 1355 and pop["CGC"]["1"] == 0
    assert set(pop) == {"PSA", "CGC"} and len(pop["PSA"]) == 10
    assert pricecharting.parse_product(fx("pricecharting/product_mew_ex_205.html"), "u", TODAY).pop == pop


@pytest.mark.parametrize("html", [
    "<html></html>", _pop_page("{broken"), _pop_page("[1,2]"), _pop_page('{"psa":[1,2,3]}'),
    _pop_page('{"psa":[1,2,3,4,5,6,7,8,9,-1]}'), _pop_page('{"psa":[1,2,3,4,5,6,7,8,9,"x"]}'),
    _pop_page('{"psa":[1,2,3,4,5,6,7,8,9,1.5]}'), _pop_page('{"zzz":[1,2,3,4,5,6,7,8,9,10]}'),
    _pop_page('{"psa":null}'), ""])
def test_parse_pop_bad_input_is_skipped(html):
    assert pricecharting.parse_pop(html) == {}


def test_parse_pop_keeps_good_grader_next_to_bad_one_and_uppercases():
    pop = pricecharting.parse_pop(_pop_page('{"bgs":[0,0,0,0,0,0,0,1,2,3],"psa":[1],"foo":[0,0,0,0,0,0,0,0,0,0]}'))
    assert pop == {"BGS": {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0, "6": 0, "7": 0, "8": 1, "9": 2, "10": 3}}


def test_alt_drops_variant_slabs_for_the_base_print():
    from app.providers.price.altxyz import tile_matches
    card = {"name": "Lampent", "number": "17", "language": "en", "rarity": "Common", "set": {"name": "White Flare"}}
    base = {"number": "17", "name": "Lampent", "title": "2025 Pokemon White Flare #17 Lampent Common PSA 10"}
    assert tile_matches(card, base, False)
    for tag in ("Poke Ball", "Master Ball", "Reverse Holo", "Reverse"):
        assert not tile_matches(card, {**base, "title": base["title"].replace("Common", f"{tag} Pattern")}, False), tag


def _hit(href: str, title: str) -> str:
    return f'<a href="https://www.cardmarket.com/en/Pokemon/Products/Singles/{href}?language=1">{title}</a>'


def test_cm_search_reprint_code_with_two_tokens_is_parsed_and_wins():
    """'Imposter Professor Oak (CEL BS 73)' (Celebrations reprint of Base Set 73) used to be dropped: only the two Base Set
    versions were left and neither is the card, so the user had to choose between two wrong products."""
    html = "<html><body>" + "".join([
        _hit("Celebrations/Imposter-Professor-Oak", "Imposter Professor Oak (CEL BS 73)"),
        _hit("Base-Set/Imposter-Professor-Oak-V1-BS73", "Imposter Professor Oak (BS 73)"),
        _hit("Base-Set/Imposter-Professor-Oak-V2-BS73", "Imposter Professor Oak (BS 73)"),
        _hit("Expedition/Imposter-Professor-Oak", "Imposter Professor Oak (EXP)"),
        _hit("Base-Set-2/Imposter-Professor-Oak", "Imposter Professor Oak (B2 102)")]) + "</body></html>"
    cands = cardmarket.parse_search(html)
    cel = next(c for c in cands if "/Celebrations/" in c.url)
    assert (cel.name, cel.number, cel.set_name, cel.language) == ("Imposter Professor Oak", "73", "Celebrations", "en")
    card = {"name": "Imposter Professor Oak", "number": "73", "language": "en", "set": {"name": "Celebrations: Classic Collection"}}
    best, ranked = pick(card, cands)
    assert best is not None and best.url == cel.url
    assert [c.url for c in ranked][0] == cel.url


def test_cm_search_single_token_codes_are_unchanged():
    cands = cardmarket.parse_search("<html><body>" + _hit("Base-Set/Pikachu-V1-BS58", "Pikachu (BS 58)") + _hit("Obsidian-Flames/Charizard-ex", "Charizard ex (OBF 125)") + "</body></html>")
    assert [(c.name, c.number) for c in cands] == [("Pikachu", "58"), ("Charizard ex", "125")]


def test_alt_picked_print_matches_only_its_own_tiles_and_adds_words_to_the_search():
    from app.providers.price.altxyz import search_url, tile_matches
    from app.services.variants import title_variant
    card = {"name": "Raichu", "number": "56", "language": "en", "set": {"name": "Ascended Heroes"}}
    base = {"number": "56", "name": "Raichu", "title": "2026 Pokemon Ascended Heroes #56 Raichu PSA 10"}
    ball = {**base, "title": "2026 Pokemon Ascended Heroes #56 Raichu Poke Ball Pattern PSA 10"}
    energy = {**base, "title": "2026 Pokemon Ascended Heroes #56 Raichu Energy Pattern PSA 10"}
    rev = {**base, "title": "2026 Pokemon Ascended Heroes #56 Raichu Reverse Holo PSA 10"}
    assert [title_variant(t["title"]) for t in (base, ball, energy, rev)] == [None, "pokeBall", "energy", "reverseHolofoil"]
    assert title_variant("Reverse Poke Ball Raichu") == "pokeBall" and title_variant("Energy Retrieval PSA 10") is None
    assert tile_matches(card, base, False) and not any(tile_matches(card, t, False) for t in (ball, energy, rev))
    pick = {**card, "_variant": "pokeBall"}
    assert tile_matches(pick, ball, False) and not any(tile_matches(pick, t, False) for t in (base, energy, rev))
    assert search_url(card).endswith("Raichu%2056%20Ascended%20Heroes")
    assert search_url({**card, "_variant": "energy"}).endswith("Ascended%20Heroes%20Reverse%20Energy")
