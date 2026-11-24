"""Storage places (Step 10B): a free tree (box, binder, ETB, folder, slab case...) shared by Own and Selling, per-copy
placements on collection stacks (sealed too) and deck cards, set rules, and the "where are they" view.

`places` is game-scoped like decks. Placement itself is pure (`services/placement.py`); this module owns the tree,
the writes and the aggregation. Money = integer cents; an unpriced copy is counted, never valued at 0."""
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.config import enabled_games
from app.db.models import PlaceIn, PlaceMoveIn, PlacePatch
from app.game import current, gf, stamp
from app.services import collection as coll
from app.services import deck_cards
from app.services import placement as pl
from app.services import valuation_cache

SOURCES = {"collection": "collection_items", "deck": "deck_cards"}


def _oid(id_: str | None) -> ObjectId:
    try:
        return ObjectId(id_)
    except Exception:
        raise HTTPException(404, "place not found")


def _out(d: dict) -> dict:
    return {"id": str(d["_id"]), "name": d["name"], "type": d.get("type", "other"), "parent_id": d.get("parent_id"),
            "note": d.get("note")}


async def all_places(db) -> list[dict]:
    rows = [_out(d) async for d in db.places.find(gf()).sort("name_norm", 1)]
    return with_paths(rows)


def with_paths(rows: list[dict]) -> list[dict]:
    by = {r["id"]: r for r in rows}

    def path(r: dict, seen=()) -> list[str]:
        p = by.get(r["parent_id"]) if r["parent_id"] and r["id"] not in seen else None
        return (path(p, (*seen, r["id"])) if p else []) + [r["name"]]

    return [{**r, "path": " / ".join(path(r)), "depth": len(path(r)) - 1} for r in rows]


def path_map(rows: list[dict]) -> dict[str, str]:
    return {r["id"]: r["path"] for r in rows}


def descendants(rows: list[dict], place_id: str) -> set[str]:
    kids: dict[str | None, list[str]] = {}
    for r in rows:
        kids.setdefault(r["parent_id"], []).append(r["id"])
    out, todo = {place_id}, [place_id]
    while todo:
        for k in kids.get(todo.pop(), []):
            if k not in out:
                out.add(k)
                todo.append(k)
    return out


async def get(db, place_id: str) -> dict:
    d = await db.places.find_one(gf(_id=_oid(place_id)))
    if not d:
        raise HTTPException(404, "place not found")
    return _out(d)


async def create(db, body: PlaceIn) -> dict:
    if body.parent_id:
        await get(db, body.parent_id)
    now = datetime.now(timezone.utc)
    doc = stamp({"name": body.name.strip(), "name_norm": body.name.strip().lower(), "type": body.type,
                 "parent_id": body.parent_id, "note": body.note, "created_at": now, "updated_at": now})
    if await db.places.find_one(gf(parent_id=body.parent_id, name_norm=doc["name_norm"]), {"_id": 1}):
        raise HTTPException(409, "a place with this name already exists here")
    doc["_id"] = (await db.places.insert_one(doc)).inserted_id
    return _out(doc)


async def patch(db, place_id: str, body: PlacePatch) -> dict:
    cur = await get(db, place_id)
    sent = body.model_fields_set
    upd: dict = {}
    if "name" in sent and body.name is not None:
        upd["name"], upd["name_norm"] = body.name.strip(), body.name.strip().lower()
    if "type" in sent and body.type is not None:
        upd["type"] = body.type
    if "note" in sent:
        upd["note"] = body.note
    if "parent_id" in sent:
        if body.parent_id:
            await get(db, body.parent_id)
            if body.parent_id in descendants(await all_places(db), place_id):
                raise HTTPException(409, "a place cannot move inside itself")
        upd["parent_id"] = body.parent_id
    if not upd:
        raise HTTPException(422, "nothing to change")
    parent = upd.get("parent_id", cur["parent_id"])
    name_norm = upd.get("name_norm", cur["name"].strip().lower())
    if await db.places.find_one(gf(parent_id=parent, name_norm=name_norm, _id={"$ne": _oid(place_id)}), {"_id": 1}):
        raise HTTPException(409, "a place with this name already exists here")
    upd["updated_at"] = datetime.now(timezone.utc)
    return _out(await db.places.find_one_and_update(gf(_id=_oid(place_id)), {"$set": upd}, return_document=True))


