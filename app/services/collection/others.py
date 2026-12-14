"""Others (Step 10D): manual items (sleeves, accessories, anything that is not a card or a sealed product).

No catalog lists them, so each is a catalog entry in `cards` with `kind: "other"` (same idea as sealed, services/sealed.py).
The entry id is the game + the normalised name, so the same name is one entry. The user types the unit price; it lives
on the entry as `manual_price` (cents, base currency) and `valuation.resolve_item` reads it. No price = unpriced, never 0.
Owning one is a normal collection stack (raw, condition NM), so ownership, places, removal and exits work unchanged."""
import re

from app.core.time import utcnow
from app.db.models import CollectionIn, OtherIn
from app.game import current
from app.providers.catalog.common import norm
from app.services.collection import collection as coll
from app.services.pricing import valuation_cache
from app.services.pricing.pricing import PRICE_SCHEMA

CONDITION = "NM"


def entry_id(name: str) -> str:
    return f"other:{current()}:{re.sub(r'[^a-z0-9]+', '-', norm(name)).strip('-') or 'item'}"


async def ensure_entry(db, body: OtherIn) -> dict:
    """Define-or-find the entry; a price given on a re-add replaces the stored one."""
    cid = entry_id(body.name)
    doc = {"_id": cid, "kind": "other", "tcg": current(), "external_id": cid.split(":", 2)[2], "name": body.name,
           "name_norm": norm(body.name), "number": "", "number_sort": 0, "supertype": "Other", "subtypes": [], "types": [],
           "rarity": "Other", "set": {"id": "other", "ref_id": None, "name": "Other", "series": None, "release_date": None,
                                      "printed_total": None, "total": None},
           "images": {}, "variants": [], "language": "en", "price_schema": PRICE_SCHEMA,
           "external_ids": {"tcgplayer_url": None, "cardmarket_url": None},
           "search_text": norm(f"{body.name} other"), "updated_at": utcnow()}
    await db.cards.update_one({"_id": cid}, {"$setOnInsert": doc}, upsert=True)
    if body.unit_price is not None:
        await set_price(db, cid, body.unit_price)
    return await db.cards.find_one({"_id": cid}, {"raw": 0})


async def set_price(db, card_id: str, cents: int) -> None:
    """Others and the sealed products of a game with no scraped source (the API checks `manual_priced` first)."""
    await db.cards.update_one({"_id": card_id, "$or": [{"kind": "other"}, {"kind": "sealed", "tcg": {"$nin": ["pokemon", None]}}]},
                              {"$set": {"manual_price": cents}})
    valuation_cache.bump()


async def add(db, body: OtherIn) -> dict:
    entry = await ensure_entry(db, body)
    stack = await coll.add(db, CollectionIn(card_id=entry["_id"], condition=CONDITION, quantity=body.quantity,
                                            acquired=body.acquired, notes=body.notes, ownership=body.ownership,
                                            place_id=body.place_id))
    return {**stack, "entry": {k: entry.get(k) for k in ("_id", "name", "manual_price")}}


async def list_entries(db, q: str | None = None, limit: int = 100) -> list[dict]:
    flt: dict = {"kind": "other", "tcg": current()}
    for tok in norm(q or "").split():
        flt.setdefault("$and", []).append({"search_text": {"$regex": re.escape(tok)}})
    return [{"id": c["_id"], "name": c["name"], "manual_price": c.get("manual_price")}
            async for c in db.cards.find(flt, {"raw": 0}).sort("name_norm", 1).limit(limit)]
