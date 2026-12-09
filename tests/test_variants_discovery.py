"""Step 16B / 16C: variants discovered from PriceCharting titles, fetched only when owned or wishlisted."""
from datetime import date
from pathlib import Path

from app.providers.price import pricecharting
from app.providers.price.match import pick, variant_candidates
from app.services import matching, price_fetch as pf
from app.services.variants import label, tag_variant
from tests.test_adapters import FakeFetcher
from tests.test_price_fetch import FakeClient, providers

FX = Path(__file__).parent / "fixtures" / "pricecharting"
TODAY = date(2026, 12, 6)
rd = lambda n: (FX / n).read_text()
BASE = "https://www.pricecharting.com/game/"


def card(name, number, set_name, i="pokemon:rsv10pt5-17"):
    return {"_id": i, "name": name, "number": number, "language": "en", "set": {"id": "x", "name": set_name}}


LAMPENT = card("Lampent", "17", "White Flare")


def test_tag_variant_spellings():
    assert tag_variant("Lampent [Reverse] #17") == "reverseHolofoil"
    assert tag_variant("Lampent [Reverse Holo]") == "reverseHolofoil"
    assert tag_variant("Lampent [Poke Ball]") == "pokeBall" and tag_variant("Lampent [Poké Ball]") == "pokeBall"
    assert tag_variant("Lampent [Master Ball]") == "masterBall"
    assert tag_variant("Snivy [Poster Holo]") is None and tag_variant("Lampent") is None and tag_variant(None) is None
    assert label("masterBall") == "Master Ball" and label("reverse") == "Reverse Holo" and label(None) == "Normal"


def test_lampent_finds_reverse_poke_and_master_and_base_stays_plain():
    cands = pricecharting.parse_search(rd("search_lampent_17.html"))
    v = variant_candidates(LAMPENT, cands)
    assert set(v) == {"reverseHolofoil", "pokeBall", "masterBall"}
    assert v["masterBall"] == BASE + "pokemon-white-flare/lampent-master-ball-17"
    best, _ = pick(LAMPENT, cands)
    assert best.url == BASE + "pokemon-white-flare/lampent-17"       # a tagged print never becomes the base match


def test_other_sets_and_languages_and_unknown_tags():
    snivy = variant_candidates(card("Snivy", "1", "Black Bolt"), pricecharting.parse_search(rd("search_snivy_black_bolt.html")))
    assert set(snivy) == {"masterBall", "pokeBall", "reverseHolofoil"}                    # [Poster Holo] ignored
    assert all("japanese" not in u for u in snivy.values())                               # Japanese set is another language
    vap = variant_candidates(card("Vaporeon", "22", "Prismatic Evolutions"), pricecharting.parse_search(rd("search_vaporeon_22_prismatic.html")))
    assert set(vap) == {"masterBall", "pokeBall", "reverseHolofoil"}                      # [Cosmos Holo] ignored
    assert variant_candidates(card("Snivy", "87", "Black Bolt"), pricecharting.parse_search(rd("search_snivy_black_bolt.html"))) == {}


PAGES = {"search-products": rd("search_lampent_17.html"),
         "/game/pokemon-white-flare/lampent-17": rd("product_mew_ex_205.html"),
         "lampent-master-ball-17": rd("product_mew_ex_205.html"),
         "lampent-reverse-17": rd("product_mew_ex_205.html"),
         "lampent-poke-ball-17": rd("product_mew_ex_205.html")}


async def test_adapter_discovers_on_search_and_fetches_no_variant_page_unless_wanted():
    f = FakeFetcher(PAGES)
    res = await pricecharting.PriceChartingProvider().fetch(LAMPENT, f, today=TODAY)
    assert set(res.variants) == {"reverseHolofoil", "pokeBall", "masterBall"} and res.variants_checked
    assert len(f.calls) == 2 and all(p.get("variant") is None for p in res.points)       # search + base page only


