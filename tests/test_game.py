"""Game scoping (Step 8f C): header validation, `/api/games`, and per-router isolation between pokemon and a
fake second game registered through `register_game` (MTG itself stays disabled until Step 9)."""
from datetime import datetime, timezone

import httpx
import pytest

from app import game as game_ctx
from app.config import enabled_games, register_game, settings, unregister_game
from app.main import app
from app.services.pricing import snapshots
from tests.conftest import make_card

H = {"X-Moc-Game": "fake"}
UTC = timezone.utc


@pytest.fixture(autouse=True)
def mtg_off_by_default(monkeypatch):
    """The dev `.env` may enable MTG; these tests assert the default (one game) and turn it on themselves."""
    monkeypatch.setattr(settings, "mtg_enabled", False)


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


@pytest.fixture
def fake():
    register_game("fake", "Fake", decks=False)
    yield "fake"
    unregister_game("fake")


@pytest.fixture
def fake_decks():
    register_game("fake", "Fake", decks=True)
    yield "fake"
    unregister_game("fake")


def fake_card(n="1"):
    return {**make_card("z", n), "_id": f"fake:z-{n}", "tcg": "fake", "external_id": f"z-{n}"}


async def stack(db, card, key):
    r = await db.collection_items.insert_one({
        "card_id": card["_id"], "stack_key": key, "variant": None, "language": "en", "condition": "NM",
        "grading": None, "quantity": 1, "acquired": None, "created_at": datetime.now(UTC)})
    return str(r.inserted_id)


# --- header + registry ------------------------------------------------------------------------------------

async def test_default_game_is_pokemon_and_unknown_is_400(client, fake):
    assert (await client.get("/api/collection")).status_code == 200
    assert (await client.get("/api/collection", headers={"X-Moc-Game": "pokemon"})).status_code == 200
    assert (await client.get("/api/collection", headers={"X-Moc-Game": "nope"})).status_code == 400
    assert (await client.get("/api/collection", headers=H)).status_code == 200


async def test_mtg_is_disabled_until_enabled(client, monkeypatch):
    assert (await client.get("/api/collection", headers={"X-Moc-Game": "mtg"})).status_code == 400
    monkeypatch.setattr(settings, "mtg_enabled", True)
    assert (await client.get("/api/collection", headers={"X-Moc-Game": "mtg"})).status_code == 200


async def test_games_endpoint_lists_enabled_games(client, fake):
    body = (await client.get("/api/games")).json()
    assert body["default"] == "pokemon"
    assert [g["id"] for g in body["games"]] == ["pokemon", "fake"]
    assert body["games"][0] == {"id": "pokemon", "label": "Pokémon", "decks": True, "deck_cards": True, "deck_kind": "pokemon"}
    assert set(enabled_games()) == {"pokemon", "fake"}


async def test_games_endpoint_lists_planned_games_as_not_enabled(client):
    planned = (await client.get("/api/games")).json()["planned"]
    assert planned and all(set(p) == {"id", "label"} for p in planned)
    assert {"yugioh", "lorcana"} <= {p["id"] for p in planned}
    assert not {"pokemon", "mtg"} & {p["id"] for p in planned}   # a game that exists is never "soon"


async def test_mtg_has_a_commander_builder_not_the_pokemon_one(client, monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)
    body = (await client.get("/api/games")).json()
    mtg = next(g for g in body["games"] if g["id"] == "mtg")
    assert mtg["decks"] is True and mtg["deck_cards"] is True and mtg["deck_kind"] == "commander"
    M = {"X-Moc-Game": "mtg"}
    assert (await client.get("/api/deck-cards", headers=M)).status_code == 200
    assert (await client.get("/api/decks", headers=M)).status_code == 404
    assert (await client.get("/api/deck-listings", headers=M)).status_code == 404


async def test_one_game_by_default(client):
    assert [g["id"] for g in (await client.get("/api/games")).json()["games"]] == ["pokemon"]


def test_gf_filter_matches_missing_game_only_for_default():
    assert game_ctx.gf("pokemon") == {"game": {"$in": ["pokemon", None]}}
    assert game_ctx.gf("fake") == {"game": "fake"}
    with game_ctx.use_game("fake"):
        assert game_ctx.current() == "fake"
    assert game_ctx.current() == "pokemon"


# --- isolation ---------------------------------------------------------------------------------------------

