"""Price storage + valuation. Money = integer cents + currency. Missing price = None, never 0.

`prices` is an observation log keyed (card_id, variant, source, kind, grade_key, observed_on):
re-storing on the same UTC day overwrites, a new day adds a point.
`cards.latest_price[source][kind][grade_slot][variant_slot]` denormalises the newest value.
"""
from datetime import date, datetime, timezone

from pymongo import UpdateOne

from app.services import valuation_cache
from app.providers.catalog.common import extract_prices
from app.services.fx import convert, rates_to_base
from app.services.variants import ALIASES, canonical, effective_variants, is_base_print

NO_VARIANT = "_"  # latest_price slot for variant=None
BEST_SOURCES = ("cardmarket", "tcgplayer")  # headline price preference
PRICE_SCHEMA = 2
CATALOG_SOURCES = ("tcgplayer", "cardmarket")  # written by the catalog refresh; the rest is scraped


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def grade_slot(grade_key: str) -> str:
    """Field-name safe grade key ('PSA9.5' -> 'PSA9_5'); dots are path separators in Mongo."""
    return grade_key.replace(".", "_")


def variant_slot(variant: str | None) -> str:
    return variant or NO_VARIANT


def point_key(card_id: str, p: dict, observed_on: str) -> dict:
    return {"card_id": card_id, "variant": p.get("variant"), "source": p["source"],
            "kind": p.get("kind", "market"), "grade_key": p.get("grade_key", "raw"),
            "observed_on": observed_on}


def build_latest(points: list[dict], observed_on: str | None = None, fetched_at: datetime | None = None) -> dict:
    """`observed_on` = our fetch day for points that carry none (log rows carry their own).
    `fetched_at` = our fetch time, same rule (log rows carry their own)."""
    latest: dict = {}
    for p in points:
        slot = (latest.setdefault(p["source"], {}).setdefault(p.get("kind", "market"), {})
                .setdefault(grade_slot(p.get("grade_key", "raw")), {}))
        slot[variant_slot(p.get("variant"))] = {
            "market": p.get("market"), "low": p.get("low"), "avg": p.get("avg"),
            "high": p.get("high"), "currency": p["currency"], "as_of": p.get("as_of"),
            "observed_on": p.get("observed_on") or observed_on,
            "fetched_at": p.get("fetched_at") or fetched_at}
    return latest


def best_base(latest: dict, rates: dict) -> int | None:
    """Headline raw market price in base-currency cents: cardmarket, else tcgplayer."""
    for src in BEST_SOURCES:
        for v in (((latest.get(src) or {}).get("market") or {}).get("raw") or {}).values():
            best = convert(v.get("market"), v["currency"], rates)
            if best is not None:
                return best
    return None


def _obs_op(card_id: str, p: dict, observed_on: str) -> UpdateOne:
    body = {k: v for k, v in p.items() if k not in ("source", "variant", "kind", "grade_key")}
    return UpdateOne(point_key(card_id, p, observed_on),
                     # Step 24D: fetched_at only on insert, so re-fetching an unchanged point the same day writes nothing
                     {"$set": body, "$unset": {"seed": ""}, "$setOnInsert": {"fetched_at": datetime.now(timezone.utc)}},
                     upsert=True)


async def latest_as_of(db, card_ids: list[str], day: str) -> dict[str, dict]:
    """`latest_price` trees rebuilt from the observation log: newest observation per slot on or before `day`."""
    newest: dict[tuple, dict] = {}
    async for p in db.prices.find({"card_id": {"$in": card_ids}, "observed_on": {"$lte": day}}).sort("observed_on", 1):
        newest[(p["card_id"], p["source"], p["kind"], p["grade_key"], p.get("variant"))] = p  # later days overwrite
    by_card: dict[str, list[dict]] = {}
    for (cid, *_), p in newest.items():
        by_card.setdefault(cid, []).append(p)
    return {cid: build_latest(pts) for cid, pts in by_card.items()}