async def test_adapter_fetches_the_wanted_variant_page_and_tags_its_points():
    f = FakeFetcher(PAGES)
    res = await pricecharting.PriceChartingProvider().fetch({**LAMPENT, "_wanted_variants": ["masterBall"]}, f, today=TODAY)
    assert len(f.calls) == 3 and f.calls[-1][1].endswith("lampent-master-ball-17")
    assert {p.get("variant") for p in res.points} == {None, "masterBall"}
    assert any(p["variant"] == "masterBall" and p["grade_key"] == "raw" for p in res.points)


async def test_known_url_without_wanted_variants_does_not_search_again():
    f = FakeFetcher(PAGES)
    res = await pricecharting.PriceChartingProvider().fetch(LAMPENT, f, known_url=BASE + "pokemon-white-flare/lampent-17", today=TODAY)
    assert len(f.calls) == 1 and res.variants == {} and not res.variants_checked


async def test_known_url_with_wanted_variant_searches_once_then_fetches_it():
    f = FakeFetcher(PAGES)
    res = await pricecharting.PriceChartingProvider().fetch({**LAMPENT, "_wanted_variants": ["pokeBall"]}, f,
                                                           known_url=BASE + "pokemon-white-flare/lampent-17", today=TODAY)
    assert len(f.calls) == 3 and res.variants_checked and "pokeBall" in res.variants
    again = await pricecharting.PriceChartingProvider().fetch({**LAMPENT, "_wanted_variants": ["pokeBall"], "_variants_known": res.variants},
                                                              FakeFetcher(PAGES), known_url=BASE + "pokemon-white-flare/lampent-17", today=TODAY)
    assert len(again.points) > 0 and "pokeBall" in again.variants


async def test_missing_variant_page_leaves_the_base_untouched():
    pages = {k: v for k, v in PAGES.items() if "master-ball" not in k or k == "search-products"}
    f = FakeFetcher(pages)
    res = await pricecharting.PriceChartingProvider().fetch({**LAMPENT, "_wanted_variants": ["masterBall"]}, f, today=TODAY)
    assert res.status == "ok" and {p.get("variant") for p in res.points} == {None}


async def test_job_passes_owned_and_wishlisted_variants_and_stores_discovery_and_prices(db):
    cid = "pokemon:rsv10pt5-17"
    await db.cards.insert_one({"_id": cid, "name": "Lampent", "number": "17", "tcg": "pokemon", "kind": "card",
                               "variants": ["normal", "reverseHolofoil"], "set": {"id": "rsv10pt5", "name": "White Flare"}})
    await db.collection_items.insert_one({"card_id": cid, "variant": "masterBall", "quantity": 1, "stack_key": "a"})
    await db.wishlist.insert_one({"card_id": cid, "variant": "reverse", "wish_key": "w"})
    await db.collection_items.insert_one({"card_id": cid, "variant": "normal", "quantity": 1, "stack_key": "b"})
    assert await pf.wanted_variants(db, cid) == ["masterBall", "reverseHolofoil"]            # base print and alias folded
    # the card page asks for every print: the provider keeps the ones the search page lists
    assert await pf.wanted_variants(db, cid, all_variants=True) == ["energy", "masterBall", "pokeBall", "reverseHolofoil"]
    f = FakeFetcher(PAGES)
    res = await pricecharting.PriceChartingProvider().fetch(
        {**LAMPENT, "_wanted_variants": await pf.wanted_variants(db, cid)}, f, today=TODAY)
    await matching.record_variants(db, cid, "pricecharting", res.variants)
    assert await matching.known_variants(db, cid, "pricecharting") == res.variants
    assert (await matching.get_matches(db, cid))["pricecharting"]["variants"] == res.variants
    await matching.clear(db, cid, "pricecharting")
    assert await matching.known_variants(db, cid, "pricecharting") is None                  # Reset match resets all


