"""Deck proposals (8d): pure engine + API. No network."""
import httpx
import pytest

from app.main import app
from app.providers.catalog.pokemontcg import map_card
from app.services.decks import deck_rules
from app.services.decks import proposals as dp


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
    pool = [{**mon("a", "Charmander", 3), "attacks": [atk(("Fire",), 70)]}, {**mon("a2", "Charmander", 3), "attacks": [atk(("Fire",), 70)]}, trainer("t3", "Ace1", 2, ("Item", "ACE SPEC")), trainer("t4", "Ace2", 2, ("Item", "ACE SPEC"))]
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


# ---- v2: lines across sets, prints, types, trainers, archetypes ----
def atk(cost, dmg, effect=None):
    return {"name": "A", "cost": list(cost), "damage": str(dmg), "effect": effect}


def card(sid, name, qty, sub=("Basic",), types=("Water",), frm=None, attacks=None, hp=60, mark="G"):
    e = mon(sid, name, qty, sub, types, frm)
    e["attacks"] = attacks if attacks is not None else [atk((types[0],), 30)]
    e.update(hp=str(hp), regulation_mark=mark, trainer_type=None, effect_text=None)
    return e


def tnr(sid, name, qty, text, tt="Supporter"):
    e = trainer(sid, name, qty, (tt,))
    e.update(trainer_type=tt, effect_text=text)
    return e


FILLER = [tnr(f"s{i}", f"Draw{i}", 3, f"Draw {2 + i % 3} cards.") for i in range(6)] + \
         [tnr(f"i{i}", f"Ball{i}", 4, "Search your deck for a Basic Pokémon, reveal it, and put it into your hand.", "Item") for i in range(4)]


def names(c):
    return {e["name"] for e in c["entries"]}


def test_line_uses_prints_from_different_sets_and_two_plus_two():
    pool = [card("h1", "Horsea", 2), card("h2", "Horsea", 2), card("s1", "Seadra", 3, ("Stage 1",), frm="Horsea", attacks=[atk(("Water", "Water"), 90)]),
            card("k1", "Kingdra", 2, ("Stage 2",), frm="Seadra", attacks=[atk(("Water", "Water", "Water"), 150)])] + FILLER
    out = dp.propose(pool, "Water", "advanced", "casual", 1, ev)
    c = out["candidates"][0]
    qty = lambda n: sum(e["quantity"] for e in c["entries"] if e["name"] == n)   # noqa: E731
    assert (qty("Horsea"), qty("Seadra"), qty("Kingdra")) == (4, 3, 2)
    assert {e["stack_id"] for e in c["entries"] if e["name"] == "Horsea"} == {"h1", "h2"}
    assert c["archetype"] == "evolution" and any("Horsea" in w and "4-3-2" in w for w in c["why"])


def test_owner_named_evolution_needs_the_exact_name_chain():
    pool = [card("b1", "Erika's Bellsprout", 4, types=("Grass",)), card("w1", "Weepinbell", 3, ("Stage 1",), types=("Grass",), frm="Bellsprout")] + FILLER
    out = dp.propose(pool, "Grass", "advanced", "casual", 3, ev)
    assert not any("Weepinbell" in names(c) for c in out["candidates"])           # a plain Weepinbell cannot evolve Erika's Bellsprout
    assert {"kind": "pokemon", "name": "Weepinbell", "needs": "Bellsprout", "copies": 3, "type": "Grass"} in out["hints"]
    pool2 = [card("b1", "Erika's Bellsprout", 4, types=("Grass",)), card("w2", "Erika's Weepinbell", 3, ("Stage 1",), types=("Grass",), frm="Erika's Bellsprout")] + FILLER
    c = dp.propose(pool2, "Grass", "advanced", "casual", 1, ev)["candidates"][0]
    assert {"Erika's Bellsprout", "Erika's Weepinbell"} <= names(c)


def test_four_by_name_counts_owner_named_separately():
    pool = [card("a", "Bellsprout", 4, types=("Grass",), attacks=[atk(("Grass",), 70)]), card("b", "Erika's Bellsprout", 4, types=("Grass",), attacks=[atk(("Grass",), 70)])] + FILLER      # 12.33 M3: a Basic under 70 is capped at 2
    c = dp.propose(pool, "Grass", "advanced", "casual", 1, ev)["candidates"][0]
    assert sum(e["quantity"] for e in c["entries"] if e["name"] == "Bellsprout") == 4
    assert sum(e["quantity"] for e in c["entries"] if e["name"] == "Erika's Bellsprout") == 4


