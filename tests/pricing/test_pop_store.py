"""Step 15B: grade_pop_meta per grader, official beats PriceCharting, migration."""
from datetime import datetime, timezone

from app.db import migrate_pop_meta
from app.services.collection import grade_upside as gu
from app.services.pricing.sales import store_grade_pop

POP = {"1": 0, "2": 0, "3": 0, "4": 0, "5": 0, "6": 0, "7": 0, "8": 5, "9": 10, "10": 20}
T1 = datetime(2026, 12, 1, tzinfo=timezone.utc)
T2 = datetime(2026, 12, 8, tzinfo=timezone.utc)


async def _card(db, **extra):
    await db.cards.insert_one({"_id": "pokemon:a-1", "tcg": "pokemon", "kind": "card", "variants": [], **extra})


async def _get(db):
    return await db.cards.find_one({"_id": "pokemon:a-1"})


async def test_store_writes_meta_per_grader_and_merges(db):
    await _card(db)
    await store_grade_pop(db, "pokemon:a-1", {"PSA": POP, "CGC": POP}, at=T1)
    await store_grade_pop(db, "pokemon:a-1", {"BGS": POP}, at=T2)
    c = await _get(db)
    assert set(c["grade_pop"]) == {"PSA", "CGC", "BGS"}
    assert c["grade_pop_meta"]["PSA"]["source"] == "pricecharting" and c["grade_pop_meta"]["BGS"]["at"].day == 8


async def test_official_survives_a_pricecharting_fetch_and_is_replaced_by_a_newer_official(db):
    await _card(db)
    off = {**POP, "10": 1292}
    await store_grade_pop(db, "pokemon:a-1", {"CGC": off}, source="cgc", at=T1, url="https://x/cgc",
                          top={"CGC": {"pristine": 172}})
    assert await store_grade_pop(db, "pokemon:a-1", {"CGC": POP, "PSA": POP}, at=T2)  # PSA is new, CGC kept
    c = await _get(db)
    assert c["grade_pop"]["CGC"]["10"] == 1292 and c["grade_pop_meta"]["CGC"]["source"] == "cgc"
    assert c["grade_pop"]["PSA"]["10"] == 20 and c["grade_pop_meta"]["PSA"]["source"] == "pricecharting"
    await store_grade_pop(db, "pokemon:a-1", {"CGC": {**POP, "10": 1300}}, source="cgc", at=T2)
    c = await _get(db)
    assert c["grade_pop"]["CGC"]["10"] == 1300 and c["grade_pop_meta"]["CGC"]["at"].day == 8


async def test_only_pricecharting_data_for_an_official_grader_writes_nothing(db):
    await _card(db)
    await store_grade_pop(db, "pokemon:a-1", {"CGC": POP}, source="cgc", at=T1)
    assert await store_grade_pop(db, "pokemon:a-1", {"CGC": {**POP, "10": 999}}, at=T2) is False
    assert (await _get(db))["grade_pop"]["CGC"]["10"] == 20


def test_upside_pop_reports_source_date_official_and_top():
    c = {"grade_pop": {"CGC": POP, "PSA": POP},
         "grade_pop_meta": {"CGC": {"source": "cgc", "at": T1, "url": "u", "top": {"pristine": 172}},
                            "PSA": {"source": "pricecharting", "at": T2}}}
    p = gu._pop(c, "CGC")
    assert (p["source"], p["official"], p["top"], p["as_of"], p["url"]) == ("cgc", True, {"pristine": 172}, T1.isoformat(), "u")
    q = gu._pop(c, "PSA")
    assert (q["source"], q["official"], q["10"], q["total"]) == ("pricecharting", False, 20, 35)
    assert gu._pop(c, "BGS")["source"] is None


def test_upside_pop_reads_legacy_fields_when_not_migrated_yet():
    p = gu._pop({"grade_pop": {"PSA": POP}, "grade_pop_at": T1, "grade_pop_source": "pricecharting"}, "PSA")
    assert p["source"] == "pricecharting" and p["as_of"] == T1.isoformat()


async def test_migration_moves_source_and_at_into_meta_idempotently(db):
    await _card(db, grade_pop={"PSA": POP, "CGC": POP}, grade_pop_at=T1, grade_pop_source="pricecharting")
    await db.cards.insert_one({"_id": "pokemon:b-1", "grade_pop": {"PSA": POP}})   # no at: stays readable, no meta
    assert await migrate_pop_meta.migrate(db) == 1
    c = await _get(db)
    assert set(c["grade_pop_meta"]) == {"PSA", "CGC"} and c["grade_pop_meta"]["CGC"] == {"source": "pricecharting", "at": T1}
    assert "grade_pop_at" not in c and "grade_pop_source" not in c and c["grade_pop"]["PSA"]["10"] == 20
    assert await migrate_pop_meta.migrate(db) == 0
