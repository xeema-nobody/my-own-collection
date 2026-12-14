"""Step 10C: set completion on own cards only (base = number <= printed total, secret = above or non-numeric)."""
import httpx
import pytest

from app.main import app
from app.services.collection import completion
from tests.conftest import make_card


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


@pytest.mark.parametrize("number,total,kind", [
    ("1", 10, "base"), ("10", 10, "base"), ("11", 10, "secret"), ("TG01", 10, "secret"), ("GG05", 10, "secret"),
    ("001", 10, "base"), ("5", None, "base"), ("TG01", None, "base"), ("", 10, "base")])
def test_number_kind(number, total, kind):
    assert completion.number_kind(number, total) == kind


async def seed(db, numbers=("1", "2", "11", "TG01"), total=10):
    await db.sets.insert_one({"_id": "pokemon:a", "tcg": "pokemon", "external_id": "a", "name": "A", "printed_total": total, "total": total + 2})
    for n in numbers:
        await db.cards.insert_one(make_card("a", n))


async def add(client, n, ownership="own", grading=None, deck=False):
    body = {"card_id": f"pokemon:a-{n}", "quantity": 1, "ownership": ownership, **({"grading": grading} if grading else {}), **({} if deck or grading else {"condition": "NM"})}
    r = await client.post("/api/scan/add-deck" if deck else "/api/collection", json=body)
    assert r.status_code == 201, r.text


async def test_sets_progress_own_only(client, db):
    await seed(db)
    await add(client, "1")                                                     # own raw, base
    await add(client, "2", ownership="selling")                                # selling: not counted
    await add(client, "11", grading={"company": "PSA", "grade": "10", "cert_number": "9"})   # own slab, secret
    await add(client, "TG01", deck=True)                                       # own deck card, secret
    r = await client.get("/api/completion/sets")
    s = next(x for x in r.json() if x["set_id"] == "a")
    assert (s["base_total"], s["base_owned"]) == (2, 1)
    assert (s["secret_total"], s["secret_owned"]) == (2, 2)
    assert s["copies"] == 3


async def test_set_cards_scope_and_show(client, db):
    await seed(db)
    await add(client, "1")
    allc = (await client.get("/api/completion/sets/a")).json()
    assert [c["number"] for c in allc["cards"]] == ["1", "2", "11", "TG01"] or {c["number"] for c in allc["cards"]} == {"1", "2", "11", "TG01"}
    assert allc["owned"] == 1 and allc["total"] == 4
    base = (await client.get("/api/completion/sets/a", params={"scope": "base"})).json()
    assert {c["number"] for c in base["cards"]} == {"1", "2"}
    sec_missing = (await client.get("/api/completion/sets/a", params={"scope": "secret", "show": "missing"})).json()
    assert {c["number"] for c in sec_missing["cards"]} == {"11", "TG01"}
    owned = (await client.get("/api/completion/sets/a", params={"show": "owned"})).json()
    assert [c["number"] for c in owned["cards"]] == ["1"] and owned["cards"][0]["copies"] == 1


async def test_set_cards_where(client, db):
    await seed(db)
    p = (await client.post("/api/places", json={"name": "Binder", "type": "binder"})).json()
    r = await client.post("/api/collection", json={"card_id": "pokemon:a-1", "condition": "NM", "quantity": 2, "ownership": "own", "place_id": p["id"]})
    assert r.status_code == 201
    c = next(x for x in (await client.get("/api/completion/sets/a")).json()["cards"] if x["number"] == "1")
    assert c["where"][0]["places"][0]["path"] == "Binder"


async def test_unknown_set_404_and_bad_scope(client, db):
    assert (await client.get("/api/completion/sets/nope")).status_code == 404
    assert (await client.get("/api/completion/sets/a", params={"scope": "x"})).status_code == 422
