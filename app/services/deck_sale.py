"""Selling decks on Vinted (roadmap Step 8e): sale listings (single deck, bundle of 2-3, mystery deck), price
suggestion, drafted description, queueing for the Vinted extension and the sale itself.

A listing is `deck_listings`; its photos live in `photos` under stack_id `listing:<id>`. A sold listing consumes the
decks' reserved cards (Deck cards stacks shrink, the deck is deleted) and writes ONE `deck_exits` row (snapshot, price,
fees, shipping, realised). Deck cards carry no cost, so realised = price - fees - shipping. Money = integer cents."""
import math
import random
from datetime import datetime, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.game import current, gf
from app.db.models import DeckListingIn, DeckListingPatch, DeckSaleSettings, DeckSellIn
from app.services import decks as decks_svc
from app.services import origins as og
from app.services import ownership as own
from app.services import photos as photos_svc
from app.services.listing_pack import with_footer

OPEN = ("draft", "queued", "listed")
DEFAULT_CATEGORY = "Card decks"
CONFIG_ID = "deck_sale"
FLOOR_KEY = {"beginner": "floor_beginner", "intermediate": "floor_intermediate", "advanced": "floor_advanced"}
TITLE_MAX = 100


def oid(id_: str) -> ObjectId:
    try:
        return ObjectId(id_)
    except Exception:
        raise HTTPException(404, "listing not found")


# ---- settings -------------------------------------------------------------------------------------------------------

async def get_settings(db) -> dict:
    d = await db.app_config.find_one({"_id": CONFIG_ID}) or {}
    return DeckSaleSettings(**{k: v for k, v in d.items() if k != "_id"}).model_dump()


async def put_settings(db, s: DeckSaleSettings) -> dict:
    await db.app_config.update_one({"_id": CONFIG_ID}, {"$set": s.model_dump()}, upsert=True)
    return s.model_dump()


# ---- pricing (pure) -------------------------------------------------------------------------------------------------

def _euro_up(cents: float) -> int:
    return int(math.ceil(cents / 100.0 - 1e-9) * 100)


def suggest_price(value: int | None, level: str, cfg: dict) -> dict:
    """max(value x factor, floor of the level), whole euros. `value` None (nothing priced) -> the floor alone."""
    floor = cfg[FLOOR_KEY[level]]
    scaled = None if value is None else _euro_up(value * cfg["factor"])
    price = floor if scaled is None else max(scaled, floor)
    return {"value": value, "factor": cfg["factor"], "scaled": scaled, "floor": floor, "price": price,
            "basis": "floor" if scaled is None or scaled < floor else "value"}


def bundle_price(prices: list[int], discount_pct: int) -> int:
    return _euro_up(sum(prices) * (100 - discount_pct) / 100)


# ---- text (pure) ----------------------------------------------------------------------------------------------------

def _mons(cards: list[dict]) -> list[str]:
    seen: dict[str, int] = {}
    for c in sorted(cards, key=lambda c: (-(c.get("value") or 0), c["name"])):
        if c.get("supertype") == "Pokémon":
            seen.setdefault(c["name"], 0)
    return list(seen)


def describe_deck(deck: dict, cards: list[dict], odds: dict | None) -> str:
    mons = _mons(cards)
    energy = ", ".join(f"{n} {t}" for t, n in (deck.get("energy") or {}).items())
    lines = [f"Ready-to-play Pokémon TCG deck: {deck['name']}.",
             f"60 cards, {deck['level']} level, {deck['power']} power" + (f", theme {deck['theme']}" if deck.get("theme") else "") + "."]
    if mons:
        lines.append("Main Pokémon: " + ", ".join(mons[:6]) + ".")
    if energy:
        lines.append(f"Basic energy included: {energy}.")
    if odds:
        lines.append(f"Play-tested: you start with a Basic Pokémon {round(odds['p_basic_opening'] * 100)}% of the time.")
    lines.append("Cards are used (played condition, mixed sets). Sleeves not included. Casual play, not tournament tuned.")
    return "\n".join(lines)