async def test_collection_is_scoped_by_card_tcg(db, client, fake):
    poke = make_card("a", "1")
    await db.cards.insert_many([poke, fake_card()])
    await stack(db, poke, "k1")
    await stack(db, fake_card(), "k2")
    a = (await client.get("/api/collection")).json()
    b = (await client.get("/api/collection", headers=H)).json()
    assert [i["card"]["_id"] for i in a["items"]] == ["pokemon:a-1"]
    assert [i["card"]["_id"] for i in b["items"]] == ["fake:z-1"]


async def test_wishlist_is_per_game(db, client, fake):
    await db.cards.insert_many([make_card("a", "1"), fake_card()])
    assert (await client.post("/api/wishlist", json={"card_id": "pokemon:a-1"})).status_code == 201
    assert (await client.post("/api/wishlist", json={"card_id": "fake:z-1"}, headers=H)).status_code == 201
    assert [w["card_id"] for w in (await client.get("/api/wishlist")).json()] == ["pokemon:a-1"]
    assert [w["card_id"] for w in (await client.get("/api/wishlist", headers=H)).json()] == ["fake:z-1"]
    assert {d["game"] async for d in db.wishlist.find()} == {"pokemon", "fake"}


async def test_alerts_are_per_game(db, client, fake):
    body = {"scope": "total", "op": "above", "threshold": 5000}
    assert (await client.post("/api/alerts", json=body)).status_code in (200, 201)
    assert len((await client.get("/api/alerts")).json()) == 1
    assert (await client.get("/api/alerts", headers=H)).json() == []


async def test_decks_are_pokemon_only_by_default(client, fake):
    assert (await client.get("/api/decks", headers=H)).status_code == 404
    assert (await client.get("/api/deck-cards", headers=H)).status_code == 404
    assert (await client.get("/api/deck-listings", headers=H)).status_code == 404
    assert (await client.get("/api/decks")).status_code == 200


async def test_decks_and_deck_cards_are_per_game(db, client, fake_decks):
    await db.cards.insert_many([make_card("a", "1"), fake_card()])
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:a-1", "quantity": 2})
    await client.post("/api/scan/add-deck", json={"card_id": "fake:z-1", "quantity": 1}, headers=H)
    assert [i["quantity"] for i in (await client.get("/api/deck-cards")).json()["items"]] == [2]
    assert [i["quantity"] for i in (await client.get("/api/deck-cards", headers=H)).json()["items"]] == [1]
    await client.post("/api/decks", json={"name": "P"})
    await client.post("/api/decks", json={"name": "F"}, headers=H)
    assert [d["name"] for d in (await client.get("/api/decks")).json()] == ["P"]
    assert [d["name"] for d in (await client.get("/api/decks", headers=H)).json()] == ["F"]
    assert {d["game"] async for d in db.deck_cards.find()} == {"pokemon", "fake"}


async def test_deck_cards_same_card_two_games_do_not_merge(db, client, fake_decks):
    """stack_key is per card id, but the unique key now carries the game too."""
    await db.cards.insert_one(make_card("a", "1"))
    await client.post("/api/scan/add-deck", json={"card_id": "pokemon:a-1", "quantity": 1})
    assert await db.deck_cards.count_documents({"game": "pokemon"}) == 1


async def test_scan_session_is_per_game(db, client, fake):
    r = await client.post("/api/scan/sessions", json={"mode": "raw"})
    assert r.status_code == 201
    assert (await client.get("/api/scan/session")).json()["session"]["id"] == r.json()["id"]
    assert (await client.get("/api/scan/session", headers=H)).json() == {"session": None}
    assert (await db.scan_sessions.find_one())["game"] == "pokemon"


async def test_publish_queue_is_per_game(db, client, fake):
    now = datetime.now(UTC)
    base = {"item_id": "x", "card_id": None, "state": "confirmed", "mode": "create", "url": None, "payload": {}, "photos": 1,
            "error": None, "created_at": now, "updated_at": now}
    await db.publish_queue.insert_many([{**base, "game": "pokemon", "item_id": "a"}, {**base, "game": "fake", "item_id": "b"}])
    assert [q["item_id"] for q in (await client.get("/api/publish/queue")).json()] == ["a"]
    assert [q["item_id"] for q in (await client.get("/api/publish/queue", headers=H)).json()] == ["b"]


async def test_openings_are_per_game(db, client, fake):
    now = datetime.now(UTC)
    base = {"card_id": "c", "name": "Box", "quantity": 1, "date": "2026-11-01", "note": None, "extras": None,
            "acquired": None, "pulls": [], "created_at": now}
    await db.openings.insert_many([{**base, "game": "pokemon", "name": "P box"}, {**base, "game": "fake", "name": "F box"}])
    assert [o["name"] for o in (await client.get("/api/openings")).json()] == ["P box"]
    assert [o["name"] for o in (await client.get("/api/openings", headers=H)).json()] == ["F box"]


