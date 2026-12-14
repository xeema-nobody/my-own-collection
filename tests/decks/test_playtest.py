"""Virtual playtest + Monte-Carlo odds (Step 8c). Pure engine tests + router tests; seeded, no network."""
import httpx
import pytest

from app.main import app
from app.services.decks.deck_rules import analyse
from app.services.decks.playtest import (
    PlaytestError,
    act,
    expand,
    p_no_basic,
    start,
    stats,
    validate,
)
from tests.decks.test_deck_rules import e
from tests.decks.test_decks import inv, new_deck


def deck60(basics=8, energy=12):
    """basics Basic Pokémon + trainers to 60 - energy, plus virtual energy."""
    entries = [e("Pikachu", basics)] + [e(f"Item{i}", 1, "Trainer", ()) for i in range(60 - energy - basics)]
    return entries, {"Lightning": energy}


def cards60(**kw):
    return expand(*deck60(**kw))


def test_expand_slots_kinds_and_virtual_energy():
    cards = cards60()
    assert len(cards) == 60 and [c["slot"] for c in cards] == list(range(60))
    assert sum(c["kind"] == "basic" for c in cards) == 8 and sum(c["kind"] == "energy" for c in cards) == 12
    assert any(c["name"] == "Lightning Energy" for c in cards)


def test_start_zones_partition_and_basic_in_hand():
    cards = cards60()
    for seed in range(50):
        s = start(cards, seed)
        z = s["zones"]
        assert len(z["hand"]) == 7 and len(z["prizes"]) == 6 and len(z["deck"]) == 47 and z["discard"] == []
        assert sorted(z["hand"] + z["prizes"] + z["deck"]) == list(range(60))
        assert any(cards[x]["kind"] == "basic" for x in z["hand"]) and s["turn"] == 1


def test_same_seed_same_game_other_seed_differs():
    cards = cards60()
    assert start(cards, 7) == start(cards, 7)
    assert start(cards, 7)["zones"] != start(cards, 8)["zones"]


def test_mulligans_counted_with_one_basic():
    cards = cards60(basics=1)
    runs = [start(cards, s) for s in range(40)]
    assert max(r["mulligans"] for r in runs) > 0
    assert all(any(cards[x]["kind"] == "basic" for x in r["zones"]["hand"]) for r in runs)


def test_no_basic_or_tiny_deck_rejected():
    with pytest.raises(PlaytestError):
        start(expand([e("Potion", 20, "Trainer", ())], {}), 1)
    with pytest.raises(PlaytestError):
        start(expand([e("Pikachu", 5)], {}), 1)


def test_turn_flow_draw_discard_prize_and_deck_out():
    cards = cards60()
    s = start(cards, 3)
    top = s["zones"]["deck"][0]
    s = act(cards, s, "next_turn")           # turn 1 had no draw; turn 2 draws the top card
    assert s["turn"] == 2 and s["zones"]["hand"][-1] == top and len(s["zones"]["deck"]) == 46
    h = s["zones"]["hand"][0]
    s = act(cards, s, "discard", h)
    assert s["zones"]["discard"] == [h] and h not in s["zones"]["hand"]
    p = s["zones"]["prizes"][2]
    s = act(cards, s, "take_prize", p)
    assert p in s["zones"]["hand"] and len(s["zones"]["prizes"]) == 5
    s = act(cards, s, "take_prize")
    assert len(s["zones"]["prizes"]) == 4
    assert sorted(sum(s["zones"].values(), [])) == list(range(60))
    for _ in range(60):
        s = act(cards, s, "draw")
    assert s["zones"]["deck"] == [] and s.get("deck_out") and any("deck out" in x for x in s["log"])


def test_bad_actions_and_tampered_state():
    cards = cards60()
    s = start(cards, 1)
    with pytest.raises(PlaytestError):
        act(cards, s, "discard", s["zones"]["deck"][0])      # not in hand
    with pytest.raises(PlaytestError):
        act(cards, s, "take_prize", s["zones"]["hand"][0])   # not a prize
    with pytest.raises(PlaytestError):
        act(cards, s, "shuffle")
    dup = {**s, "zones": {**s["zones"], "hand": s["zones"]["hand"] + [s["zones"]["hand"][0]]}}
    with pytest.raises(PlaytestError):
        validate(cards, dup)
    with pytest.raises(PlaytestError):
        validate(cards, {"zones": {}})
    s["zones"]["prizes"] = []
    with pytest.raises(PlaytestError):
        validate(cards, s)   # slots missing = a different deck
    full = start(cards, 1)
    full["zones"]["hand"] += full["zones"]["prizes"]; full["zones"]["prizes"] = []
    with pytest.raises(PlaytestError):
        act(cards, full, "take_prize")