def _title(kind: str, names: list[str], level: str | None) -> str:
    if kind == "mystery":
        t = f"Pokémon mystery deck 60 cards ({level or 'any'} level)"
    elif kind == "bundle":
        t = "Pokémon decks bundle: " + " + ".join(names)
    else:
        t = f"Pokémon deck 60 cards: {names[0]}"
    return t if len(t) <= TITLE_MAX else t[:TITLE_MAX - 1].rstrip() + "…"


# ---- listings -------------------------------------------------------------------------------------------------------

def _view(d: dict) -> dict:
    out = {**d, "id": str(d["_id"])}
    out.pop("_id", None)
    for k in ("created_at", "updated_at"):
        if isinstance(out.get(k), datetime):
            out[k] = out[k].isoformat()
    return out


async def _get(db, id_: str) -> dict:
    d = await db.deck_listings.find_one({"_id": oid(id_)})
    if not d:
        raise HTTPException(404, "listing not found")
    return d


async def _deck_facts(db, deck_id: str) -> dict:
    """Deck + its cards + value + odds. 404 for a missing deck, 409 for one that is not ready."""
    d = await decks_svc._get(db, deck_id)
    rows = await decks_svc._rows_by_stack(db)
    ents = decks_svc._deck_entries(d, rows)
    if any(own.is_own(rows[c["stack_id"]]["item"]) for c in d.get("cards") or [] if c["stack_id"] in rows):
        raise HTTPException(409, f"{d['name']} uses an own card: move it to Selling (or swap it) before listing the deck")
    rep = decks_svc._analyse(d, ents)
    if not rep["ready"]:
        raise HTTPException(409, f"{d['name']} is not ready: {rep['verdict']}")
    return {"deck": d, "cards": ents, "value": decks_svc.estimate(ents)["value"], "odds": rep.get("playtest")}


async def _busy(db, deck_ids: list[str], exclude: str | None = None) -> None:
    q: dict = gf(deck_ids={"$in": deck_ids}, state={"$in": list(OPEN)})
    if exclude:
        q["_id"] = {"$ne": oid(exclude)}
    other = await db.deck_listings.find_one(q, {"_id": 1})
    if other:
        raise HTTPException(409, "a deck is already in an open listing")


async def draft(db, kind: str, deck_ids: list[str], level: str | None, discount: int) -> dict:
    """Title, description and suggested price for a listing (never stored here)."""
    cfg = await get_settings(db)
    if kind == "mystery":
        if level is None:
            raise HTTPException(422, "mystery listing needs a level")
        pool = [d async for d in db.decks.find(gf(random_eligible=True, level=level))]
        vals = []
        for d in pool:
            try:
                vals.append((await _deck_facts(db, str(d["_id"])))["value"])
            except HTTPException:
                pass
        priced = [v for v in vals if v is not None]
        avg = round(sum(priced) / len(priced)) if priced else None
        sug = suggest_price(avg, level, cfg)
        desc = with_footer(f"Mystery Pokémon TCG deck, {level} level: a ready-to-play 60-card deck picked at random from my collection, "
                           f"you get one complete deck. Cards are used (played condition). Casual play.", 2000, min_order=False)
        return {"title": _title(kind, [], level), "description": desc, "suggestion": sug, "price": sug["price"], "eligible": len(pool)}
    want = {"single": (1, 1), "bundle": (2, 3)}[kind]
    if not want[0] <= len(deck_ids) <= want[1] or len(set(deck_ids)) != len(deck_ids):
        raise HTTPException(422, f"a {kind} listing needs {want[0]}" + (f"-{want[1]}" if want[1] != want[0] else "") + " different decks")
    facts = [await _deck_facts(db, i) for i in deck_ids]
    sugs = [suggest_price(f["value"], f["deck"]["level"], cfg) for f in facts]
    names = [f["deck"]["name"] for f in facts]
    if kind == "single":
        f = facts[0]
        return {"title": _title(kind, names, None), "description": with_footer(describe_deck(f["deck"], f["cards"], f["odds"]), 2000, min_order=False),
                "suggestion": sugs[0], "price": sugs[0]["price"]}
    price = bundle_price([s["price"] for s in sugs], discount)
    desc = f"Bundle of {len(facts)} ready-to-play Pokémon decks, {discount}% off compared to buying them separately.\n\n" + \
        "\n\n".join(describe_deck(f["deck"], f["cards"], f["odds"]) for f in facts)
    return {"title": _title(kind, names, None), "description": with_footer(desc, 2000, min_order=False),
            "suggestion": {"decks": sugs, "discount_pct": discount, "price": price}, "price": price}