async def test_sealed_entries_are_per_game(db, client, fake):
    base = {"kind": "sealed", "search_text": "x", "name_norm": "x", "set": {"id": "sealed:z", "ref_id": "z"}, "language": "en"}
    await db.cards.insert_many([{**base, "_id": "sealed:pokemon:en:z:etb", "tcg": "pokemon", "name": "P etb"},
                                {**base, "_id": "sealed:fake:en:z:etb", "tcg": "fake", "name": "F etb"}])
    assert [e["name"] for e in (await client.get("/api/sealed")).json()] == ["P etb"]
    assert [e["name"] for e in (await client.get("/api/sealed", headers=H)).json()] == ["F etb"]


async def test_reprice_table_only_lists_the_games_stacks(db, client, fake):
    listing = {"status": "listed", "listings": [{"platform": "vinted", "asking_price": 500, "currency": "EUR"}]}
    for card, key in ((make_card("a", "1"), "k1"), (fake_card(), "k2")):
        await db.cards.insert_one(card)
        await db.collection_items.insert_one({"card_id": card["_id"], "stack_key": key, "variant": None, "language": "en",
                                              "condition": "NM", "grading": None, "quantity": 1, "acquired": None,
                                              "sale": listing, "created_at": datetime.now(UTC)})
    assert [r["card_id"] for r in (await client.get("/api/reprice")).json()["rows"]] == ["pokemon:a-1"]
    assert [r["card_id"] for r in (await client.get("/api/reprice", headers=H)).json()["rows"]] == ["fake:z-1"]


async def test_deck_listings_and_exits_are_per_game(db, client, fake_decks):
    now = datetime.now(UTC)
    base = {"kind": "single", "deck_ids": [], "level": None, "discount_pct": 0, "title": "t", "description": "d", "price": 100,
            "currency": "EUR", "state": "draft", "url": None, "created_at": now, "updated_at": now}
    await db.deck_listings.insert_many([{**base, "game": "pokemon", "title": "P"}, {**base, "game": "fake", "title": "F"}])
    assert [d["title"] for d in (await client.get("/api/deck-listings")).json()] == ["P"]
    assert [d["title"] for d in (await client.get("/api/deck-listings", headers=H)).json()] == ["F"]
    await db.deck_exits.insert_many([{"game": "pokemon", "title": "P", "created_at": now}, {"game": "fake", "title": "F", "created_at": now}])
    assert [e["title"] for e in (await client.get("/api/deck-listings/exits")).json()] == ["P"]
    assert [e["title"] for e in (await client.get("/api/deck-listings/exits", headers=H)).json()] == ["F"]


async def test_cards_search_and_sets_default_to_the_game(db, client, fake):
    await db.cards.insert_many([make_card("a", "1"), fake_card()])
    assert [c["id"] for c in (await client.get("/api/cards")).json()["items"]] == ["pokemon:a-1"]
    assert [c["id"] for c in (await client.get("/api/cards", headers=H)).json()["items"]] == ["fake:z-1"]


async def test_collection_move_to_deck_refused_without_decks(db, client, fake):
    card = fake_card()
    await db.cards.insert_one(card)
    sid = await stack(db, card, "k9")
    r = await client.post(f"/api/collection/{sid}/move-to-deck", json={"quantity": 1}, headers=H)
    assert r.status_code == 404


async def test_snapshots_one_per_game_and_date(db, client, fake):
    await db.cards.insert_many([make_card("a", "1"), fake_card()])
    await stack(db, make_card("a", "1"), "k1")
    await stack(db, fake_card(), "k2")
    for g in ("pokemon", "fake"):
        with game_ctx.use_game(g):
            await snapshots.take_snapshot(db)
    assert await db.collection_snapshots.count_documents({}) == 2
    assert [s["item_count"] for s in (await client.get("/api/dashboard/history")).json()] == [1]
    assert len((await client.get("/api/dashboard/history", headers=H)).json()) == 1


async def test_collection_exits_are_per_game(db, client, fake):
    poke = make_card("a", "1")
    await db.cards.insert_many([poke, fake_card()])
    a, b = await stack(db, poke, "k1"), await stack(db, fake_card(), "k2")
    assert (await client.post(f"/api/collection/{a}/remove", json={"reason": "removed"})).status_code in (200, 204)
    assert len((await client.get("/api/collection/exits")).json()) == 1
    assert (await client.get("/api/collection/exits", headers=H)).json() == []
