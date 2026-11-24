"""Scryfall adapter against canned responses (tests/fixtures/scryfall, no network)."""
import gzip
import json
from pathlib import Path

import httpx
import pytest

from app.providers.catalog.common import extract_prices
from app.providers.catalog.scryfall import ScryfallCatalog, map_card, map_set

FIX = Path(__file__).parent / "fixtures/scryfall"
CARDS = json.loads((FIX / "default_cards.json").read_text())
BY_ID = {c["id"]: c for c in CARDS}


def provider(tmp_path, hits=None, jsonl=False):
    hits = hits if hits is not None else []

    def handler(req: httpx.Request) -> httpx.Response:
        hits.append(str(req.url))
        if req.url.path == "/sets":
            return httpx.Response(200, content=(FIX / "sets.json").read_bytes())
        if req.url.path == "/bulk-data":
            return httpx.Response(200, content=(FIX / ("bulk_data_jsonl.json" if jsonl else "bulk_data.json")).read_bytes())
        if req.url.path == "/default.jsonl.gz":   # what Scryfall serves today: gzipped, one card per line, no array
            lines = [json.dumps(c, ensure_ascii=False) for c in CARDS]
            return httpx.Response(200, content=gzip.compress("\n".join(lines).encode()), headers={"content-type": "application/gzip"})
        if req.url.path == "/default.json":
            return httpx.Response(200, content=(FIX / "default_cards.json").read_bytes())
        return httpx.Response(404)
    client = httpx.AsyncClient(base_url="http://up", transport=httpx.MockTransport(handler))
    return ScryfallCatalog(client, cache_dir=tmp_path), hits


async def collect(p, set_id=None):
    return [c async for c in p.iter_cards(set_id)]


def test_map_card_basics():
    c = map_card(BY_ID["a1"])
    assert c["_id"] == "mtg:c21-263" and c["tcg"] == "mtg" and c["external_id"] == "c21-263"
    assert c["name"] == "Sol Ring" and c["number"] == "263" and c["number_sort"] == 263
    assert c["supertype"] == "Artifact" and c["subtypes"] == [] and c["types"] == ["Colorless"]
    assert c["set"]["id"] == "c21" and c["set"]["ptcgo_code"] == "C21" and c["set"]["name"] == "Commander 2021"
    assert c["variants"] == ["normal", "foil"]
    assert c["images"]["small"] == "s" and c["language"] == "en"
    assert c["mana_cost"] == "{1}" and c["oracle_text"] == "{T}: Add {C}{C}."


def test_finishes_become_variants_and_star_numbers_survive():
    c = map_card(BY_ID["a2"])
    assert c["variants"] == ["normal", "foil", "etched"]
    assert c["number"] == "101★" and c["number_sort"] == 101
    assert c["types"] == ["Red"] and c["supertype"] == "Instant"


def test_double_faced_card_keeps_front_image_and_both_faces():
    c = map_card(BY_ID["a3"])
    assert c["images"]["small"] == "fs" and c["images"]["large"] == "fn"
    assert [f["name"] for f in c["faces"]] == ["Delver of Secrets", "Insectile Aberration"]
    assert "Flying" in c["oracle_text"] and "look at the top card" in c["oracle_text"]
    assert c["subtypes"] == ["Human", "Wizard"]  # front face


def test_prices_map_per_finish_and_missing_is_none():
    pts = extract_prices(map_card(BY_ID["a1"]))
    tp = {p["variant"]: p for p in pts if p["source"] == "tcgplayer"}
    cm = {p["variant"]: p for p in pts if p["source"] == "cardmarket"}
    assert tp["normal"]["market"] == 150 and tp["foil"]["market"] == 300 and "etched" not in tp
    assert tp["normal"]["currency"] == "USD"
    assert cm[None]["market"] == 120 and cm["foil"]["market"] == 250 and cm[None]["currency"] == "EUR"
    # a card with no prices at all yields no points (never 0)
    assert extract_prices(map_card(BY_ID["a4"])) == []
    # only usd given: no cardmarket point
    assert not [p for p in extract_prices(map_card(BY_ID["a2"])) if p["source"] == "cardmarket"]


def test_map_set():
    s = map_set({"code": "mh3", "name": "Modern Horizons 3", "set_type": "draft_innovation",
                 "released_at": "2024-06-14", "card_count": 303, "printed_size": 303})
    assert s["_id"] == "mtg:mh3" and s["external_id"] == "mh3" and s["tcg"] == "mtg"
    assert s["ptcgo_code"] == "MH3" and s["series"] == "draft_innovation" and s["total"] == 303
    assert s["release_date"].year == 2024


async def test_list_sets_skips_tokens_digital_memorabilia(tmp_path):
    p, _ = provider(tmp_path)
    ids = {s["external_id"] for s in await p.list_sets()}
    assert ids == {"c21", "mh3", "sld"}


async def test_iter_cards_filters_and_dedupes(tmp_path):
    p, _ = provider(tmp_path)
    cards = await collect(p, "c21")
    names = sorted(c["name"] for c in cards)
    # token, emblem, digital and non-English printings are dropped
    assert names == ["Delver of Secrets // Insectile Aberration", "Lightning Bolt", "Sol Ring", "Sol Ring"]
    ids = [c["_id"] for c in cards]
    assert len(set(ids)) == len(ids)          # same set + number twice: second gets a suffix
    assert "mtg:c21-263" in ids               # canonical keeps the plain id (smallest scryfall id)
    assert any(i.startswith("mtg:c21-263-") for i in ids)
    assert await collect(p, "tc21") == []


async def test_bulk_downloaded_once_for_many_sets(tmp_path):
    p, hits = provider(tmp_path)
    await collect(p, "c21")
    await collect(p, "mh3")
    assert sum(h.endswith("/default.json") for h in hits) == 1


async def test_user_agent_is_generic(tmp_path):
    p, _ = provider(tmp_path)
    ua = p._client.headers.get("user-agent", "")
    assert "@" not in ua and ua


async def test_current_scryfall_format_gzipped_jsonl(tmp_path):
    p, hits = provider(tmp_path, jsonl=True)
    names = sorted(c["name"] for c in await collect(p, "c21"))
    assert names == ["Delver of Secrets // Insectile Aberration", "Lightning Bolt", "Sol Ring", "Sol Ring"]
    assert any(h.endswith("/default.jsonl.gz") for h in hits)
