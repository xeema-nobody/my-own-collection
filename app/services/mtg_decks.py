"""MTG Commander decks (Step 9d): decks built from the Deck cards inventory, cards RESERVED not moved.

Same `decks` collection and reservation as the Pokémon builder (`reservation.reserved_map`): a deck lists
`cards [{stack_id, quantity}]` (commander(s) included, also in `commanders`) plus virtual free basics `basic_fill`.
A stack is a Deck card or, when the request asks for Singles, a raw collection stack (`source` "deck" | "collection").
Rules / report: `mtg_deck_rules` (pure); reader: `mtg_card`; generator: `mtg_proposals`. Spec: docs/mtg-deck-rules.md."""
import asyncio
from datetime import datetime, timezone

from fastapi import HTTPException

from app.game import current, gf
from app.db.models import MtgAccept, MtgDeckCardsSet, MtgDeckIn, MtgDeckPatch, MtgProposeIn
from app.services import collection as coll
from app.services import deck_cards as inv
from app.services import mtg_card as mc
from app.services import mtg_deck as k
from app.services import mtg_deck_rules, mtg_proposals
from app.services import ownership as own
from app.services import reservation, sale
from app.services.decks import _merge, oid

FIELDS = ("type_line", "faces", "oracle_text", "color_identity", "keywords", "cmc", "mana_cost", "layout", "power", "toughness")
NONFOIL = (None, "normal", "nonfoil")


async def _get(db, id_: str) -> dict:
    d = await db.decks.find_one(gf(_id=oid(id_)))
    if not d:
        raise HTTPException(404, "deck not found")
    return d


def _single_ok(r: dict) -> bool:
    """A collection stack a deck may hold: a raw card (no slab / sealed / other) that is not on a sale list."""
    return coll.row_kind(r) == "single" and sale.status_of(r["item"]) == "none"


async def _rows(db, singles: bool = False, ids: set[str] | frozenset = frozenset()) -> dict[str, dict]:
    """Deck cards, plus (`singles`) every free raw Single, plus the collection stacks in `ids` (a deck's own cards) whatever their state.
    Each row is a copy carrying `source`; the cached collection rows are never changed."""
    rows = {str(r["item"]["_id"]): {**r, "source": "deck"} for r in await inv.valuate(db)}
    need = set(ids) - rows.keys()
    if singles or need:
        for r in await coll.valuate(db, kind="all"):
            sid = str(r["item"]["_id"])
            if sid in need or (singles and _single_ok(r)):
                rows[sid] = {**r, "source": "collection"}
    return rows


def _ids(*decks: dict) -> set[str]:
    return {c["stack_id"] for d in decks for c in d.get("cards") or []}


async def _check_fit(db, merged: dict[str, int], exclude_deck: str | None = None) -> None:
    """Each wanted quantity must fit the stack's free copies (other decks' reservations excluded); a collection stack must be a free raw Single."""
    held = await reservation.reserved_map(db, exclude_deck=exclude_deck)
    rows = await _rows(db, ids=set(merged))
    for sid, n in merged.items():
        if sid not in rows:
            raise HTTPException(404, f"deck card not found: {sid}")
        r = rows[sid]
        name = r["card"]["name"] if r["card"] else sid
        if r["source"] == "collection" and not _single_ok(r):
            raise HTTPException(409, f"{name}: only raw Singles that are not on a sale list can join a deck")
        free = r["item"]["quantity"] - held.get(sid, 0)
        if n > free:
            raise HTTPException(409, f"{name}: {n} wanted, {max(free, 0)} free")


