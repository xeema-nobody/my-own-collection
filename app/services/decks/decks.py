"""Decks (roadmap Step 8b): named decks built from the Deck cards inventory.

A deck lists `{stack_id, quantity}` entries (cards are RESERVED, never moved) plus virtual basic energy counts.
Reservation is computed from `decks.cards` (`deck_cards.reserved_map`): one source of truth, a stack's copies can
split across decks. Rules and the cohesion report live in `deck_rules` (pure)."""
import asyncio
import random
import zlib

from bson import ObjectId
from fastapi import HTTPException

from app.core.ids import to_oid
from app.core.time import utcnow
from app.db.models import (
    ENERGY_TYPES,
    CandPlaytest,
    DeckEntry,
    DeckIn,
    DeckPatch,
    ProposalAccept,
    ProposeIn,
)
from app.game import current, gf
from app.services.collection import ownership as own
from app.services.decks import deck_cards as inv
from app.services.decks import deck_rules, playtest
from app.services.decks import proposals as deck_proposals
from app.services.pricing.refresh import refresh_prices


def oid(id_: str) -> ObjectId:
    return to_oid(id_, lambda: HTTPException(404, "deck not found"))


async def _get(db, id_: str) -> dict:
    d = await db.decks.find_one({"_id": oid(id_)})
    if not d:
        raise HTTPException(404, "deck not found")
    return d


def _entry(row: dict, qty: int) -> dict:
    c, it = row["card"] or {}, row["item"]
    unit = None if row["value"] is None else row["value"] / it["quantity"]
    return {"stack_id": str(it["_id"]), "card_id": it["card_id"], "variant": it.get("variant"), "quantity": qty,
            "name": c.get("name") or it["card_id"], "supertype": c.get("supertype"), "subtypes": c.get("subtypes") or [],
            "types": c.get("types") or [], "evolves_from": c.get("evolves_from"), "attacks": c.get("attacks") or [],
            "abilities": c.get("abilities") or [], "has_data": "attacks" in c, "hp": c.get("hp"), "retreat": c.get("retreat"), "weaknesses": c.get("weaknesses") or [],
            "regulation_mark": c.get("regulation_mark"), "trainer_type": c.get("trainer_type"), "effect_text": c.get("effect_text"),
            "ownership": own.of(it), "value": None if unit is None else round(unit * qty), "unit": None if unit is None else round(unit),
            "image": (c.get("images") or {}).get("small"), "set": (c.get("set") or {}).get("name"), "number": c.get("number")}


def _deck_entries(deck: dict, by_stack: dict[str, dict]) -> list[dict]:
    return [_entry(by_stack[c["stack_id"]], c["quantity"]) for c in deck.get("cards") or [] if c["stack_id"] in by_stack]


def estimate(entries: list[dict]) -> dict:
    """Sum of the deck's card values (cents). Missing price stays None, never 0; `value` None only if nothing is priced."""
    priced = [e["value"] for e in entries if e["value"] is not None]
    return {"value": sum(priced) if priced else None, "unpriced": sum(1 for e in entries if e["value"] is None)}


VERDICT_SIMS = 500


def _odds(deck: dict, entries: list[dict]) -> dict | None:
    """Small fixed-seed simulation feeding the verdict: only for a full 60-card deck with a Basic, stable between calls."""
    energy = {k: v for k, v in (deck.get("energy") or {}).items() if v > 0}
    cards = playtest.expand(entries, energy)
    if len(cards) != deck_rules.DECK_SIZE or not any(c["kind"] == "basic" for c in cards):
        return None
    seed = zlib.crc32("|".join(sorted(c["name"] for c in cards)).encode())
    return playtest.stats(cards, VERDICT_SIMS, seed)


def _analyse(deck: dict, entries: list[dict], pool: list[dict] | None = None) -> dict:
    return deck_rules.analyse(deck, entries, pool, _odds(deck, entries))


async def _rows_by_stack(db) -> dict[str, dict]:
    return {str(r["item"]["_id"]): r for r in await inv.valuate(db)}


