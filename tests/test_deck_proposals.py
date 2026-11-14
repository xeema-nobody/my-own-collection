"""Deck proposals (8d): pure engine + API. No network."""
import httpx
import pytest

from app.main import app
from app.providers.catalog.pokemontcg import map_card
from app.services import deck_proposals as dp
from app.services import deck_rules


def mon(sid, name, qty, sub=("Basic",), types=("Fire",), frm=None, cost=("Fire",), value=None, ab=()):
    return {"stack_id": sid, "card_id": f"c:{sid}", "name": name, "supertype": "Pokémon", "subtypes": list(sub), "types": list(types),
            "evolves_from": frm, "attacks": [{"name": "A", "cost": list(cost)}], "abilities": [{"name": a} for a in ab],
            "quantity": qty, "value": value, "has_data": True, "image": None, "set": "S", "number": "1"}


def trainer(sid, name, qty, sub=("Item",)):
    return {"stack_id": sid, "card_id": f"c:{sid}", "name": name, "supertype": "Trainer", "subtypes": list(sub), "types": [], "evolves_from": None,
            "attacks": [], "abilities": [], "quantity": qty, "value": None, "has_data": True, "image": None, "set": "S", "number": "2"}


def ev(deck, ents):
    return deck_rules.analyse(deck, ents)


POOL = [mon("a", "Charmander", 4), mon("b", "Charmeleon", 3, ("Stage 1",), frm="Charmander"),
        mon("c", "Charizard", 2, ("Stage 2",), frm="Charmeleon", ab=("Burn",)),
        mon("d", "Vulpix", 4), mon("e", "Ponyta", 4), mon("f", "Squirtle", 4, types=("Water",), cost=("Water",)),
        trainer("t1", "Potion", 4), trainer("t2", "Prof", 4, ("Supporter",)), trainer("t3", "Ace", 3, ("Item", "ACE SPEC"))]


def total(c):
    return sum(e["quantity"] for e in c["entries"]) + sum(c["deck"]["energy"].values())


def test_theme_detection():
    assert dp.detect_theme("fire", POOL) == ("type", "Fire")
    assert dp.detect_theme("Charm", POOL) == ("name", "charm")
    assert dp.detect_theme("vmax", POOL) == ("keyword", "vmax")
    assert dp.detect_theme(None, POOL) == ("auto", None)


def test_candidates_are_60_cards_legal_and_by_theme():
    out = dp.propose(POOL, "Fire", "advanced", "casual", 2, ev)
    assert len(out["candidates"]) == 2
    for c in out["candidates"]:
        assert total(c) == 60 and c["report"]["ready"], c["report"]["verdict"]
        assert not any(e["name"] == "Squirtle" for e in c["entries"])
        assert set(c["deck"]["energy"]) == {"Fire"}
        assert max(e["quantity"] for e in c["entries"]) <= 4


def test_level_and_power_caps():
    beg = dp.propose(POOL, "Fire", "beginner", "casual", 3, ev)
    names = {e["name"] for c in beg["candidates"] for e in c["entries"]}
    assert not names & {"Charmeleon", "Charizard"}
    pool = POOL + [mon("x", "Pikachu ex", 2, ("Basic", "ex"), types=("Fire",), value=40000)]
    casual = dp.propose(pool, "Fire", "advanced", "casual", 3, ev)
    assert "Pikachu ex" not in {e["name"] for c in casual["candidates"] for e in c["entries"]}
    strong = dp.propose(pool, "Fire", "advanced", "strong", 3, ev)
    assert "Pikachu ex" in {e["name"] for c in strong["candidates"] for e in c["entries"]}


def test_one_copy_rules_and_name_cap_across_prints():
    pool = [mon("a", "Charmander", 3), mon("a2", "Charmander", 3), trainer("t3", "Ace1", 2, ("Item", "ACE SPEC")), trainer("t4", "Ace2", 2, ("Item", "ACE SPEC"))]
    c = dp.propose(pool, "Fire", "beginner", "casual", 1, ev)["candidates"][0]
    assert sum(e["quantity"] for e in c["entries"] if e["name"] == "Charmander") == 4
    assert sum(e["quantity"] for e in c["entries"] if "ACE SPEC" in e["subtypes"] or e["name"].startswith("Ace")) <= 1


def test_deterministic_and_distinct_anchors():
    a = dp.propose(POOL, "Fire", "advanced", "casual", 3, ev)
    b = dp.propose(POOL, "Fire", "advanced", "casual", 3, ev)
    assert [c["deck"] for c in a["candidates"]] == [c["deck"] for c in b["candidates"]]
    assert len({c["deck"]["name"] for c in a["candidates"]}) == 3


def test_clashes_show_over_requested_single_copies():
    out = dp.propose(POOL, "Fire", "advanced", "casual", 3, ev)
    assert out["clashes"], "3 candidates from one small pool must collide"
    for c in out["clashes"]:
        assert sum(c["wanted"].values()) > c["free"]