def _entry(row: dict, qty: int, commander: bool = False) -> dict:
    c, it = row["card"] or {}, row["item"]
    unit = None if row["value"] is None else row["value"] / it["quantity"]
    e = {**{f: c.get(f) for f in FIELDS}, "name": c.get("name") or it["card_id"], "stack_id": str(it["_id"]), "card_id": it["card_id"],
         "variant": it.get("variant"), "quantity": qty, "commander": commander, "ownership": own.of(it), "source": row["source"],
         "unit": None if unit is None else round(unit), "value": None if unit is None else round(unit * qty),
         "image": (c.get("images") or {}).get("small"), "set": (c.get("set") or {}).get("name"), "number": c.get("number")}
    return e


def _basic_entries(fill: dict[str, int]) -> list[dict]:
    return [{**mc.basic_doc(n), "stack_id": None, "card_id": None, "quantity": q, "commander": False, "virtual": True, "value": None, "unit": None,
             "image": None, "set": None, "number": None} for n, q in (fill or {}).items() if q > 0]


def _deck_entries(deck: dict, rows: dict[str, dict]) -> tuple[list[dict], int]:
    cmds = set(deck.get("commanders") or [])
    ents, missing = [], 0
    for c in deck.get("cards") or []:
        if c["stack_id"] in rows:
            ents.append(_entry(rows[c["stack_id"]], c["quantity"], c["stack_id"] in cmds))
        else:
            missing += c["quantity"]
    return ents + _basic_entries(deck.get("basic_fill")), missing


def _view(e: dict) -> dict:
    """What the page needs of an entry (no faces / rules text)."""
    info = mc.read_roles(e)
    out = {k_: e.get(k_) for k_ in ("stack_id", "card_id", "name", "quantity", "commander", "image", "set", "number", "unit", "value", "cmc", "mana_cost", "color_identity", "ownership", "virtual", "source")}
    out.update(role=info["role"], kind=mc.card_kind(e), land=mc.land_weight(e), type=(mc.faces(e)[0].get("type_line") or ""))
    return out


def estimate(entries: list[dict]) -> dict:
    priced = [e["value"] for e in entries if e.get("value") is not None]
    return {"value": sum(priced) if priced else None, "unpriced": sum(1 for e in entries if e.get("value") is None and not e.get("virtual"))}


def _head(d: dict, entries: list[dict], rep: dict) -> dict:
    cmds = [e for e in entries if e.get("commander")]
    return {"id": str(d["_id"]), "name": d["name"], "power": d["power"], "theme": d.get("theme"), "notes": d.get("notes"),
            "commanders": [{"stack_id": c["stack_id"], "name": c["name"], "image": c.get("image")} for c in cmds], "identity": rep["identity"],
            "basic_fill": d.get("basic_fill") or {}, "total": rep["counts"]["total"], "ready": rep["ready"], "verdict": rep["verdict"],
            "estimate": estimate(entries), "updated_at": d["updated_at"].isoformat()}


async def list_decks(db) -> list[dict]:
    decks = await db.decks.find(gf()).sort("updated_at", -1).to_list(None)
    rows = await _rows(db, ids=_ids(*decks))
    out = []
    for d in decks:
        ents, missing = _deck_entries(d, rows)
        out.append(_head(d, ents, mtg_deck_rules.analyse(d, ents, missing=missing)))
    return out


async def create(db, i: MtgDeckIn) -> dict:
    now = datetime.now(timezone.utc)
    doc = {"game": current(), **i.model_dump(), "theme": None, "cards": [], "commanders": [], "basic_fill": {}, "created_at": now, "updated_at": now}
    doc["_id"] = (await db.decks.insert_one(doc)).inserted_id
    return await get(db, str(doc["_id"]))