def _head(d: dict, entries: list[dict], rep: dict) -> dict:
    return {"id": str(d["_id"]), "name": d["name"], "level": d["level"], "power": d["power"], "theme": d.get("theme"),
            "notes": d.get("notes"), "energy": d.get("energy") or {}, "allow_missing": bool(d.get("allow_missing")), "random_eligible": bool(d.get("random_eligible")),
            "total": rep["counts"]["total"], "ready": rep["ready"], "verdict": rep["verdict"],
            "estimate": estimate(entries), "has_own": any(e.get("ownership") == "own" for e in entries), "updated_at": d["updated_at"].isoformat()}


async def list_decks(db) -> list[dict]:
    rows = await _rows_by_stack(db)
    out = []
    async for d in db.decks.find(gf()).sort("updated_at", -1):
        ents = _deck_entries(d, rows)
        out.append(_head(d, ents, _analyse(d, ents)))
    return out


async def create(db, i: DeckIn) -> dict:
    now = utcnow()
    doc = {"game": current(), **i.model_dump(), "cards": [], "energy": {}, "allow_missing": False, "created_at": now, "updated_at": now}
    doc["_id"] = (await db.decks.insert_one(doc)).inserted_id
    return await get(db, str(doc["_id"]))


async def get(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ents = _deck_entries(d, rows)
    held = await inv.reserved_map(db)
    for e in ents:   # copies of this stack still free for this deck (own reservation excluded)
        stack = rows[e["stack_id"]]["item"]
        e["stack_quantity"] = stack["quantity"]
        e["max"] = stack["quantity"] - held.get(e["stack_id"], 0) + e["quantity"]
    return {**_head(d, ents, _analyse(d, ents)), "cards": ents}


async def patch(db, id_: str, p: DeckPatch) -> dict:
    await _get(db, id_)
    upd = p.model_dump(exclude_unset=True)
    if "energy" in upd:
        upd["energy"] = _clean_energy(upd["energy"] or {})
    if not upd:
        raise HTTPException(422, "nothing to change")
    upd["updated_at"] = utcnow()
    await db.decks.update_one({"_id": oid(id_)}, {"$set": upd})
    return await get(db, id_)


async def delete(db, id_: str) -> dict:
    """Dissolve: the deck goes, its reserved cards become free again (nothing else to undo)."""
    if await db.deck_listings.find_one({"deck_ids": id_, "state": {"$in": ["draft", "queued", "listed"]}}, {"_id": 1}):
        raise HTTPException(409, "deck is part of an open sale listing: delete the listing first")
    r = await db.decks.delete_one({"_id": oid(id_)})
    if not r.deleted_count:
        raise HTTPException(404, "deck not found")
    return {"deleted": True}


async def _check_fit(db, merged: dict[str, int], exclude_deck: str | None = None) -> None:
    """Each wanted quantity must fit the stack's free copies (other decks' reservations excluded)."""
    held = await inv.reserved_map(db, exclude_deck=exclude_deck)
    rows = await _rows_by_stack(db)
    for sid, n in merged.items():
        if sid not in rows:
            raise HTTPException(404, f"deck card not found: {sid}")
        free = rows[sid]["item"]["quantity"] - held.get(sid, 0)
        if n > free:
            raise HTTPException(409, f"{rows[sid]['card']['name'] if rows[sid]['card'] else sid}: {n} wanted, {max(free, 0)} free")


def _merge(entries: list[DeckEntry]) -> dict[str, int]:
    merged: dict[str, int] = {}
    for e in entries:
        merged[e.stack_id] = merged.get(e.stack_id, 0) + e.quantity
    return merged


def _clean_energy(e: dict[str, int]) -> dict[str, int]:
    bad = [k for k in e if k not in ENERGY_TYPES]
    if bad or any(v < 0 or v > 60 for v in e.values()):
        raise HTTPException(422, f"energy: types {', '.join(ENERGY_TYPES)}, counts 0-60")
    return {k: v for k, v in e.items() if v > 0}


async def set_cards(db, id_: str, entries: list[DeckEntry]) -> dict:
    """Replace the card list. Each quantity must fit the stack's free copies (other decks' reservations excluded)."""
    await _get(db, id_)
    merged = _merge(entries)
    await _check_fit(db, merged, exclude_deck=id_)
    await db.decks.update_one({"_id": oid(id_)}, {"$set": {
        "cards": [{"stack_id": k, "quantity": v} for k, v in merged.items()], "updated_at": utcnow()}})
    return await get(db, id_)


async def report(db, id_: str) -> dict:
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ents = _deck_entries(d, rows)
    held = await inv.reserved_map(db)
    mine = {c["stack_id"] for c in d.get("cards") or []}
    pool = [{**_entry(r, 0), "quantity": r["item"]["quantity"] - held.get(sid, 0)} for sid, r in rows.items() if sid not in mine]
    pool = [p for p in pool if p["quantity"] > 0]
    rep = _analyse(d, ents, pool)
    rep["estimate"] = estimate(ents)
    return rep


async def price(db, id_: str) -> dict:
    """Fetch catalog prices for this deck's own cards that have none (not tracked, on demand)."""
    d = await _get(db, id_)
    rows = await _rows_by_stack(db)
    ids = sorted({rows[c["stack_id"]]["item"]["card_id"] for c in d.get("cards") or [] if c["stack_id"] in rows})
    if not ids:
        return {"started": False, "cards": 0}
    return {"started": True, "cards": len(ids), "run": refresh_prices("deck", only_missing=True, card_ids=ids)}


async def _playable(db, id_: str) -> tuple[dict, list[dict]]:
    d = await _get(db, id_)
    ents = _deck_entries(d, await _rows_by_stack(db))
    rep = deck_rules.analyse(d, ents)
    if not rep["ready"]:
        raise HTTPException(409, "playtest needs a ready deck: " + rep["verdict"])
    return d, playtest.expand(ents, {k: v for k, v in (d.get("energy") or {}).items() if v > 0})


async def energy_images(db, types: list[str]) -> dict[str, str | None]:
    """Newest English Basic `<Type> Energy` card image per type for the virtual energy (None when the catalog has none)."""
    out: dict[str, str | None] = {}
    for t in types:
        c = await db.cards.find_one({"tcg": "pokemon", "supertype": "Energy", "subtypes": "Basic", "name": f"{t} Energy", "language": {"$ne": "ja"},
                                     "images.small": {"$ne": None}}, {"images": 1}, sort=[("set.release_date", -1)])
        out[t] = ((c or {}).get("images") or {}).get("small")
    return out


async def _view(db, cards: list[dict], state: dict) -> dict:
    """Start response: slots + state; virtual energy gets its card image."""
    imgs = await energy_images(db, sorted({c["name"][:-7] for c in cards if c["kind"] == "energy" and not c["image"] and c["name"].endswith(" Energy")}))
    for c in cards:
        if c["kind"] == "energy" and not c["image"]:
            c["image"] = imgs.get(c["name"][:-7])
    return {"state": state, "cards": cards}


async def playtest_start(db, id_: str, seed: int | None) -> dict:
    _, cards = await _playable(db, id_)
    seed = random.SystemRandom().randrange(2**31) if seed is None else seed
    try:
        return await _view(db, cards, playtest.start(cards, seed))
    except playtest.PlaytestError as e:
        raise HTTPException(422, str(e))


async def playtest_act(db, id_: str, state: dict, action: str, slot: int | None) -> dict:
    _, cards = await _playable(db, id_)
    try:
        return {"state": playtest.act(cards, state, action, slot)}
    except playtest.PlaytestError as e:
        raise HTTPException(422, str(e))


async def playtest_stats(db, id_: str, n: int, seed: int | None) -> dict:
    _, cards = await _playable(db, id_)
    seed = random.SystemRandom().randrange(2**31) if seed is None else seed
    try:
        return playtest.stats(cards, n, seed)
    except playtest.PlaytestError as e:
        raise HTTPException(422, str(e))


async def _candidate_cards(db, a: ProposalAccept) -> list[dict]:
    """Slot list of an UNSAVED candidate (nothing stored). Same checks as `accept`: free copies, ready deck."""
    merged = _merge(a.cards)
    energy = _clean_energy(a.energy)
    await _check_fit(db, merged)
    rows = await _rows_by_stack(db)
    ents = [_entry(rows[k], n) for k, n in merged.items()]
    rep = deck_rules.analyse({"energy": energy, "level": a.level, "power": a.power}, ents)
    if not rep["ready"]:
        raise HTTPException(409, "playtest needs a ready deck: " + rep["verdict"])
    return playtest.expand(ents, {k: v for k, v in energy.items() if v > 0})


async def candidate_playtest(db, op: str, b: CandPlaytest) -> dict:
    cards = await _candidate_cards(db, b.candidate)
    seed = random.SystemRandom().randrange(2**31) if b.seed is None else b.seed
    try:
        if op == "start":
            return await _view(db, cards, playtest.start(cards, seed))
        if op == "stats":
            return await asyncio.to_thread(playtest.stats, cards, b.n, seed)
        if b.state is None or b.action is None:
            raise HTTPException(422, "state and action required")
        return {"state": playtest.act(cards, b.state, b.action, b.slot)}
    except playtest.PlaytestError as e:
        raise HTTPException(422, str(e))


async def _free_pool(db, rows: dict[str, dict]) -> list[dict]:
    held = await inv.reserved_map(db)
    pool = []
    for sid, r in rows.items():
        free = r["item"]["quantity"] - held.get(sid, 0)
        if free > 0:
            pool.append(_entry(r, free))   # value = the free copies' worth
    return pool


async def propose(db, i: ProposeIn) -> dict:
    """Candidate decks from the FREE cards (read only). Each candidate carries its own report + odds; clashes list the
    stacks several candidates want more copies of than are free. Nothing is stored until `accept`."""
    pool = await _free_pool(db, await _rows_by_stack(db))
    out = await asyncio.to_thread(deck_proposals.propose, pool, i.theme, i.level, i.power, i.count, _analyse, i.seed, i.special_energy)
    cands = []
    for c in out["candidates"]:
        rep, ents = c["report"], c["entries"]
        cands.append({**c["deck"], "total": rep["counts"]["total"], "ready": rep["ready"], "verdict": rep["verdict"],
                      "errors": rep["errors"], "warnings": rep["warnings"], "weak": rep["weak"], "playtest": rep["playtest"],
                      "suggested_level": rep["suggested_level"], "suggested_power": rep["suggested_power"], "estimate": estimate(ents),
                      "archetype": c.get("archetype"), "why": c.get("why") or [], "left_out": c.get("left_out") or [],
                      "cards": [{k: e[k] for k in ("stack_id", "card_id", "name", "supertype", "quantity", "value", "image", "set", "number")} for e in ents]})
    used = sorted({t for c in cands for t in c["energy"]})
    return {"candidates": cands, "clashes": out["clashes"], "notes": out["notes"], "hints": await _hint_cards(db, out.get("hints") or []),
            "energy_images": await energy_images(db, used)}


async def _hint_cards(db, hints: list[dict]) -> list[dict]:
    """Attach the newest English print of the missing pre-evolution so the page can add it to the wishlist."""
    for h in hints:
        c = await db.cards.find_one({"tcg": "pokemon", "language": {"$ne": "ja"}, "kind": {"$nin": ["sealed", "other"]}, "name": h["needs"]},
                                    {"_id": 1}, sort=[("set.release_date", -1)])
        h["card_id"] = c["_id"] if c else None
    return hints


async def accept(db, a: ProposalAccept) -> dict:
    """Create the deck from a candidate. The copies are re-checked against what is free NOW (409 names the card)."""
    merged = _merge(a.cards)
    energy = _clean_energy(a.energy)
    await _check_fit(db, merged)
    now = utcnow()
    doc = {"game": current(), "name": a.name, "level": a.level, "power": a.power, "theme": a.theme, "notes": None, "allow_missing": False,
           "energy": energy, "cards": [{"stack_id": k, "quantity": v} for k, v in merged.items()], "created_at": now, "updated_at": now}
    return await get(db, str((await db.decks.insert_one(doc)).inserted_id))
