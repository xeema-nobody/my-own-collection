"""Idempotent: `grade_pop_source` / `grade_pop_at` (one pair per card, Step 13) -> `grade_pop_meta.<COMPANY>`
`{source, at}` for every grader present (Step 15B). Nothing is lost; cards without `grade_pop_at` are left alone."""


async def migrate(db) -> int:
    n = 0
    async for c in db.cards.find({"grade_pop_at": {"$exists": True}}, {"grade_pop": 1, "grade_pop_at": 1, "grade_pop_source": 1,
                                                                        "grade_pop_meta": 1}):
        meta = dict(c.get("grade_pop_meta") or {})
        for company in c.get("grade_pop") or {}:
            meta.setdefault(company, {"source": c.get("grade_pop_source") or "pricecharting", "at": c["grade_pop_at"]})
        await db.cards.update_one({"_id": c["_id"]}, {"$set": {"grade_pop_meta": meta},
                                                       "$unset": {"grade_pop_at": "", "grade_pop_source": ""}})
        n += 1
    return n