async def store_card_prices(db, card_doc: dict, rates: dict, observed_on: str | None = None) -> int:
    """Upsert today's price points for one catalog card doc and denormalise latest_price onto the card.

    Only the catalog sources' sub-trees of `latest_price` are written: scraped sources
    (see `store_scraped_points`) must survive a catalog refresh. A provider that cannot supply every
    catalog source (TCGdex has no TCGplayer) lists the ones it covers in `card_doc["_sources"]`; the
    others keep their stored value instead of being unset."""
    observed_on = observed_on or today()
    points = extract_prices(card_doc)
    if points:
        await db.prices.bulk_write([_obs_op(card_doc["_id"], p, observed_on) for p in points], ordered=False)
    latest = build_latest(points, observed_on, datetime.now(timezone.utc))
    upd: dict = {"$set": {"price_base": best_base(latest, rates), "price_schema": PRICE_SCHEMA}}
    for src in card_doc.get("_sources", CATALOG_SOURCES):
        if src in latest:
            upd["$set"][f"latest_price.{src}"] = latest[src]
        else:
            upd.setdefault("$unset", {})[f"latest_price.{src}"] = ""
    await db.cards.update_one({"_id": card_doc["_id"]}, upd)
    valuation_cache.bump(soft=True)
    return len(points)


async def store_scraped_points(db, card_id: str, points: list[dict], observed_on: str | None = None) -> int:
    """Store scraped adapter points: observations + per-slot merge into latest_price.

    Never touches catalog sources, `price_base` or `price_schema`. Adapter `as_of` is a `date`
    for sold points; BSON needs a datetime."""
    if not points:
        return 0
    observed_on = observed_on or today()
    pts = [{**p, "as_of": datetime(p["as_of"].year, p["as_of"].month, p["as_of"].day, tzinfo=timezone.utc)}
           if type(p.get("as_of")) is date else p for p in points]
    await db.prices.bulk_write([_obs_op(card_id, p, observed_on) for p in pts], ordered=False)
    sets = {f"latest_price.{src}.{kind}.{g}.{v}": val
            for src, kinds in build_latest(pts, observed_on, datetime.now(timezone.utc)).items() for kind, grades in kinds.items()
            for g, variants in grades.items() for v, val in variants.items()}
    await db.cards.update_one({"_id": card_id}, {"$set": sets})
    valuation_cache.bump(soft=True)
    return len(pts)


def price_entry(card: dict, source: str, variant: str | None, grade_key: str = "raw",
                kind: str = "market") -> tuple[dict | None, bool]:
    """Stored latest_price entry for one slot; bool = estimated (not this variant's own price).

    Order: the exact variant slot; the no-variant slot `_` (unflagged only when the copy is the base print,
    see `variants.is_base_print`, else flagged: it is the base print's price); the source's first variant, flagged."""
    variants = ((((card.get("latest_price") or {}).get(source) or {}).get(kind) or {})
                .get(grade_slot(grade_key)) or {})
    if not variants:
        return None, False
    canon = canonical(variant)
    for key in dict.fromkeys((variant_slot(variant), variant_slot(canon), *(a for a, c in ALIASES.items() if c == canon))):
        if key in variants:
            return variants[key], False
    if NO_VARIANT in variants:
        return variants[NO_VARIANT], not is_base_print(variant, effective_variants(card))
    return next(iter(variants.values())), True


def price_for(card: dict, source: str, variant: str | None, rates: dict, grade_key: str = "raw",
              kind: str = "market") -> tuple[int | None, bool]:
    """Value (base-currency cents) of one copy via a source; bool = estimated (variant fallback)."""
    v, est = price_entry(card, source, variant, grade_key, kind)
    if v is None:
        return None, False
    return convert(v.get("market"), v["currency"], rates), est


async def tracked_card_ids(db) -> set[str]:
    """THE price-scope rule: cards we store and fetch prices for = collection + wishlist.
    (Deck cards are NOT tracked: they are priced on demand, `refresh.refresh_prices(scope="deck")`.)

    Used by refresh, fetch-job target resolution and the purge script. Catalog import stores no prices;
    snapshots, movers and alerts value collection items / wishlist entries, so they are tracked-only by construction."""
    return set(await db.collection_items.distinct("card_id")) | set(await db.wishlist.distinct("card_id"))


async def get_rates(db) -> dict:
    return await rates_to_base(db, {"USD", "EUR"})
