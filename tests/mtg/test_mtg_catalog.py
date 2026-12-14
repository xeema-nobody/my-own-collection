"""MTG in the shared catalog / refresh code: per-game providers, no set-code collisions, scraped sources stay Pokémon."""
import json
from pathlib import Path

from conftest import FakeCatalog, make_card

from app.providers.catalog.scryfall import map_card, map_set
from app.services.catalog.catalog_import import import_catalog, incomplete_sets, last_failed_sets
from app.services.catalog.sets import sets_with_stats
from app.services.pricing.price_fetch import resolve_bulk, resolve_targets, stalest_owned
from app.services.pricing.refresh import refresh_card_price, refresh_prices

CARDS = {c["id"]: c for c in json.loads((Path(__file__).resolve().parents[1] / "fixtures/scryfall/default_cards.json").read_text())}


def mtg_card(cid: str, number: str, code: str = "a") -> dict:
    return map_card({**CARDS[cid], "set": code, "collector_number": number})


class FakeMtg(FakeCatalog):
    tcg = "mtg"

    async def list_sets(self):
        return [map_set({"code": s, "name": s, "set_type": "expansion", "card_count": self.totals.get(s)})
                for s in self.cards_by_set]


def mtg(**kw):
    return FakeMtg({"a": [mtg_card("a1", "1"), mtg_card("a2", "2")]}, **kw)


async def test_import_mtg_writes_sets_and_cards_with_completeness(db):
    stats = await import_catalog(None, mtg(totals={"a": 2}), tcg="mtg")
    assert stats["tcg"] == "mtg" and stats["cards"] == 2 and stats["failed_sets"] == []
    s = await db.sets.find_one({"_id": "mtg:a"})
    assert (s["imported_count"], s["complete"], s["ptcgo_code"]) == (2, True, "A")
    assert await db.cards.count_documents({"tcg": "mtg"}) == 2
    assert await db.cards.count_documents({"tcg": "pokemon"}) == 0


async def test_import_mtg_short_set_flagged_per_game(db):
    await import_catalog(None, mtg(totals={"a": 5}), tcg="mtg")
    assert await incomplete_sets(db, "mtg") == ["a"]
    assert await incomplete_sets(db) == []            # Pokémon list untouched
    assert await last_failed_sets(db, "mtg") == ["a"]
    assert await last_failed_sets(db) == []


async def test_failed_sets_do_not_leak_between_games(db):
    await import_catalog(None, FakeCatalog({"p": [make_card("p", "1")]}, fail={"p"}))
    await import_catalog(None, mtg(), tcg="mtg")
    assert await last_failed_sets(db) == ["p"]        # the later MTG run does not hide Pokémon failures
    assert await last_failed_sets(db, "mtg") == []


async def test_same_set_code_in_both_games_keeps_counts_apart(db):
    await import_catalog(None, FakeCatalog({"a": [make_card("a", "1"), make_card("a", "2"), make_card("a", "3")]}))
    await import_catalog(None, mtg(), tcg="mtg")
    by = {(s["tcg"], s["external_id"]): s for s in await sets_with_stats(db)}
    assert by[("pokemon", "a")]["cards_total"] == 3
    assert by[("mtg", "a")]["cards_total"] == 2
    [one] = await sets_with_stats(db, "mtg")
    assert one["cards_total"] == 2


async def track(db, card_id):
    await db.collection_items.insert_one({"card_id": card_id, "stack_key": card_id, "quantity": 1})


async def test_refresh_uses_the_game_of_each_tracked_card(db):
    await import_catalog(None, FakeCatalog({"a": [make_card("a", "1")]}))
    await import_catalog(None, mtg(), tcg="mtg")
    await track(db, "pokemon:a-1")
    await track(db, "mtg:a-1")
    pokemon, magic = FakeCatalog({"a": [make_card("a", "1")]}), mtg()
    stats = await refresh_prices(provider=pokemon, providers={"mtg": magic})
    assert pokemon.calls == ["a"] and magic.calls == ["a"] and stats["cards"] == 2
    c = await db.cards.find_one({"_id": "mtg:a-1"})
    assert c["price_base"] is not None and c["price_base"] > 0
    assert set(c["latest_price"]) == {"tcgplayer", "cardmarket"}