def test_mono_type_picks_the_water_print_not_the_darkness_one():
    pool = [card("d", "Sneasel", 5, types=("Darkness",), attacks=[atk(("Darkness",), 60)]),
            card("w", "Sneasel", 3, types=("Water",), attacks=[atk(("Water",), 20)])] + FILLER
    c = dp.propose(pool, "Water", "advanced", "casual", 1, ev)["candidates"][0]
    assert {e["stack_id"] for e in c["entries"] if e["name"] == "Sneasel"} == {"w"}
    assert set(c["deck"]["energy"]) == {"Water"}


def test_best_print_first_by_damage_per_energy():
    pool = [card("weak", "Snorunt", 4, attacks=[atk(("Water", "Water"), 20)]), card("strong", "Snorunt", 2, attacks=[atk(("Water",), 40)])] + FILLER
    c = dp.propose(pool, "Water", "beginner", "casual", 1, ev)["candidates"][0]
    by = {e["stack_id"]: e["quantity"] for e in c["entries"] if e["name"] == "Snorunt"}
    assert by == {"strong": 2, "weak": 2}


def test_unpayable_attackers_are_left_out():
    pool = [card("x", "Heavy", 4, attacks=[atk(("Water",) * 5, 300)]), card("y", "Light", 4, attacks=[atk(("Water",), 20)])] + FILLER
    c = dp.propose(pool, "Water", "intermediate", "casual", 1, ev)["candidates"][0]
    assert "Heavy" not in names(c) and "Light" in names(c)


def test_dead_trainers_are_not_picked_but_live_ones_are():
    dead = [tnr("g", "Team Rocket's Giovanni", 4, "Switch your Active Team Rocket's Pokémon with 1 of your Benched Team Rocket's Pokémon."),
            tnr("m", "Mela", 3, "Attach a Basic {R} Energy card from your discard pile to 1 of your Pokémon."),
            tnr("f", "Fantina", 2, "You can use this card only if you have 10 or more cards in the Lost Zone."),
            tnr("t", "Tyme", 2, "Your opponent guesses that Pokémon's HP.")]
    pool = [card("a", "Horsea", 4)] + FILLER + dead
    c = dp.propose(pool, "Water", "beginner", "casual", 1, ev)["candidates"][0]
    assert not names(c) & {"Team Rocket's Giovanni", "Mela", "Fantina", "Tyme"}
    rocket = [card("r", "Team Rocket's Ekans", 4, types=("Water",))] + FILLER + dead[:1]
    c2 = dp.propose(rocket, "Water", "beginner", "casual", 1, ev)["candidates"][0]
    assert "Team Rocket's Giovanni" in names(c2)


def test_trainers_between_20_and_26_with_roles():
    pool = [card("a", "Horsea", 4), card("b", "Magikarp", 4), card("c", "Wooper", 4), card("d", "Staryu", 4), card("e", "Psyduck", 4)] + FILLER + \
           [tnr("sw", "Switch", 4, "Switch your Active Pokémon with 1 of your Benched Pokémon.", "Item"),
            tnr("nr", "Night Stretcher", 2, "Put a Pokémon or a Basic Energy card from your discard pile into your hand.", "Item")]
    c = dp.propose(pool, "Water", "beginner", "casual", 1, ev)["candidates"][0]
    n_tr = sum(e["quantity"] for e in c["entries"] if e["supertype"] == "Trainer")
    assert 20 <= n_tr <= 26
    assert c["roles"]["core"] >= 8 and c["roles"]["switch"] >= 1 and c["roles"]["recover"] >= 1
    assert any("Trainers (" in w and "Supporters)" in w for w in c["why"])