async def create(db, i: DeckListingIn) -> dict:
    if i.kind == "mystery":
        i.deck_ids = []
    g = await draft(db, i.kind, i.deck_ids, i.level, i.discount_pct)   # validates counts and readiness first
    if i.deck_ids:
        await _busy(db, i.deck_ids)
    now = datetime.now(timezone.utc)
    doc = {"game": current(), "kind": i.kind, "deck_ids": i.deck_ids, "level": i.level, "discount_pct": i.discount_pct, "title": g["title"],
           "description": g["description"], "price": g["price"], "currency": "EUR", "category": DEFAULT_CATEGORY,
           "parcel": "medium", "condition": "Good", "state": "draft", "url": None, "created_at": now, "updated_at": now}
    doc["_id"] = (await db.deck_listings.insert_one(doc)).inserted_id
    return await get(db, str(doc["_id"]))


async def get(db, id_: str) -> dict:
    d = await _get(db, id_)
    out = _view(d)
    out["photos"] = await db.photos.count_documents({"stack_id": f"listing:{id_}"})
    out["decks"] = [{"id": i, "name": (await db.decks.find_one({"_id": decks_svc.oid(i)}, {"name": 1}) or {}).get("name")} for i in d["deck_ids"]]
    return out


async def list_all(db, states: list[str] | None = None) -> list[dict]:
    q = gf(**({"state": {"$in": states}} if states else {}))
    return [await get(db, str(d["_id"])) async for d in db.deck_listings.find(q, {"_id": 1}).sort("created_at", -1)]


async def patch(db, id_: str, p: DeckListingPatch) -> dict:
    d = await _get(db, id_)
    upd = p.model_dump(exclude_unset=True)
    if not upd:
        raise HTTPException(422, "nothing to change")
    if d["state"] == "sold":
        raise HTTPException(409, "listing is sold")
    if "discount_pct" in upd and d["kind"] != "bundle":
        raise HTTPException(422, "discount applies to bundles only")
    if d["state"] == "queued" and set(upd) - {"url"}:
        raise HTTPException(409, "cancel the Vinted queue entry first")
    upd["updated_at"] = datetime.now(timezone.utc)
    await db.deck_listings.update_one({"_id": d["_id"]}, {"$set": upd})
    return await get(db, id_)


async def redraft(db, id_: str) -> dict:
    """Fresh title / description / price from the decks as they are now (the user's edits are replaced)."""
    d = await _get(db, id_)
    if d["state"] != "draft":
        raise HTTPException(409, "only a draft can be redrafted")
    g = await draft(db, d["kind"], d["deck_ids"], d.get("level"), d.get("discount_pct", 10))
    await db.deck_listings.update_one({"_id": d["_id"]}, {"$set": {
        "title": g["title"], "description": g["description"], "price": g["price"], "updated_at": datetime.now(timezone.utc)}})
    return {**await get(db, id_), "suggestion": g["suggestion"]}


async def delete(db, id_: str) -> dict:
    d = await _get(db, id_)
    if d["state"] in ("sold",):
        raise HTTPException(409, "a sold listing is history")
    if await db.publish_queue.find_one({"item_id": f"listing:{id_}", "state": {"$in": ["confirmed", "publishing"]}}, {"_id": 1}):
        raise HTTPException(409, "cancel the Vinted queue entry first")
    await db.deck_listings.delete_one({"_id": d["_id"]})
    await photos_svc.delete_for_stack(db, f"listing:{id_}")
    return {"deleted": True}


# ---- selling --------------------------------------------------------------------------------------------------------

def realised(price: int, fees: int | None, shipping: int | None) -> int:
    return price - (fees or 0) - (shipping or 0)


async def _has_own(db, deck: dict) -> bool:
    ids = [ObjectId(c["stack_id"]) for c in deck.get("cards") or [] if ObjectId.is_valid(c["stack_id"])]
    return bool(ids) and bool(await db.deck_cards.find_one({"_id": {"$in": ids}, "ownership": own.OWN}, {"_id": 1}))