def test_stats_deterministic_and_match_hypergeometric():
    cards = cards60(basics=6)
    a, b = stats(cards, 4000, 11), stats(cards, 4000, 11)
    assert a == b
    exact = 1 - p_no_basic(60, 6)
    assert abs(a["p_basic_opening"] - exact) < 0.03
    assert 0 < a["p_energy_turn2"] <= 1 and a["p_basic_and_energy_opening"] <= a["p_basic_opening"]
    assert a["mean_mulligans"] > 0
    many = stats(cards60(basics=20), 4000, 2)["p_basic_opening"]
    assert abs(many - (1 - p_no_basic(60, 20))) < 0.02 and many > a["p_basic_opening"]


def test_verdict_gets_odds_and_warns_on_few_basics():
    cards = cards60(basics=1)
    st = stats(cards, 500, 5)
    ent, en = deck60(basics=1)
    rep = analyse({"energy": en}, ent, stats=st)
    assert rep["ready"] and "odds_basic" in {m["code"] for m in rep["warnings"]} and "Basic in opening hand" in rep["verdict"]
    good = analyse({"energy": en}, ent, stats={"p_basic_opening": 0.95, "p_energy_turn2": 0.9, "n": 1})
    assert not {"odds_basic", "odds_energy"} & {m["code"] for m in good["warnings"] + good["info"]}
    low_e = analyse({"energy": en}, ent, stats={"p_basic_opening": 0.95, "p_energy_turn2": 0.5, "n": 1})
    assert "odds_energy" in {m["code"] for m in low_e["warnings"]}
    assert analyse({"energy": en}, ent)["playtest"] is None


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def ready_deck(db, client, basics=8):
    """A 60-card deck through the real API: a Pikachu stack, trainers, virtual energy."""
    sid = await inv(db, client, "p", "1", basics)
    did = await new_deck(client, "P")
    cards = [{"stack_id": sid, "quantity": min(basics, 4)}]
    for i in range(2, 2 + (60 - 12 - min(basics, 4) + 3) // 4):
        s = await inv(db, client, "p", str(i), 4, name=f"Trainer {i}", supertype="Trainer", subtypes=["Item"], types=[], attacks=None)
        cards.append({"stack_id": s, "quantity": 4})
    n = sum(c["quantity"] for c in cards)
    await client.put(f"/api/decks/{did}/cards", json={"cards": cards})
    await client.patch(f"/api/decks/{did}", json={"energy": {"Lightning": 60 - n}})
    return did


async def test_api_unready_deck_409_and_unknown_404(db, client):
    did = await new_deck(client)
    r = await client.post(f"/api/decks/{did}/playtest/start", json={})
    assert r.status_code == 409 and "ready" in r.json()["detail"]
    assert (await client.post("/api/decks/nope/playtest/start", json={})).status_code == 404


async def test_api_playtest_flow_and_report_odds(db, client):
    did = await ready_deck(db, client)
    rep = (await client.get(f"/api/decks/{did}/report")).json()
    assert rep["ready"] and rep["playtest"]["n"] == 500 and "Basic in opening hand" in rep["verdict"]
    assert (await client.get(f"/api/decks/{did}/report")).json()["playtest"] == rep["playtest"]   # stable
    r = (await client.post(f"/api/decks/{did}/playtest/start", json={"seed": 5})).json()
    assert len(r["cards"]) == 60 and len(r["state"]["zones"]["hand"]) == 7
    assert (await client.post(f"/api/decks/{did}/playtest/start", json={"seed": 5})).json() == r
    a = await client.post(f"/api/decks/{did}/playtest/act", json={"state": r["state"], "action": "next_turn"})
    assert a.status_code == 200 and a.json()["state"]["turn"] == 2 and len(a.json()["state"]["zones"]["hand"]) == 8
    bad = await client.post(f"/api/decks/{did}/playtest/act", json={"state": r["state"], "action": "discard", "slot": r["state"]["zones"]["deck"][0]})
    assert bad.status_code == 422
    assert (await client.post(f"/api/decks/{did}/playtest/act", json={"state": {}, "action": "draw"})).status_code == 422
    s = (await client.get(f"/api/decks/{did}/playtest/stats", params={"n": 200, "seed": 1})).json()
    assert s["n"] == 200 and 0 <= s["p_basic_opening"] <= 1
    assert (await client.get(f"/api/decks/{did}/playtest/stats", params={"n": 5})).status_code == 422
    assert (await client.post(f"/api/decks/{did}/playtest/start", json={"seed": -1})).status_code == 422