def test_candidates_differ_in_shape_and_main_line():
    pool = [card("a1", "Horsea", 4), card("a2", "Seadra", 3, ("Stage 1",), frm="Horsea", attacks=[atk(("Water",), 90)]),
            card("b1", "Snom", 4), card("b2", "Frosmoth", 3, ("Stage 1",), frm="Snom", attacks=[atk(("Water",), 80)]),
            card("c1", "Magikarp", 4, attacks=[atk(("Water",), 60)]), card("d1", "Wooper", 4, attacks=[atk(("Water",), 50)])] + FILLER
    out = dp.propose(pool, "Water", "intermediate", "casual", 3, ev)
    assert sorted(c["archetype"] for c in out["candidates"]) == ["balanced", "beatdown", "evolution"]      # 12.31 L7: shapes by score, not by slot
    roots = [c["why"][1] for c in out["candidates"]]
    assert len(set(roots)) == 3                                    # three different main lines
    beat = next(c for c in out["candidates"] if c["archetype"] == "beatdown")
    assert "→" not in beat["why"][1]                              # the main line is a plain Basic; a complete line only fills what plain Basics cannot (12.17)
    for e in beat["entries"]:                                     # and every Stage 1 comes with its Basic
        if "Stage 1" in e["subtypes"]:
            assert sum(x["quantity"] for x in beat["entries"] if x["name"] == e["evolves_from"]) >= e["quantity"]


def test_one_card_away_lists_evolutions_without_their_pre_evolution():
    pool = [card("m", "Masquerain", 2, ("Stage 1",), frm="Surskit"), card("c", "Cranidos", 2, frm="Unidentified Fossil"), card("h", "Horsea", 4)] + FILLER
    out = dp.propose(pool, "Water", "advanced", "casual", 1, ev)
    assert [h for h in out["hints"] if h["kind"] == "pokemon"] == [{"kind": "pokemon", "name": "Masquerain", "needs": "Surskit", "copies": 2, "type": "Water"}]   # fossils are not a line


# ---- v3: types per candidate, second type, count, seed, energy images ----
def multi_pool():
    """Water, Fire and Grass each with a full line + Basics, so every type can carry a deck."""
    out = list(FILLER)
    for t, (a, b, c) in {"Water": ("Horsea", "Seadra", "Kingdra"), "Fire": ("Charmander", "Charmeleon", "Charizard"), "Grass": ("Bulbasaur", "Ivysaur", "Venusaur")}.items():
        out += [card(f"{t}1", a, 4, types=(t,)), card(f"{t}2", b, 3, ("Stage 1",), types=(t,), frm=a, attacks=[atk((t, t), 80)]),
                card(f"{t}3", c, 2, ("Stage 2",), types=(t,), frm=b, attacks=[atk((t, t, t), 160)]),
                card(f"{t}4", f"{t}ling", 4, types=(t,), attacks=[atk((t,), 70)]), card(f"{t}5", f"{t}ito", 4, types=(t,), attacks=[atk((t,), 60)]),
                card(f"{t}6", f"{t}pup", 4, types=(t,), attacks=[atk((t,), 60)]),         # 12.31 L3: a second line, so an evolution deck has 10+ line cards, 6+ evolved
                card(f"{t}7", f"{t}dog", 4, ("Stage 1",), types=(t,), frm=f"{t}pup", attacks=[atk((t, t), 90)])]
    return out


def deck_types(c):
    return set(c["deck"]["energy"])


def test_auto_theme_spreads_candidates_over_types():
    out = dp.propose(multi_pool(), None, "advanced", "casual", 3, ev)
    assert len(out["candidates"]) == 3
    assert len({frozenset(deck_types(c)) for c in out["candidates"]}) >= 2          # not all one colour


def test_explicit_type_theme_stays_mono():
    for c in dp.propose(multi_pool(), "Fire", "advanced", "casual", 3, ev)["candidates"]:
        assert deck_types(c) == {"Fire"}


def test_candidates_share_few_pokemon_names():
    cs = dp.propose(multi_pool(), None, "advanced", "casual", 3, ev)["candidates"]
    mons = [{e["name"] for e in c["entries"] if e["supertype"] == "Pokémon"} for c in cs]
    for i in range(len(mons)):
        for j in range(i + 1, len(mons)):
            assert len(mons[i] & mons[j]) / min(len(mons[i]), len(mons[j])) <= 0.6