async def copies_in(db, place_id: str) -> int:
    n = 0
    for c in SOURCES.values():
        async for r in db[c].aggregate([{"$match": {"placements.place_id": place_id}}, {"$unwind": "$placements"},
                                        {"$match": {"placements.place_id": place_id}},
                                        {"$group": {"_id": None, "n": {"$sum": "$placements.quantity"}}}]):
            n += r["n"]
    return n


async def delete(db, place_id: str, clear: bool = False) -> dict:
    await get(db, place_id)
    if await db.places.find_one(gf(parent_id=place_id), {"_id": 1}):
        raise HTTPException(409, "this place holds other places: move or delete them first")
    n = await copies_in(db, place_id)
    if n and not clear:
        raise HTTPException(409, f"{n} cop{'y sits' if n == 1 else 'ies sit'} here: move them first, or clear the place")
    for c in SOURCES.values():
        await db[c].update_many({"placements.place_id": place_id}, {"$pull": {"placements": {"place_id": place_id}}})
    await db.place_rules.delete_many(gf(place_id=place_id))
    await db.places.delete_one(gf(_id=_oid(place_id)))
    valuation_cache.bump()
    return {"deleted": True, "unplaced": n}


# ---- placing copies ----------------------------------------------------------------

async def place_copies(db, collection: str, stack_id, place_id: str | None, qty: int) -> None:
    """Put `qty` freshly added copies of a stack in a place (called after an add; no place = nothing to do)."""
    if not place_id:
        return
    await get(db, place_id)
    it = await db[collection].find_one({"_id": stack_id}, {"quantity": 1, "placements": 1})
    if it:
        await db[collection].update_one({"_id": stack_id}, {"$set": {
            "placements": pl.norm(pl.add(it.get("placements"), place_id, qty), it["quantity"])}})
        valuation_cache.bump()


async def merge_into(db, collection: str, stack_id, taken: list[dict]) -> None:
    """Give a stack the placements of copies that moved into it (ownership merge, Collection <-> Deck cards)."""
    if not taken:
        return
    it = await db[collection].find_one({"_id": stack_id}, {"quantity": 1, "placements": 1})
    if it:
        await db[collection].update_one({"_id": stack_id}, {"$set": {
            "placements": pl.norm(pl.merge(it.get("placements"), taken), it["quantity"])}})
        valuation_cache.bump()


async def check_place(db, place_id: str | None) -> None:
    """404 early (before copies are written) when an add names a place that does not exist."""
    if place_id:
        await get(db, place_id)


async def move(db, body: PlaceMoveIn) -> dict:
    """Put copies in a place (or none). One result per row; a bad row never blocks the others."""
    if body.place_id:
        await get(db, body.place_id)
    if body.source == "deck" and not enabled_games()[current()].get("deck_cards"):
        raise HTTPException(404, "not available for this game")
    cname = SOURCES[body.source]
    oid = deck_cards.oid if body.source == "deck" else coll.oid
    results, seen = [], set()
    try:
        for m in body.moves:
            if m.id in seen:
                continue
            seen.add(m.id)
            try:
                it = await db[cname].find_one({"_id": oid(m.id)})
                if not it:
                    raise HTTPException(404, "not found")
                new, moved = pl.relocate(it["quantity"], it.get("placements"), m.quantity or it["quantity"],
                                         body.place_id, m.from_place)
                if not moved:
                    raise HTTPException(409, "nothing to move: the copies are already there")
                await db[cname].update_one({"_id": it["_id"]}, {"$set": {"placements": new, "updated_at": datetime.now(timezone.utc)}})
                results.append({"id": m.id, "ok": True, "moved": moved})
            except HTTPException as e:
                results.append({"id": m.id, "ok": False, "error": e.detail})
    finally:
        valuation_cache.bump()
    return {"place_id": body.place_id, "moved": sum(r["ok"] for r in results), "failed": sum(not r["ok"] for r in results),
            "copies": sum(r.get("moved", 0) for r in results), "results": results}


