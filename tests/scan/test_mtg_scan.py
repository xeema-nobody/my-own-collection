"""Phone scan for Magic: name (front face of a double-faced card), collector number + set code ranking, typed lookup,
the games list the phone may call. Fixture cards, fake OCR, no network."""
import httpx
import pytest

from app.config import settings
from app.game import use_game
from app.main import app
from app.providers.ocr import CardFields, OcrLine
from app.services.scan import scan
from tests.mtg_fx import card

JACE = "Jace, Vryn's Prodigy // Jace, Telepath Unbound"


def print_of(name, code, number, total, release="2020-01-01"):
    """The fixture card as another print: same name, own set / number / printed total."""
    c = card(name)
    return {**c, "_id": f"mtg:{code}-{number}", "number": number,
            "set": {**c["set"], "id": code, "name": code.upper() + " set", "ptcgo_code": code.upper(),
                    "printed_total": total, "release_date": release}}


class MtgOcr:
    """Name lines + a field read; remembers the game `read_fields` was asked for."""
    def __init__(self, line, fields=None):
        self.line, self.fields, self.game = line, fields, None

    async def read_lines(self, image):
        return [OcrLine(self.line, 90.0, 0.05)]

    async def read_fields(self, image, game="pokemon"):
        self.game = game
        return self.fields


@pytest.fixture
async def cat(db):
    scan.reset_names_cache()
    await db.sets.insert_many([{"_id": f"mtg:{c}", "tcg": "mtg", "external_id": c, "ptcgo_code": c.upper()} for c in ("cmd", "c21", "2x2", "tfx")])
    await db.cards.insert_many([
        print_of("Sol Ring", "cmd", "259", 361, "2011-06-17"), print_of("Sol Ring", "c21", "263", 337, "2021-04-23"),
        print_of("Sol Ring", "2x2", "0", 331, "2022-07-08"), print_of(JACE, "tfx", "1", 20),
        print_of("Llanowar Elves", "tfx", "15", 20), print_of("Plains", "tfx", "43", 20)])
    with use_game("mtg"):
        yield db


def sets(res):
    return [c["set"]["id"] for c in res["cards"]]


async def test_name_alone_lists_every_print_newest_first(cat):
    res = await scan.identify(cat, MtgOcr("Sol Ring"), b"x")
    assert sets(res) == ["2x2", "c21", "cmd"]  # newest set first when nothing else tells them apart
    assert all(c["variants"] for c in res["cards"])  # foil / normal stay a choice on the add sheet


async def test_number_and_set_code_rank_the_right_print_first(cat):
    ocr = MtgOcr("Sol Ring", CardFields(number="263", printed_total=337, set_code="C21", votes=3, flat=True))
    res = await scan.identify(cat, ocr, b"x")
    assert sets(res)[0] == "c21" and res["exact"] is True
    assert {"number", "total", "set"} <= set(res["cards"][0]["signals"])
    assert ocr.game == "mtg"  # the reader is told which card layout to read


async def test_modern_frame_number_without_total_still_ranks(cat):
    ocr = MtgOcr("Sol Ring", CardFields(number="259", set_code="CMD", votes=3, flat=True))
    res = await scan.identify(cat, ocr, b"x")
    assert sets(res)[0] == "cmd"


async def test_front_face_of_a_double_faced_card_finds_the_card(cat):
    res = await scan.identify(cat, MtgOcr("Jace, Vryn's Prodigy"), b"x")
    assert [c["name"] for c in res["cards"]] == [JACE]
    res = await scan.identify(cat, MtgOcr("Jace, Telepath Unbound"), b"x")  # a flipped read of the back face too
    assert [c["name"] for c in res["cards"]] == [JACE]


async def test_pokemon_noise_words_and_suffix_forms_are_not_applied(cat):
    # "from" / "basic" are Pokémon label words; in a Magic name they stay part of the name
    got = scan.windows([OcrLine("Wrath from Below", 90.0, 0.05)], "mtg")
    assert "wrath from below" in dict(got)
    assert "wrath from below" not in dict(scan.windows([OcrLine("Wrath from Below", 90.0, 0.05)], "pokemon"))
    await cat.cards.insert_one({**print_of("Llanowar Elves", "tfx", "99", 20), "_id": "mtg:tfx-99", "name": "Llanowar Elves ex", "name_norm": "llanowar elves ex"})
    scan.reset_names_cache()
    res = await scan.identify(cat, MtgOcr("Llanowar Elves"), b"x")
    assert [c["name"] for c in res["cards"]] == ["Llanowar Elves"]  # no "ex" sibling pulled in for Magic


async def test_number_and_total_alone_find_prints_without_a_name(cat):
    ocr = MtgOcr("???", CardFields(number="263", printed_total=337, votes=3, flat=True))
    res = await scan.identify(cat, ocr, b"x")
    assert sets(res) == ["c21"]


async def test_catalog_search_is_game_scoped(cat):
    res = await scan.search(cat, "sol ring")
    assert {c["id"] for c in res["cards"]} == {"mtg:cmd-259", "mtg:c21-263", "mtg:2x2-0"}


async def test_typed_lookup_number_total_and_set_code(cat):
    res = await scan.lookup(cat, "263/337", "C21")
    assert [c["id"] for c in res["cards"]] == ["mtg:c21-263"] and res["exact"] is True
    res = await scan.lookup(cat, "259", "cmd")
    assert [c["id"] for c in res["cards"]] == ["mtg:cmd-259"]


async def test_pokemon_reader_call_is_unchanged(db):
    """A game without its own reader keeps the one-argument `read_fields(image)` call (older fakes and the real reader)."""
    class Old:
        async def read_fields(self, image):
            return CardFields(number="4")
    with use_game("pokemon"):
        assert (await scan.read_fields(Old(), b"x")).number == "4"


# --- API ---------------------------------------------------------------------------------------------

def client():
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost")


@pytest.fixture
def phone(monkeypatch):
    monkeypatch.setattr(settings, "lan_gate_secret", "s3cret")
    monkeypatch.setattr(settings, "lan_origin", "https://localhost")
    return {"x-moc-gate": "s3cret"}


async def test_games_list_is_phone_allowed_and_follows_the_switch(db, phone, monkeypatch):
    async with client() as c:
        r = await c.get("/api/scan/games", headers=phone)
        assert r.status_code == 200 and [g["id"] for g in r.json()["games"]] == ["pokemon"]
        monkeypatch.setattr(settings, "mtg_enabled", True)
        r = await c.get("/api/scan/games", headers=phone)
        assert [g["id"] for g in r.json()["games"]] == ["pokemon", "mtg"]
        assert all({"id", "label", "slabs"} <= set(g) for g in r.json()["games"])
        assert [g["slabs"] for g in r.json()["games"]] == [True, False]  # the slab reader is Pokémon-only


async def test_slab_identify_is_refused_for_magic(cat, monkeypatch):
    monkeypatch.setattr(settings, "mtg_enabled", True)
    monkeypatch.setattr("app.api.scan.get_ocr", lambda: MtgOcr("Sol Ring"))
    async with client() as c:
        r = await c.post("/api/scan/identify?slab=1", content=b"img", headers={"X-Moc-Game": "mtg"})
        assert r.status_code == 422
        r = await c.post("/api/scan/identify", content=b"img", headers={"X-Moc-Game": "mtg"})
        assert r.status_code == 200 and r.json()["cards"]
    assert await cat.collection_items.count_documents({}) == 0  # identify never adds
