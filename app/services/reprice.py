"""Reprice table + sold-comps alert for listed stacks (roadmap Step 6d, decisions.md 'Reprice').

Read-only against the marketplaces: `confirm` only changes the asking price saved in the app and flags the listing
`needs_platform_update`; the user then updates the platform (for Vinted: "Update on Vinted", which has its own confirm).
Money = integer cents; no market price = `None`, never 0."""
import logging
from datetime import datetime, timedelta, timezone

from bson import ObjectId
from fastapi import HTTPException

from app.game import current
from app.config import settings
from app.db.models import RepriceConfirmIn, StackSaleIn
from app.services import collection as svc
from app.services import copies, sale
from app.services.collection_query import _fetched
from app.services.listing_pack import price_for
from app.services.pricing import get_rates
from app.services.valuation import grade_key

log = logging.getLogger(__name__)
COMPS_PER_STACK = 5          # newest comps per stack and run: a long-listed stack never floods the inbox
SOLD_AVG_N = 10             # newest sold comps averaged in the Listings table
DEFAULT_COMP_DAYS = 30       # listing without a listed_at date: look this far back


def suggested(market: int | None, markup_pct: int | None = None) -> int | None:
    if market is None:
        return None
    pct = settings.reprice_markup_pct if markup_pct is None else markup_pct
    return max(1, round(market * (100 + pct) / 100))


async def _listed(db) -> list[dict]:
    return await svc.in_game(db, await db.collection_items.find({"sale.status": "listed"}).to_list(None))


async def _last_comps(db, item: dict, rates: dict, since: datetime | None = None, limit: int = 1,
                      first_seen_after: datetime | None = None) -> list[dict]:
    q: dict = {"card_id": item["card_id"], "grade_key": grade_key(item)}
    if since:
        q["sold_at"] = {"$gte": since}
    if first_seen_after:
        q["first_seen"] = {"$gt": first_seen_after}   # new to us since the last digest run
    out = []
    async for s in db.sales.find(q).sort("sold_at", -1).limit(limit):
        rate = rates.get(s.get("currency"))
        out.append({"id": str(s["_id"]), "price": s["price"], "currency": s.get("currency"),
                    "price_base": round(s["price"] * rate) if rate else None, "source": s.get("source"),
                    "sold_at": s["sold_at"].date().isoformat() if s.get("sold_at") else None,
                    "condition_unknown": grade_key(item) == "raw"})
    return out


def reference_price(r: dict) -> int | None:
    """Per-copy price the *suggestion* is based on: the highest value among sources that are not stale, estimated ones
    included (a variant copy often only has the base print's PriceCharting price; that is still closer to what EU buyers
    ask than a US-only TCGplayer figure). None when no fresh source has a value: the caller falls back to the market."""
    vals = [s["value"] for s in (r.get("sources") or {}).values() if s.get("value") and not s.get("stale")]
    return max(1, round(max(vals) / r["item"]["quantity"])) if vals else None


def _pc(r: dict) -> dict | None:
    s = (r.get("sources") or {}).get("pricecharting")
    if not s or not s.get("value"):
        return None
    return {"value": max(1, round(s["value"] / r["item"]["quantity"])), "estimated": bool(s.get("estimated"))}


def _avg(comps: list[dict]) -> dict | None:
    """Average of the newest sold comps in base currency (comps without a rate are skipped)."""
    v = [c["price_base"] for c in comps if c.get("price_base")]
    return {"avg": round(sum(v) / len(v)), "n": len(v)} if v else None


def _rows_for(r: dict, comp: dict | None, sold_avg: dict | None = None) -> list[dict]:
    item, card = r["item"], r["card"] or {}
    market = price_for(r, "market", 0)
    ref = reference_price(r)
    base = ref if ref is not None else market
    out = []
    statuses = copies.copy_statuses(item)
    for l in copies.listings_all(item):
        if statuses.get(l["copy"]) != "listed":
            continue                      # a listing on a copy that is not listed (ready / reserved) is not on a platform
        ask = l.get("asking_price")
        same_cur = l.get("currency") == settings.base_currency
        warnings = []
        if market is None:
            warnings.append("no market price")
        if not same_cur:
            warnings.append(f"asking price in {l.get('currency')}: no comparison")
        pct = amount = None
        if market is not None and same_cur and ask:
            amount = market - ask
            pct = round(amount / ask * 100, 1)
        out.append({"item_id": str(item["_id"]), "copy": l["copy"], "card_id": item["card_id"], "name": card.get("name"),
                    "set": (card.get("set") or {}).get("name"), "number": card.get("number"),
                    "grade_key": grade_key(item), "quantity": item["quantity"], "platform": l["platform"],
                    "url": l.get("url"), "currency": l.get("currency"), "asking_price": ask, "market": market,
                    "change_pct": pct, "change_amount": amount,
                    "suggested": suggested(base) if same_cur else None, "last_sold": comp,
                    "fetched": _fetched(r) or (str(r["as_of"])[:10] if r.get("as_of") else None), "reference": ref, "pricecharting": _pc(r), "sold_avg": sold_avg,
                    "needs_platform_update": bool(l.get("needs_platform_update")), "warnings": warnings})
    return out


async def table(db) -> dict:
    items = await _listed(db)
    rates = await get_rates(db)
    rows = []
    for r in await svc.valuate_items(db, items):
        comps = await _last_comps(db, r["item"], rates, limit=SOLD_AVG_N)
        rows += _rows_for(r, comps[0] if comps else None, _avg(comps))
    rows.sort(key=lambda x: (x["change_pct"] is None, -abs(x["change_pct"] or 0)))
    return {"markup_pct": settings.reprice_markup_pct, "threshold_pct": settings.reprice_threshold_pct, "rows": rows}