async def prepare(db, q) -> None:
    """Fill what a list query needs for place filter / sort / row annotation (`q` = collection_query.Query)."""
    rows = await all_places(db)
    q.extra["place_rows"], q.extra["place_paths"] = rows, path_map(rows)
    if q.place and q.place != "none":
        q.extra["place_ids"] = descendants(rows, q.place)


async def prepare_owned(db, q) -> None:
    """Own index for the owned check (Step 10C): `in_own` filter and the `own` field on selling rows. Call after `prepare`."""
    from app.services import owned
    q.extra["own_index"] = await owned.own_index(db)


def annotate(items: list[dict], rows: list[dict]) -> None:
    """Add `places` [{place_id, path, quantity}] and `unplaced` to presented rows (in place)."""
    pm = path_map(rows)
    for i in items:
        cur = [r for r in pl.norm(i.get("placements"), i["quantity"]) if r["place_id"] in pm]
        i["places"] = [{**r, "path": pm[r["place_id"]]} for r in cur]
        i["unplaced"] = pl.unplaced(i["quantity"], cur)


# ---- where are they ------------------------------------------------------------------

async def valued_rows(db, ownership: str = "all", source: str = "all") -> list[tuple[str, dict]]:
    """(source, valuation row) over collection stacks (sealed included) and, when the game has them, deck cards."""
    out: list[tuple[str, dict]] = []
    if source in ("all", "collection"):
        out += [("collection", r) for r in await coll.valuate(db, kind="all", ownership=ownership)]
    if source in ("all", "deck") and enabled_games()[current()].get("deck_cards"):
        out += [("deck", r) for r in await deck_cards.valuate(db, ownership)]
    return out


def _bucket() -> dict:
    return {"copies": 0, "stacks": 0, "value": 0, "unpriced": 0}


def _add(b: dict, q: int, r: dict) -> None:
    b["copies"] += q
    b["stacks"] += 1
    if r["value"] is None:
        b["unpriced"] += q
    else:
        b["value"] += round(r["value"] * q / r["item"]["quantity"])


def _live(it: dict, known) -> list[dict]:
    return [x for x in pl.norm(it.get("placements"), it["quantity"]) if x["place_id"] in known]


async def where(db, ownership: str = "all") -> dict:
    """Tree with counts and value per place (direct and with everything below), plus the "no place" bucket."""
    rows = await all_places(db)
    known = {r["id"] for r in rows}
    direct = {r["id"]: _bucket() for r in rows}
    none = _bucket()
    for _, r in await valued_rows(db, ownership):
        it = r["item"]
        cur = _live(it, known)
        for x in cur:
            _add(direct[x["place_id"]], x["quantity"], r)
        free = pl.unplaced(it["quantity"], cur)
        if free:
            _add(none, free, r)
    parent = {r["id"]: r["parent_id"] for r in rows}
    total = {k: dict(v) for k, v in direct.items()}
    for k, b in direct.items():
        p, seen = parent[k], {k}
        while p in total and p not in seen:
            seen.add(p)
            for f in b:
                total[p][f] += b[f]
            p = parent[p]
    out = [{**r, "direct": direct[r["id"]], "total": total[r["id"]]} for r in rows]
    placed = _bucket()
    for b in direct.values():
        for f in b:
            placed[f] += b[f]
    return {"ownership": ownership, "places": out, "no_place": none,
            "totals": {f: placed[f] + none[f] for f in placed if f != "stacks"}}