async def _pick_mystery(db, d: dict, deck_id: str | None) -> str:
    q = gf(random_eligible=True, level=d["level"])
    pool = [str(x["_id"]) async for x in db.decks.find(q, {"_id": 1, "cards": 1}) if not await _has_own(db, x)]   # own cards are never sold
    if deck_id:
        if deck_id not in pool:
            raise HTTPException(422, "that deck is not random-eligible at this level")
        return deck_id
    busy = {i for x in await db.deck_listings.find(gf(state={"$in": list(OPEN)}), {"deck_ids": 1}).to_list(None) for i in x["deck_ids"]}
    free = [i for i in pool if i not in busy]
    if not free:
        raise HTTPException(409, "no random-eligible deck of this level is available")
    return random.SystemRandom().choice(free)


async def sell(db, id_: str, b: DeckSellIn) -> dict:
    """Sold listing: exit row first (a crash then duplicates, never loses), then the decks go and their reserved
    cards leave Deck cards, last the listing is closed. Refuses a second sale of the same listing."""
    d = await _get(db, id_)
    if d["state"] == "sold":
        raise HTTPException(409, "listing already sold")
    ids = [await _pick_mystery(db, d, b.deck_id)] if d["kind"] == "mystery" else list(d["deck_ids"])
    snaps, consume = [], {}
    for i in ids:
        deck = await db.decks.find_one({"_id": decks_svc.oid(i)})
        if not deck:
            raise HTTPException(409, "a deck of this listing no longer exists")
        ents = decks_svc._deck_entries(deck, await decks_svc._rows_by_stack(db))
        for c in deck.get("cards") or []:
            consume[c["stack_id"]] = consume.get(c["stack_id"], 0) + c["quantity"]
        snaps.append({"deck_id": i, "name": deck["name"], "level": deck["level"], "power": deck["power"], "energy": deck.get("energy") or {},
                      "value": decks_svc.estimate(ents)["value"],
                      "cards": [{"card_id": e["card_id"], "name": e["name"], "variant": e["variant"], "quantity": e["quantity"], "unit": e["unit"]} for e in ents]})
    stacks = {str(s["_id"]): s async for s in db.deck_cards.find({"_id": {"$in": [ObjectId(k) for k in consume]}})}
    for sid, n in consume.items():
        if sid not in stacks or stacks[sid]["quantity"] < n:
            raise HTTPException(409, "deck cards are missing from the inventory: nothing was sold")
    now = datetime.now(timezone.utc)
    day = (b.date or now.date()).isoformat()
    await db.deck_exits.insert_one({
        "game": current(), "listing_id": id_, "kind": d["kind"], "title": d["title"], "decks": snaps, "price": b.price, "currency": b.currency,
        "fees": b.fees, "shipping_paid": b.shipping_paid, "realised": realised(b.price, b.fees, b.shipping_paid),
        "platform": b.platform, "date": day, "note": b.note, "created_at": now})
    await db.decks.delete_many({"_id": {"$in": [decks_svc.oid(i) for i in ids]}})
    for sid, n in consume.items():
        left = stacks[sid]["quantity"] - n
        if left <= 0:
            await db.deck_cards.delete_one({"_id": stacks[sid]["_id"]})
        else:
            _, o_set, o_unset = og.after_take(stacks[sid], n)
            await db.deck_cards.update_one({"_id": stacks[sid]["_id"]}, {"$set": {"quantity": left, "updated_at": now, **o_set},
                                                                         **({"$unset": o_unset} if o_unset else {})})
    await db.publish_queue.update_many({"item_id": f"listing:{id_}", "state": {"$in": ["confirmed", "publishing"]}},
                                       {"$set": {"state": "cancelled", "updated_at": now}})
    await db.deck_listings.update_one({"_id": d["_id"]}, {"$set": {"state": "sold", "deck_ids": ids, "updated_at": now}})
    return {"sold": True, "decks": [s["name"] for s in snaps], "realised": realised(b.price, b.fees, b.shipping_paid),
            "cards_consumed": sum(consume.values())}


async def exits(db, limit: int = 100) -> list[dict]:
    out = []
    async for e in db.deck_exits.find(gf()).sort("created_at", -1).limit(limit):
        e["id"] = str(e.pop("_id"))
        e["created_at"] = e["created_at"].isoformat()
        out.append(e)
    return out