async def get(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows(db, ids=_ids(d))
    ents, missing = _deck_entries(d, rows)
    held = await reservation.reserved_map(db)
    for e in ents:
        if e.get("stack_id"):
            stack = rows[e["stack_id"]]["item"]
            e["max"] = stack["quantity"] - held.get(e["stack_id"], 0) + e["quantity"]
    rep = mtg_deck_rules.analyse(d, ents, missing=missing)
    return {**_head(d, ents, rep), "cards": [{**_view(e), "max": e.get("max")} for e in ents], "report": rep}


def _clean_fill(fill: dict[str, int]) -> dict[str, int]:
    bad = [n for n in fill if n not in mc.BASIC_NAMES]
    if bad or any(v < 0 or v > 99 for v in fill.values()):
        raise HTTPException(422, f"basic_fill: {', '.join(mc.BASIC_NAMES)}, counts 0-99")
    return {n: v for n, v in fill.items() if v > 0}


async def patch(db, id_: str, p: MtgDeckPatch) -> dict:
    await _get(db, id_)
    upd = p.model_dump(exclude_unset=True)
    if "basic_fill" in upd:
        upd["basic_fill"] = _clean_fill(upd["basic_fill"] or {})
    if not upd:
        raise HTTPException(422, "nothing to change")
    upd["updated_at"] = datetime.now(timezone.utc)
    await db.decks.update_one({"_id": oid(id_)}, {"$set": upd})
    return await get(db, id_)


async def delete(db, id_: str) -> dict:
    """Dissolve: the deck goes, its reserved cards become free again."""
    r = await db.decks.delete_one(gf(_id=oid(id_)))
    if not r.deleted_count:
        raise HTTPException(404, "deck not found")
    return {"deleted": True}


def _check_commanders(ids: list[str], rows: dict[str, dict]) -> None:
    """Commanders must be owned stacks, eligible, and a legal pair (one rule on the pair, whichever was picked first)."""
    for sid in ids:
        if sid not in rows:
            raise HTTPException(404, f"commander not found: {sid}")
    cards = [rows[s]["card"] or {} for s in ids]
    if len(ids) == 1 and not mc.commander_eligible(cards[0]):
        raise HTTPException(422, f"{cards[0].get('name')} cannot be a commander")
    if len(ids) == 2 and not mc.can_pair(cards[0], cards[1]):
        raise HTTPException(422, f"{cards[0].get('name')} and {cards[1].get('name')} cannot be commanders together")


async def set_cards(db, id_: str, b: MtgDeckCardsSet) -> dict:
    """Replace the card list. The editor saves any size and any legality (the report says what is wrong); only the
    reservation (free copies) and the shape of the input are enforced."""
    await _get(db, id_)
    merged = _merge(b.cards)
    if any(c not in merged for c in b.commanders) or len(set(b.commanders)) != len(b.commanders):
        raise HTTPException(422, "commanders must be cards of the deck")
    await _check_fit(db, merged, exclude_deck=id_)
    fill = _clean_fill(b.basic_fill)
    await db.decks.update_one({"_id": oid(id_)}, {"$set": {
        "cards": [{"stack_id": s, "quantity": q} for s, q in merged.items()], "commanders": list(b.commanders), "basic_fill": fill,
        "updated_at": datetime.now(timezone.utc)}})
    return await get(db, id_)


async def report(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows(db, ids=_ids(d))
    ents, missing = _deck_entries(d, rows)
    pool = await _pool_entries(db, rows, exclude_deck=id_)
    rep = mtg_deck_rules.analyse(d, ents, pool, missing)
    rep["estimate"] = estimate(ents)
    return rep


# ---- pool / pickers -----------------------------------------------------------------------------------------------

async def _pool_entries(db, rows: dict[str, dict], exclude_deck: str | None = None, singles: bool = False) -> list[dict]:
    """Free copies of the Deck cards (+ free raw Singles when asked; reservations of OTHER decks excluded), one entry per stack, with the name-level price."""
    held = await reservation.reserved_map(db, exclude_deck=exclude_deck)
    out = []
    for sid, r in rows.items():
        if r["source"] == "collection" and not (singles and _single_ok(r)):
            continue
        free = r["item"]["quantity"] - held.get(sid, 0)
        if free > 0 and r["card"]:
            out.append(_entry(r, free))
    price: dict[str, int] = {}
    for e in out:   # lowest non-foil market price of the name across owned prints; no price = None, never 0
        if e["unit"] is not None and e.get("variant") in NONFOIL:
            price[e["name"]] = min(price.get(e["name"], e["unit"]), e["unit"])
    for e in out:
        e["price"] = price.get(e["name"])
    return out


def _pick(rows: list[dict]) -> dict:
    return sorted(rows, key=lambda r: (-(r["quantity"] > 1), r["unit"] if r["unit"] is not None else 0, r["stack_id"]))[0]


def _picker(e: dict, copies: int) -> dict:
    return {"stack_id": e["stack_id"], "card_id": e["card_id"], "name": e["name"], "image": e.get("image"), "identity": mc.colour_identity(e), "source": e["source"],
            "free": copies, "set": e.get("set"), "number": e.get("number"), "unit": e.get("unit"), "cmc": e.get("cmc"),
            "role": mc.read_roles(e)["role"], "kind": mc.card_kind(e), "type": mc.faces(e)[0].get("type_line") or ""}


def _grouped(pool: list[dict], keep) -> list[dict]:
    by: dict[str, list[dict]] = {}
    for e in pool:
        if keep(e):
            by.setdefault(e["name"], []).append(e)
    return [_picker(_pick(v), sum(x["quantity"] for x in v)) for _, v in sorted(by.items())]


def _match(e: dict, q: str | None) -> bool:
    return not q or q.strip().lower() in e["name"].lower()


async def commanders(db, q: str | None = None, singles: bool = False) -> list[dict]:
    """Owned, free cards that can lead a deck."""
    pool = await _pool_entries(db, await _rows(db, singles), singles=singles)
    return _grouped(pool, lambda e: mc.commander_eligible(e) and _match(e, q))


async def partners(db, stack_id: str, q: str | None = None, singles: bool = False) -> list[dict]:
    rows = await _rows(db, singles, {stack_id})
    if stack_id not in rows or not rows[stack_id]["card"]:
        raise HTTPException(404, "commander not found")
    first = _entry(rows[stack_id], 1)
    pool = await _pool_entries(db, rows, singles=singles)
    return _grouped(pool, lambda e: e["stack_id"] != stack_id and mc.can_pair(first, e) and _match(e, q))


async def pool(db, id_: str, q: str | None = None, role: str | None = None, limit: int = 60, singles: bool = False) -> dict:
    """Cards that may go into this deck: free copies inside the colour identity (own reservations do not count)."""
    d = await _get(db, id_)
    rows = await _rows(db, singles, _ids(d))
    ents, _ = _deck_entries(d, rows)
    ident = mtg_deck_rules.identity_of([e for e in ents if e.get("commander")])
    names = {e["name"] for e in ents}
    lead = {e["name"] for e in ents if e.get("commander")}
    items = _grouped(await _pool_entries(db, rows, exclude_deck=id_, singles=singles),
                     lambda e: all(c in ident for c in mc.colour_identity(e)) and e["name"] not in lead and not mc.is_basic(e) and _match(e, q)
                     and (not role or (role == "land" and mc.land_weight(e) == 1.0) or (mc.land_weight(e) < 1.0 and mc.read_roles(e)["role"] == role)))
    for i in items:
        i["in_deck"] = i["name"] in names
    return {"identity": ident, "total": len(items), "items": items[:limit]}


# ---- generator ----------------------------------------------------------------------------------------------------

def _cand_cards(entries: list[dict]) -> list[dict]:
    return [_view(e) for e in entries]


async def _hints(db, ident: list[str], shortfalls: list[dict], owned: set[str], theme: str | None, tribes: list[str]) -> list[dict]:
    """One-card-away hints: catalog cards (not owned, inside the identity) that would fill the weakest roles, for the wishlist."""
    out = []
    for s in sorted(shortfalls, key=lambda s: (s["have"] / s["target"], s["role"]))[:2]:
        rx = mc.ROLE_REGEX.get(s["role"])
        if not rx:
            continue
        found: dict[str, dict] = {}
        async for c in db.cards.find({"tcg": "mtg", "language": {"$ne": "ja"}, "kind": {"$nin": ["sealed", "other"]}, "name": {"$nin": list(owned)},
                                      "color_identity": {"$not": {"$elemMatch": {"$nin": ident}}}, "oracle_text": {"$regex": rx, "$options": "i"}}).limit(400):
            if c["name"] in found or mc.land_weight(c) == 1.0 or mc.read_roles(c)["role"] != s["role"]:
                continue
            found[c["name"]] = c
        def on(c):
            return bool(theme) and (mc.tribal_match(c, tribes) if theme == "tribal" else theme in mc.theme_tags(c))
        for c in sorted(found.values(), key=lambda c: (not on(c), c.get("cmc") or 0, c["name"]))[:3]:
            out.append({"card_id": c["_id"], "name": c["name"], "image": (c.get("images") or {}).get("small"), "variant": (c.get("variants") or [None])[0],
                        "role": s["role"], "why": f"fills {s['role']} ({s['have']} / {s['target']})" + (", on theme" if on(c) else "")})
    return out


async def propose(db, i: MtgProposeIn) -> dict:
    """Candidate decks from the free Deck cards (read only: nothing is stored until `accept`)."""
    rows = await _rows(db, i.singles, set(i.commanders))
    _check_commanders(i.commanders, rows)
    held = await reservation.reserved_map(db)
    for sid in i.commanders:
        if rows[sid]["item"]["quantity"] - held.get(sid, 0) < 1:
            raise HTTPException(409, f"{rows[sid]['card']['name']}: no free copy")
    pool_ = await _pool_entries(db, rows, singles=i.singles)
    cmds = [_entry(rows[s], 1, True) for s in i.commanders]
    out = await asyncio.to_thread(mtg_proposals.propose, pool_, cmds, i.power, i.count, i.seed)
    owned = {e["name"] for e in pool_}
    cands = []
    for c in out["candidates"]:
        rep, ents = c["report"], c["entries"]
        cands.append({"name": " + ".join(e["name"].split(" // ")[0] for e in cmds), "power": i.power, "theme": c["theme"], "tribes": c["tribes"],
                      "commanders": i.commanders, "basic_fill": c["basic_fill"], "cards": _cand_cards(ents), "total": rep["counts"]["total"],
                      "ready": rep["ready"], "verdict": rep["verdict"], "errors": rep["errors"], "warnings": rep["warnings"], "info": rep["info"],
                      "counts": rep["counts"], "roles": rep["roles"], "targets": rep["targets"], "curve": rep["curve"], "pips": rep["pips"],
                      "identity": rep["identity"], "estimate": estimate(ents), "why": c["why"], "left_out": c["left_out"], "shortfalls": c["shortfalls"],
                      "missing": c["missing"], "hints": await _hints(db, rep["identity"], c["shortfalls"], owned, c["theme"], c["tribes"])})
    return {"candidates": cands}


async def accept(db, a: MtgAccept) -> dict:
    """Create the deck from a candidate. Copies are re-checked against what is free NOW (409 names the card)."""
    rows = await _rows(db, ids=set(a.commanders))
    _check_commanders(a.commanders, rows)
    merged = _merge(a.cards)
    if any(c not in merged for c in a.commanders):
        raise HTTPException(422, "commanders must be cards of the deck")
    await _check_fit(db, merged)
    now = datetime.now(timezone.utc)
    doc = {"game": current(), "name": a.name, "power": a.power, "theme": a.theme, "notes": None, "commanders": list(a.commanders),
           "basic_fill": _clean_fill(a.basic_fill), "cards": [{"stack_id": s, "quantity": q} for s, q in merged.items()], "created_at": now, "updated_at": now}
    return await get(db, str((await db.decks.insert_one(doc)).inserted_id))
