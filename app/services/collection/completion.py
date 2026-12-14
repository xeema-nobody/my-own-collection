"""Set completion (Step 10C): how much of a set is in the OWN collection. Owned = the card_id is in `owned.own_index`
(any copy, slab or raw, any grader / grade, own deck cards too). Base = numeric number <= the set's official total
(`printed_total`, else `total`), secret / special = above it or a non-numeric number (TG01, GG05, SV001...).
A set with no known total counts every card as base."""

from fastapi import HTTPException

from app.game import current
from app.services.catalog.sets import language_filter
from app.services.collection import owned
from app.services.collection import places as places_svc

SCOPES = ("all", "base", "secret")
SHOWS = ("all", "owned", "missing")


def number_kind(number: str | None, total: int | None) -> str:
    n = (number or "").strip()
    if not total or not n:
        return "base"
    return "base" if n.isdigit() and int(n) <= total else "secret"


def _row(c: dict, total: int | None, idx: dict, paths: dict) -> dict:
    e = idx.get(c["_id"])
    return {"id": c["_id"], "name": c.get("name"), "number": c.get("number"), "rarity": c.get("rarity"), "images": c.get("images"),
            "kind": number_kind(c.get("number"), total), "owned": bool(e), "copies": e["copies"] if e else 0,
            "where": owned.where(e, paths) if e else []}


async def _paths(db) -> dict[str, str]:
    return places_svc.path_map(await places_svc.all_places(db))


def _cards_q(set_id: str, language: str | None, tcg: str) -> dict:
    return {"tcg": tcg, "set.id": set_id, "kind": {"$nin": ["sealed", "other"]}, **language_filter(language)}


async def sets(db, tcg: str | None = None, language: str | None = None) -> list[dict]:
    """Per set (newest first): base / secret card counts in the catalog and how many are in the own collection."""
    idx = await owned.own_index(db)
    cards: dict[tuple, list] = {}   # (tcg, set id): set codes can repeat across games
    async for c in db.cards.find({"kind": {"$nin": ["sealed", "other"]}, **language_filter(language), **({"tcg": tcg} if tcg else {})},
                                 {"number": 1, "set.id": 1, "tcg": 1}):
        cards.setdefault((c.get("tcg"), (c.get("set") or {}).get("id")), []).append(c)
    out = []
    async for s in db.sets.find({**language_filter(language), **({"tcg": tcg} if tcg else {})}).sort("release_date", -1):
        total = s.get("printed_total") or s.get("total")
        agg = {"base_total": 0, "base_owned": 0, "secret_total": 0, "secret_owned": 0, "copies": 0}
        for c in cards.get((s.get("tcg"), s["external_id"]), []):
            k = number_kind(c.get("number"), total)
            agg[f"{k}_total"] += 1
            e = idx.get(c["_id"])
            if e:
                agg[f"{k}_owned"] += 1
                agg["copies"] += e["copies"]
        out.append({"set_id": s["external_id"], "name": s.get("name"), "release_date": s.get("release_date"), "official_total": total,
                    "language": s.get("language") or "en", **agg})
    return out


async def set_cards(db, set_id: str, scope: str = "all", show: str = "all", language: str | None = None) -> dict:
    """The catalog cards of one set (by number) with owned / copies / where; `total` and `owned` count the scope, not `show`."""
    if scope not in SCOPES or show not in SHOWS:
        raise HTTPException(422, "bad scope or show")
    tcg = current()
    s = await db.sets.find_one({"tcg": tcg, "external_id": set_id, **language_filter(language)})
    if not s:
        raise HTTPException(404, "set not found")
    total = s.get("printed_total") or s.get("total")
    idx, paths = await owned.own_index(db), await _paths(db)
    docs = await db.cards.find(_cards_q(set_id, language, tcg)).sort([("number_sort", 1), ("number", 1)]).to_list(None)
    rows = [r for r in (_row(c, total, idx, paths) for c in docs) if scope == "all" or r["kind"] == scope]
    shown = [r for r in rows if show == "all" or r["owned"] == (show == "owned")]
    return {"set_id": set_id, "name": s.get("name"), "official_total": total, "scope": scope, "show": show,
            "total": len(rows), "owned": sum(r["owned"] for r in rows), "cards": shown}