def test_two_type_engine_needs_a_complete_second_line(monkeypatch):
    monkeypatch.setattr("app.services.decks.deck_pokemon.DUAL_HARD", 0)                          # 12.33 M6 (hard-hitter floor) is tested in test_deck_m; this pool has few 100+ attacks
    out = dp.propose(multi_pool(), None, "advanced", "casual", 7, ev)      # 12.31 L7: a two-type deck competes on score, so ask for more candidates
    duo = [c for c in out["candidates"] if c["archetype"] == "dual"]
    assert duo and len(deck_types(duo[0])) == 2 and total(duo[0]) == 60
    lines = {"Water": {"Horsea", "Seadra", "Kingdra"}, "Fire": {"Charmander", "Charmeleon", "Charizard"}, "Grass": {"Bulbasaur", "Ivysaur", "Venusaur"}}
    mons = {e["name"] for e in duo[0]["entries"]}
    assert sum(1 for t in deck_types(duo[0]) if len(lines[t] & mons) >= 2) == 2        # both types carry an evolution line
    # beginner level and an explicit type never produce one; neither does a pool where only one type has a line
    assert not [c for c in dp.propose(multi_pool(), None, "beginner", "casual", 4, ev)["candidates"] if c["archetype"] == "dual"]
    assert not [c for c in dp.propose(multi_pool(), "Fire", "advanced", "casual", 4, ev)["candidates"] if c["archetype"] == "dual"]
    lone = [c for c in multi_pool() if c["stack_id"] not in {"Water2", "Water3", "Grass2", "Grass3"}]
    assert not [c for c in dp.propose(lone, None, "advanced", "casual", 4, ev)["candidates"] if c["archetype"] == "dual"]


def test_pokemon_count_varies_with_the_archetype():
    # the archetype's Pokémon target differs; the final count can be levelled up by the 12.19 F5 fill when this thin Trainer pool leaves energy above 16
    cs = {c["archetype"]: c["p_want"] for c in dp.propose(multi_pool(), "Water", "advanced", "casual", 3, ev)["candidates"]}
    assert len(set(cs.values())) >= 2 and all(12 <= n <= 20 for n in cs.values())


def test_evolution_engine_uses_up_to_three_lines():
    c = next(c for c in dp.propose(multi_pool(), None, "advanced", "casual", 3, ev)["candidates"] if c["archetype"] == "evolution")
    evolving = {e["evolves_from"] for e in c["entries"] if e.get("evolves_from")}
    assert len(evolving) >= 2


def test_seed_is_deterministic_and_changes_the_decks():
    run = lambda s: dp.propose(multi_pool(), None, "advanced", "casual", 3, ev, seed=s)   # noqa: E731
    assert [c["deck"] for c in run(3)["candidates"]] == [c["deck"] for c in run(3)["candidates"]]
    assert [c["deck"] for c in run(0)["candidates"]] == [c["deck"] for c in dp.propose(multi_pool(), None, "advanced", "casual", 3, ev)["candidates"]]
    assert any([c["deck"]["name"] for c in run(s)["candidates"]] != [c["deck"]["name"] for c in run(0)["candidates"]] for s in (1, 2, 3, 4, 5))


async def test_energy_images_newest_english_with_image(db, client):
    from app.services.decks import decks
    mk = lambda i, t, date, **x: {"_id": i, "tcg": "pokemon", "name": f"{t} Energy", "supertype": "Energy", "subtypes": ["Basic"],   # noqa: E731
                                  "images": {"small": f"http://img/{i}"}, "set": {"release_date": date}, **x}
    await db.cards.insert_many([mk("old", "Water", "2020/01/01"), mk("new", "Water", "2024/01/01"), mk("ja", "Water", "2025/01/01", language="ja"), mk("fire", "Fire", "2023/01/01")])
    got = await decks.energy_images(db, ["Water", "Fire", "Grass"])
    assert got == {"Water": "http://img/new", "Fire": "http://img/fire", "Grass": None}


async def test_proposals_api_returns_energy_images_and_takes_a_seed(db, client):
    await seed(db, client)
    await db.cards.insert_one({"_id": "e1", "tcg": "pokemon", "name": "Fire Energy", "supertype": "Energy", "subtypes": ["Basic"], "images": {"small": "http://img/e1"}, "set": {"release_date": "2024/01/01"}})
    r = await client.post("/api/decks/proposals", json={"theme": "Fire", "count": 1, "seed": 4})
    assert r.status_code == 200
    assert r.json()["energy_images"]["Fire"] == "http://img/e1"