async def cards(db, place_id: str, ownership: str = "all", recursive: bool = True, source: str = "all") -> dict:
    """Stacks sitting in one place (`place_id` = `none` for the unplaced ones), with the copies counted there."""
    rows = await all_places(db)
    if place_id == "none":
        ids: set[str] = set()
    else:
        await get(db, place_id)
        ids = descendants(rows, place_id) if recursive else {place_id}
    pm = path_map(rows)
    items = []
    for src, r in await valued_rows(db, ownership, source):
        it = r["item"]
        cur = _live(it, pm)
        here = pl.unplaced(it["quantity"], cur) if place_id == "none" else sum(x["quantity"] for x in cur if x["place_id"] in ids)
        if not here:
            continue
        c = r["card"] or {}
        items.append({"source": src, "id": str(it["_id"]), "quantity": it["quantity"], "here": here,
                      "ownership": "own" if it.get("ownership") == "own" else "selling",
                      "value": None if r["value"] is None else round(r["value"] * here / it["quantity"]),
                      "places": [{**x, "path": pm[x["place_id"]]} for x in cur],
                      "card": {k: c.get(k) for k in ("_id", "name", "number", "rarity", "set", "images", "kind")} if c else None})
    items.sort(key=lambda i: ((i["card"] or {}).get("name") or "", i["id"]))
    return {"place_id": place_id, "total": len(items), "copies": sum(i["here"] for i in items),
            "value": sum(i["value"] or 0 for i in items), "unpriced": sum(i["here"] for i in items if i["value"] is None),
            "items": items}


async def summary(db, ownership: str = "all", top: int = 5) -> dict:
    w = await where(db, ownership)
    best = sorted((p for p in w["places"] if p["direct"]["copies"]), key=lambda p: -p["direct"]["value"])[:top]
    return {"places": len(w["places"]), "no_place": w["no_place"], "totals": w["totals"],
            "top": [{"id": p["id"], "path": p["path"], **p["direct"]} for p in best]}


# ---- set rules -------------------------------------------------------------------------

async def rules(db) -> list[dict]:
    pm = path_map(await all_places(db))
    out = []
    async for r in db.place_rules.find(gf()).sort("set_id", 1):
        s = await db.sets.find_one({"external_id": r["set_id"], "tcg": current()}, {"name": 1})
        out.append({"set_id": r["set_id"], "set_name": (s or {}).get("name"), "place_id": r["place_id"],
                    "path": pm.get(r["place_id"])})
    return out


async def set_rule(db, set_id: str, place_id: str) -> dict:
    await get(db, place_id)
    await db.place_rules.update_one(gf(set_id=set_id), {"$set": {"place_id": place_id},
                                                        "$setOnInsert": stamp({"set_id": set_id})}, upsert=True)
    return {"set_id": set_id, "place_id": place_id}


async def delete_rule(db, set_id: str) -> dict:
    r = await db.place_rules.delete_one(gf(set_id=set_id))
    if not r.deleted_count:
        raise HTTPException(404, "no rule for this set")
    return {"deleted": True}


async def proposals(db) -> dict:
    """Unplaced copies of sets that have a rule: where each would go. Nothing is placed here."""
    rl = {r["set_id"]: r["place_id"] async for r in db.place_rules.find(gf())}
    if not rl:
        return {"total": 0, "copies": 0, "items": []}
    pm = path_map(await all_places(db))
    items = []
    for src, r in await valued_rows(db):
        it, c = r["item"], r["card"] or {}
        to = rl.get((c.get("set") or {}).get("id"))
        free = pl.unplaced(it["quantity"], _live(it, pm))
        if to and to in pm and free:
            items.append({"key": f"{src}:{it['_id']}", "source": src, "id": str(it["_id"]), "unplaced": free,
                          "place_id": to, "path": pm[to], "ownership": "own" if it.get("ownership") == "own" else "selling",
                          "card": {k: c.get(k) for k in ("_id", "name", "number", "set", "images")}})
    items.sort(key=lambda i: (i["path"], i["card"].get("name") or "", i["id"]))
    return {"total": len(items), "copies": sum(i["unplaced"] for i in items), "items": items}


async def apply_proposals(db, keys: list[str] | None) -> dict:
    """Place the proposed copies (only the unplaced ones move). Idempotent: a second run proposes nothing."""
    props = (await proposals(db))["items"]
    if keys is not None:
        want = set(keys)
        props = [p for p in props if p["key"] in want]
    done = 0
    for p in props:
        r = await move(db, PlaceMoveIn(source=p["source"], moves=[{"id": p["id"], "quantity": p["unplaced"]}], place_id=p["place_id"]))
        done += r["copies"]
    return {"stacks": len(props), "copies": done}