async def test_one_card_price_fetch_picks_the_card_game(db):
    await import_catalog(None, mtg(), tcg="mtg")
    magic = mtg()
    out = await refresh_card_price(db, "mtg:a-1", providers={"mtg": magic})
    assert out["found"] and out["prices"] > 0 and magic.calls == ["a"]


async def test_scraped_price_targets_are_pokemon_only(db):
    await import_catalog(None, FakeCatalog({"a": [make_card("a", "1")]}))
    await import_catalog(None, mtg(), tcg="mtg")
    await track(db, "pokemon:a-1")
    await track(db, "mtg:a-1")
    assert await resolve_targets(db, owned=True) == ["pokemon:a-1"]
    assert await resolve_targets(db, cards=["mtg:a-1", "pokemon:a-1"]) == ["pokemon:a-1"]
    assert await stalest_owned(db, 10) == ["pokemon:a-1"]
    assert await resolve_bulk(db, "all") == ["pokemon:a-1"]


# --- sealed, text and brand per game -----------------------------------------------------------------------

import httpx
import pytest
from fastapi import HTTPException

from app import game as game_ctx
from app.config import settings
from app.db.models import SealedIn
from app.main import app
from app.services.collection import mystery, sealed

M = {"X-Moc-Game": "mtg"}


@pytest.fixture
async def client(db, monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def test_sealed_types_follow_the_game(client):
    pk = {t["value"] for t in (await client.get("/api/sealed/types")).json()}
    mg = {t["value"] for t in (await client.get("/api/sealed/types", headers=M)).json()}
    assert "etb" in pk and "etb" not in mg
    assert {"booster_box", "bundle", "commander_deck", "prerelease_kit", "other"} <= mg
    assert "commander_deck" not in pk


async def test_mtg_sealed_entry_and_foreign_type_refused(db, client):
    await import_catalog(None, mtg(), tcg="mtg")
    with game_ctx.use_game("mtg"):
        e = await sealed.ensure_entry(db, SealedIn(set_id="a", type="commander_deck"))
        assert e["_id"] == "sealed:mtg:en:a:commander_deck" and e["tcg"] == "mtg" and e["name"] == "a Commander Deck"
        with pytest.raises(HTTPException) as ex:
            await sealed.ensure_entry(db, SealedIn(set_id="a", type="etb"))
        assert ex.value.status_code == 422
    r = await client.post("/api/sealed", json={"set_id": "a", "type": "bundle", "ownership": "selling"}, headers=M)
    assert r.status_code == 201


def test_mystery_text_names_the_game():
    items = [{"kind": None, "quantity": 5}]
    with game_ctx.use_game("mtg"):
        title, desc = mystery.draft_text("box", items)
    assert "Magic: The Gathering" in title and "Magic: The Gathering card" in desc and "Pokémon" not in title + desc
    title, desc = mystery.draft_text("box", items)
    assert "Pokémon TCG" in title and "Pokémon TCG card" in desc


async def test_completion_set_view_is_per_game_when_codes_repeat(db):
    from app.services.collection import completion
    await import_catalog(None, FakeCatalog({"a": [make_card("a", "1"), make_card("a", "2"), make_card("a", "3")]}))
    await import_catalog(None, mtg(), tcg="mtg")
    with game_ctx.use_game("mtg"):
        out = await completion.set_cards(db, "a")
        assert [c["id"] for c in out["cards"]] == ["mtg:a-1", "mtg:a-2"]
    out = await completion.set_cards(db, "a")
    assert len(out["cards"]) == 3 and all(c["id"].startswith("pokemon:") for c in out["cards"])
    [row] = await completion.sets(db, "mtg")
    assert row["base_total"] + row["secret_total"] == 2