async def confirm(db, body: RepriceConfirmIn) -> dict:
    """Saves the new asking price on that listing (other listings and `listed_at` kept) and flags it for the platform."""
    it = await db.collection_items.find_one({"_id": svc.oid(body.item_id)})
    copy = body.copy_no or 1
    if not it or copies.copy_statuses(it).get(copy) != "listed":
        raise HTTPException(404, "listed stack not found")
    listings, hit = [], False
    for l in copies.listings_of(it, copy):
        l = {k: v for k, v in l.items() if k != "asking_base"}
        if l["platform"] == body.platform:
            l.update(asking_price=body.asking_price, needs_platform_update=True)
            hit = True
        listings.append(l)
    if not hit:
        raise HTTPException(404, f"no {body.platform} listing on this stack")
    return await sale.set_sale(db, body.item_id, StackSaleIn(status="listed", listings=listings, copy=copy))


def _eur(c: int | None, cur: str | None = None) -> str:
    return "n/a" if c is None else f"{c / 100:.2f} {cur or settings.base_currency}"


def _crossed(pct: float | None, last: float | None) -> bool:
    """A gap alerts when it reaches the threshold, flips side, or grows another threshold step past the last notified
    gap. An unchanged gap (or one that shrank but stays above the threshold) never repeats."""
    if pct is None or abs(pct) < settings.reprice_threshold_pct:
        return False
    if last is None or (pct > 0) != (last > 0):
        return True
    return abs(pct) - abs(last) >= settings.reprice_threshold_pct


async def _digest(db, now: datetime, moved: int, sold: int, top: list[dict]) -> bool:
    """One inbox event per game and day (`digest:<game>:<day>`), counts accumulate over the day's runs and it goes
    unread again when it grows. Zero new things = nothing written."""
    if not (moved or sold):
        return False
    key = f"digest:{current()}:{now:%Y-%m-%d}"
    old = await db.alert_events.find_one({"key": key})
    moved += (old or {}).get("moved", 0)
    sold += (old or {}).get("sold", 0)
    top = sorted(((old or {}).get("top") or []) + top, key=lambda t: -abs(t["pct"]))[:3]
    bits = ([f"{moved} stack{'s' if moved != 1 else ''} moved {settings.reprice_threshold_pct:g}%+ from your ask"] if moved else []) \
        + ([f"{sold} new sold comp{'s' if sold != 1 else ''}"] if sold else [])
    doc = {"rule": "Listings: " + ", ".join(bits), "moved": moved, "sold": sold, "top": top, "link": "/reprice",
           "fired_at": now, "read": False}
    await db.alert_events.update_one({"key": key}, {"$set": doc, "$setOnInsert": {
        "game": current(), "type": "digest", "key": key, "name": None, "card_id": None}}, upsert=True)
    return True


async def evaluate(db) -> dict:
    """Listings digest (Step 14C): ONE inbox event per game and day, never one per item.

    Counts stacks whose market gap to the asking price *crossed* the threshold since it was last notified (state per
    listing in `reprice_state`, cleared when the gap closes) and sold comps first seen since the previous run (capped
    per stack). The Reprice page is the detail. Idempotent, never raises."""
    now = datetime.now(timezone.utc)
    moved = comps_new = 0
    top: list[dict] = []
    try:
        run_id = f"run|{current()}"
        prev = await db.reprice_state.find_one({"_id": run_id})
        last_run = prev["at"].replace(tzinfo=timezone.utc) if prev and prev["at"].tzinfo is None else (prev or {}).get("at")
        items = await _listed(db)
        rates = await get_rates(db)
        seen: set[str] = set()
        for r in await svc.valuate_items(db, items):
            item, name = r["item"], (r["card"] or {}).get("name")
            for row in _rows_for(r, None):
                sid = f"{current()}|{item['_id']}|{row['copy']}|{row['platform']}"
                seen.add(sid)
                st = await db.reprice_state.find_one({"_id": sid})
                pct = row["change_pct"]
                if pct is None or abs(pct) < settings.reprice_threshold_pct:
                    if st:
                        await db.reprice_state.delete_one({"_id": sid})   # gap closed: re-armed
                elif _crossed(pct, (st or {}).get("last_pct")):
                    await db.reprice_state.update_one({"_id": sid}, {"$set": {"last_pct": pct, "at": now}}, upsert=True)
                    moved += 1
                    top.append({"name": name, "platform": row["platform"], "pct": pct})
            listed = [l.get("listed_at") for l in (item.get("sale") or {}).get("listings") or [] if l.get("listed_at")]
            since = (datetime.fromisoformat(min(listed)).replace(tzinfo=timezone.utc) if listed
                     else now - timedelta(days=DEFAULT_COMP_DAYS))
            for c in await _last_comps(db, item, rates, since, COMPS_PER_STACK, first_seen_after=last_run):
                comps_new += 1
        # listings that are gone (sold, delisted) must not keep an old notified gap
        await db.reprice_state.delete_many({"_id": {"$regex": f"^{current()}\\|", "$nin": sorted(seen)}})
        await db.reprice_state.update_one({"_id": run_id}, {"$set": {"at": now}}, upsert=True)
        await _digest(db, now, moved, comps_new, top)
    except Exception:  # noqa: BLE001 - never breaks the caller
        log.exception("reprice evaluation failed")
    return {"price_moves": moved, "sold_comps": comps_new}