# ---- 16B: what the pickers see -----------------------------------------------------------------------------------------

import httpx  # noqa: E402
import pytest  # noqa: E402

from app.main import app  # noqa: E402
from app.services.variants import union  # noqa: E402


def test_union_keeps_catalog_adds_found_in_fixed_order_and_never_invents():
    assert union(["normal", "reverseHolofoil"], {"masterBall": {}, "pokeBall": {}}) == ["normal", "reverseHolofoil", "pokeBall", "masterBall"]
    assert union([], {"pokeBall": {}}) == ["normal", "pokeBall"]                       # base print stays selectable
    assert union([], None) == [] and union(["holofoil"], {}) == ["holofoil"]            # nothing found = nothing added
    assert union(["normal"], {"reverseHolofoil": {}}) == ["normal", "reverseHolofoil"]


@pytest.fixture
async def api(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def test_find_variants_endpoint_records_and_the_card_payload_lists_the_union(api, db, monkeypatch):
    from app.api import cards as cards_api
    monkeypatch.setattr("app.services.variants.with_set_variants", lambda v, s: list(v or []))   # the static BALL_SETS list is tested apart
    cid = "pokemon:rsv10pt5-17"
    await db.cards.insert_one({"_id": cid, "name": "Lampent", "number": "17", "tcg": "pokemon", "kind": "card", "language": "en",
                               "variants": ["normal", "reverseHolofoil"], "set": {"id": "rsv10pt5", "name": "White Flare"}})
    monkeypatch.setattr(cards_api, "FetcherClient", lambda *a, **k: FakeFetcher(PAGES))
    r = await api.post(f"/api/cards/{cid}/find-variants")
    assert r.status_code == 200 and r.json()["variants"] == ["normal", "reverseHolofoil", "pokeBall", "masterBall"]
    assert set(r.json()["found"]) == {"reverseHolofoil", "pokeBall", "masterBall"}
    got = (await api.get(f"/api/cards/{cid}")).json()
    assert got["variants"] == ["normal", "reverseHolofoil", "pokeBall", "masterBall"]
    assert (await api.post("/api/cards/pokemon:nope/find-variants")).status_code == 404
    await api.delete(f"/api/cards/{cid}/match/pricecharting")
    assert (await api.get(f"/api/cards/{cid}")).json()["variants"] == ["normal", "reverseHolofoil"]   # reset drops them


def test_ball_sets_add_ball_variants_only_to_cards_with_a_reverse():
    from app.services.variants import with_set_variants
    assert with_set_variants(["normal", "reverseHolofoil"], "pokemon:sv8pt5") == ["normal", "reverseHolofoil", "pokeBall", "masterBall"]
    assert with_set_variants(["reverseHolofoil", "normal"], "rsv10pt5") == ["normal", "reverseHolofoil", "pokeBall", "masterBall"]
    assert with_set_variants(["holofoil"], "sv8pt5") == ["holofoil"]            # ex / full art: no reverse, no ball
    assert with_set_variants(["normal", "reverseHolofoil"], "sv9") == ["normal", "reverseHolofoil"]
    assert with_set_variants(None, "sv8pt5") == []


def test_ascended_heroes_ball_and_energy_tags_and_static_patterns():
    from app.services.variants import with_pattern_variants
    assert tag_variant("Raichu [Ball] #56") == "pokeBall" and tag_variant("Raichu [Energy] #56") == "energy"
    assert tag_variant("Raichu #56") is None and label("energy") == "Energy"
    assert with_pattern_variants([], "me2pt5", "Common") == ["normal", "pokeBall", "energy"]
    assert with_pattern_variants(None, "pokemon:me2pt5", "Uncommon") == ["normal", "pokeBall", "energy"]
    assert with_pattern_variants([], "me2pt5", "Double Rare") == []             # ex / rares: left to discovery
    assert with_pattern_variants(["normal"], "sv9", "Common") == ["normal"]
