"""Deck-data backfill: pure mapper on real TCGdex fixtures, provider over a mock transport, service with a fake provider.
No live network."""
import json
from pathlib import Path

import httpx
import pytest

from app.providers.catalog.pokemontcg import IncompletePage
from app.providers.catalog.tcgdex import CatalogIndex, TcgdexCatalog, deck_fields
from app.services.catalog import catalog_enrich

FX = Path(__file__).resolve().parents[1] / "fixtures" / "tcgdex"


def load(name: str) -> dict:
    return json.loads((FX / f"card_{name}.json").read_text())


def test_stage1_keeps_evolution_link_and_attack_data():
    f = deck_fields(load("sv03.5-002"))   # Ivysaur
    assert f["evolves_from"] == "Bulbasaur"
    assert f["attacks"][0] == {"name": "Leech Seed", "cost": ["Grass", "Colorless"], "damage": "30", "effect": "Heal 20 damage from this Pokémon."}
    assert f["attacks"][1]["effect"] is None and f["attacks"][1]["damage"] == "80"


def test_basic_has_no_evolution_and_a_regulation_mark():
    f = deck_fields(load("sv01-001"))     # Pineco
    assert f["evolves_from"] is None and f["regulation_mark"] == "G" and f["retreat"] == 2
    assert f["weaknesses"] == [{"type": "Fire", "value": "×2"}]


def test_trainer_has_empty_attacks_but_effect_text():
    f = deck_fields(load("sv01-168"))     # Crushing Hammer: `attacks` must exist so the card counts as fetched
    assert f["attacks"] == [] and f["abilities"] == []
    assert f["trainer_type"] == "Item" and "discard an Energy" in f["effect_text"]


def test_energy_card_maps_without_attacks():
    f = deck_fields(load("sv01-257"))
    assert f["attacks"] == [] and f["energy_type"] == "Normal"


def provider(cards: dict[str, dict], fail=()):
    def handler(req: httpx.Request) -> httpx.Response:
        path = req.url.path
        if path.startswith("/sets/"):
            return httpx.Response(200, json={"id": "sv03.5", "cards": [{"id": k, "localId": v["localId"]} for k, v in cards.items()]})
        cid = path.rsplit("/", 1)[1]
        if cid in fail:
            return httpx.Response(404, json={})
        return httpx.Response(200, json=cards[cid])
    p = TcgdexCatalog(CatalogIndex(), client=httpx.AsyncClient(base_url="http://t", transport=httpx.MockTransport(handler)))
    p._sets, p._map = [{"id": "sv03.5"}], {"sv3pt5": "sv03.5"}
    return p


async def test_provider_yields_only_wanted_numbers():
    ivy = load("sv03.5-002")
    ivy = {**ivy, "id": "sv03.5-002"}
    p = provider({"sv03.5-002": ivy, "sv03.5-064": {**load("sv03.5-064"), "id": "sv03.5-064"}})
    got = [(n, f["evolves_from"]) async for n, f in p.deck_fields_for("sv3pt5", {"2"})]
    assert got == [("2", "Bulbasaur")]


async def test_provider_reports_incomplete_after_yielding_the_rest():
    cards = {"sv03.5-002": {**load("sv03.5-002"), "id": "sv03.5-002"}, "sv03.5-064": {**load("sv03.5-064"), "id": "sv03.5-064"}}
    p = provider(cards, fail={"sv03.5-064"})
    seen = []
    with pytest.raises(IncompletePage):
        async for n, _ in p.deck_fields_for("sv3pt5", {"2", "64"}):
            seen.append(n)
    assert seen == ["2"]


class Fake:
    def __init__(self, by_set, fail=()):
        self.by_set, self.fail, self.calls = by_set, set(fail), []

    async def deck_fields_for(self, sid, numbers):
        self.calls.append((sid, set(numbers)))
        if sid in self.fail:
            raise RuntimeError("boom")
        for n in sorted(numbers):
            if n in self.by_set.get(sid, {}):
                yield n, self.by_set[sid][n]


def raw(set_id, n, **extra):
    return {"_id": f"pokemon:{set_id}-{n}", "tcg": "pokemon", "language": "en", "number": n, "set": {"id": set_id},
            "name": f"C{n}", **extra}


FIELDS = {"evolves_from": "Bulbasaur", "attacks": [], "abilities": []}


async def seed(db):
    await db.cards.insert_many([raw("a", "1"), raw("a", "2"), raw("a", "3", attacks=[]), raw("b", "1"),
                                raw("a", "9", language="ja"), raw("a", "8", kind="sealed")])
    await db.deck_cards.insert_one({"card_id": "pokemon:a-1", "quantity": 1})
    await db.collection_items.insert_one({"card_id": "pokemon:b-1", "quantity": 1})


async def test_status_counts_missing_per_scope(db):
    await seed(db)
    st = await catalog_enrich.status(db)
    assert st["missing"] == {"deck": 1, "collection": 1, "all": 3} and st["last"] is None


async def test_enrich_scopes_to_deck_cards_and_sets_only_the_fields(db):
    await seed(db)
    fake = Fake({"a": {"1": FIELDS, "2": FIELDS}, "b": {"1": FIELDS}})
    stats = await catalog_enrich.enrich("deck", fake)
    assert fake.calls == [("a", {"1"})]
    assert stats["updated"] == 1 and stats["wanted"] == 1 and stats["failed_sets"] == []
    one = await db.cards.find_one({"_id": "pokemon:a-1"})
    assert one["evolves_from"] == "Bulbasaur" and one["name"] == "C1" and "deck_data_at" in one
    assert "attacks" not in await db.cards.find_one({"_id": "pokemon:a-2"})   # not a deck card: untouched
    assert "attacks" not in await db.cards.find_one({"_id": "pokemon:a-9"})   # Japanese: never
    job = await db.jobs.find_one({"type": "catalog_enrich"})
    assert job["status"] == "ok"


async def test_idempotent_second_run_asks_for_nothing(db):
    await seed(db)
    fake = Fake({"a": {"1": FIELDS}})
    await catalog_enrich.enrich("deck", fake)
    again = Fake({"a": {"1": FIELDS}})
    stats = await catalog_enrich.enrich("deck", again)
    assert again.calls == [] and stats["updated"] == 0 and stats["wanted"] == 0


async def test_failed_set_does_not_stop_the_others_and_is_partial(db):
    await seed(db)
    stats = await catalog_enrich.enrich("all", Fake({"b": {"1": FIELDS}}, fail={"a"}))
    assert stats["failed_sets"] == ["a"] and stats["updated"] == 1
    assert (await db.jobs.find_one({"type": "catalog_enrich"}))["status"] == "partial"
    assert "attacks" not in await db.cards.find_one({"_id": "pokemon:a-1"})


async def test_cards_upstream_does_not_list_are_counted_not_failed(db):
    await seed(db)
    stats = await catalog_enrich.enrich("deck", Fake({"a": {}}))
    assert stats["not_upstream"] == 1 and stats["updated"] == 0 and stats["failed_sets"] == []


async def test_unknown_scope_is_refused(db):
    with pytest.raises(ValueError):
        await catalog_enrich.enrich("everything", Fake({}))