def test_no_match_and_thin_pool():
    none = dp.propose(POOL, "Dragon", "advanced", "casual", 2, ev)
    assert none["candidates"] == [] and none["notes"]
    thin = dp.propose([mon("a", "Charmander", 2)], None, "beginner", "casual", 3, ev)
    assert len(thin["candidates"]) == 1 and total(thin["candidates"][0]) == 60
    assert any("Only 1" in n for n in thin["notes"])


# ---- API ----
@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


async def stock(db, client, num, name, qty, sub=("Basic",), types=("Fire",), **extra):
    doc = map_card({"id": f"x-{num}", "name": name, "number": str(num), "supertype": "Pokémon", "subtypes": list(sub), "types": list(types),
                    "set": {"id": "x", "name": "X", "printedTotal": 99}, "attacks": [{"name": "A", "cost": ["Fire"]}], **extra})
    await db.cards.insert_one(doc)
    await client.post("/api/scan/add-deck", json={"card_id": doc["_id"], "quantity": qty})


async def seed(db, client):
    for n, name in enumerate(["Charmander", "Vulpix", "Ponyta", "Growlithe"], 1):
        await stock(db, client, n, name, 4)


async def test_propose_writes_nothing_and_accept_reserves(db, client):
    await seed(db, client)
    r = await client.post("/api/decks/proposals", json={"theme": "Fire", "count": 2})
    assert r.status_code == 200
    out = r.json()
    assert out["candidates"] and await db.decks.count_documents({}) == 0
    c = out["candidates"][0]
    body = {k: c[k] for k in ("name", "level", "power", "theme", "energy")} | {"cards": [{"stack_id": e["stack_id"], "quantity": e["quantity"]} for e in c["cards"]]}
    d = await client.post("/api/decks/proposals/accept", json=body)
    assert d.status_code == 201 and d.json()["total"] == c["total"] and d.json()["ready"] == c["ready"]
    again = await client.post("/api/decks/proposals", json={"theme": "Fire", "count": 1})
    held = {e["stack_id"]: e["quantity"] for e in c["cards"]}
    assert all(e["quantity"] <= 4 - held.get(e["stack_id"], 0) for e in again.json()["candidates"][0]["cards"]) if again.json()["candidates"] else True


async def test_second_clashing_accept_is_409(db, client):
    await seed(db, client)
    out = (await client.post("/api/decks/proposals", json={"theme": "Fire", "count": 2})).json()
    bodies = [{k: c[k] for k in ("name", "level", "power", "theme", "energy")} | {"cards": [{"stack_id": e["stack_id"], "quantity": e["quantity"]} for e in c["cards"]]}
              for c in out["candidates"]]
    assert (await client.post("/api/decks/proposals/accept", json=bodies[0])).status_code == 201
    if out["clashes"]:
        r = await client.post("/api/decks/proposals/accept", json=bodies[1])
        assert r.status_code == 409 and "free" in r.json()["detail"]
        assert await db.decks.count_documents({}) == 1


async def test_accept_validates_energy_and_validates_before_insert(db, client):
    await seed(db, client)
    sid = (await client.get("/api/deck-cards")).json()["items"][0]["id"]
    bad = await client.post("/api/decks/proposals/accept", json={"name": "X", "energy": {"Plasma": 5}, "cards": [{"stack_id": sid, "quantity": 1}]})
    assert bad.status_code == 422
    over = await client.post("/api/decks/proposals/accept", json={"name": "X", "cards": [{"stack_id": sid, "quantity": 9}]})
    assert over.status_code == 409 and await db.decks.count_documents({}) == 0


async def test_candidate_playtest_is_stateless_and_validates(db, client):
    await seed(db, client)
    c = (await client.post("/api/decks/proposals", json={"theme": "Fire", "count": 1})).json()["candidates"][0]
    cand = {k: c[k] for k in ("name", "level", "power", "theme", "energy")} | {"cards": [{"stack_id": e["stack_id"], "quantity": e["quantity"]} for e in c["cards"]]}
    st = await client.post("/api/decks/proposals/playtest/start", json={"candidate": cand, "seed": 5})
    assert st.status_code == 200 and len(st.json()["state"]["zones"]["hand"]) == 7 and len(st.json()["cards"]) == 60
    act = await client.post("/api/decks/proposals/playtest/act", json={"candidate": cand, "state": st.json()["state"], "action": "draw"})
    assert act.status_code == 200
    stats = await client.post("/api/decks/proposals/playtest/stats", json={"candidate": cand, "n": 50, "seed": 1})
    assert stats.status_code == 200 and stats.json()["n"] == 50
    assert await db.decks.count_documents({}) == 0
    over = await client.post("/api/decks/proposals/playtest/start", json={"candidate": {**cand, "cards": [{"stack_id": cand["cards"][0]["stack_id"], "quantity": 99}]}})
    assert over.status_code == 409
    short = await client.post("/api/decks/proposals/playtest/start", json={"candidate": {**cand, "cards": cand["cards"][:1]}})
    assert short.status_code == 409
    assert (await client.post("/api/decks/proposals/playtest/act", json={"candidate": cand})).status_code == 422
