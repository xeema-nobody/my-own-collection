"""Sale state of collection stacks (roadmap Step 6b): status + listings per platform, and the sales report.

Granularity is the stack (see decisions.md). `sale` = {status, listings[], updated_at}; absent = "none".
A sale itself is a `collection_exits` row (services/collection.remove), so sold copies leave the active
collection but stay in history. Money = integer cents; `asking_base` is the asking price per copy in the
base currency, frozen when the listing is saved (valuation never needs rates for it)."""

from fastapi import HTTPException

from app.db.models import StackSaleIn
from app.game import gf
from app.services.collection import copies, reservation
from app.services.collection import ownership as own
from app.services.collection.collection import exit_net, in_game, oid
from app.services.pricing import valuation_cache
from app.services.pricing.pricing import get_rates


def sale_of(item: dict) -> dict:
    """The stack's sale as the API shows it: stack status, a status per copy and listings carrying `copy`."""
    return copies.normalize(item)


def status_of(item: dict) -> str:
    """`listed` (published: some copy has a listing) or `none`. Old stored ready / reserved / withdrawn read as none."""
    return "listed" if (item.get("sale") or {}).get("status") == "listed" else "none"


def copy_status(item: dict, copy: int) -> str:
    return copies.copy_statuses(item).get(copy, "none")


def listed_base(item: dict) -> int:
    """Asking value of a stack in base cents: per listed copy its lowest asking price (copies are priced separately)."""
    if status_of(item) != "listed":
        return 0
    total = 0
    for c, st in copies.copy_statuses(item).items():
        asks = [l["asking_base"] for l in copies.listings_of(item, c) if l.get("asking_base") is not None]
        if st == "listed" and asks:
            total += min(asks)
    return total


def listed_units(item: dict) -> int:
    """Copies of a stack that are published (listed)."""
    return sum(1 for st in copies.copy_statuses(item).values() if st == "listed")


def listed_market(row: dict) -> int:
    """Market value (headline) of the published copies of a valuated stack: the stack value is for all copies, so pro rata."""
    qty = row["item"].get("quantity") or 1
    return round((row["value"] or 0) * listed_units(row["item"]) / qty)


async def set_sale(db, item_id: str, body: StackSaleIn) -> dict:
    """Set the sale of one copy (`body.copy_no`) or, without it, of the whole stack: a non-listed status applies to every
    copy; `listed` marks the copies named in the listings (a listing without `copy` is for every copy: one listing per
    copy is stored) and clears a listed copy that lost its listings. A per-copy call leaves other copies alone."""
    it = await db.collection_items.find_one({"_id": oid(item_id)})
    if it is None:
        raise HTTPException(404, "item not found")
    if body.status != "none":      # clearing a sale is always fine; an own row cannot take one
        own.guard_selling(it, "a sale list")
        if await reservation.held(db, item_id):
            raise HTTPException(409, "copies of this stack are reserved by a deck: take them out of the deck first")
    qty = it["quantity"]
    rates = await get_rates(db)

    def mk(l, copy: int) -> dict:
        if not 1 <= copy <= qty:
            raise HTTPException(422, f"copy must be between 1 and {qty}")
        d = l.model_dump(mode="json", exclude={"copy_no"})
        rate = rates.get(l.currency)
        return {**d, "copy": copy, "asking_base": round(l.asking_price * rate) if rate else None}

    statuses = copies.copy_statuses(it)
    if body.copy_no is not None:
        c = body.copy_no
        if not 1 <= c <= qty:
            raise HTTPException(422, f"copy must be between 1 and {qty}")
        listings = [l for l in copies.listings_all(it) if l["copy"] != c] + [mk(l, c) for l in body.listings]
        statuses[c] = body.status
    else:
        listings = [mk(l, c) for l in body.listings for c in ([l.copy_no] if l.copy_no else range(1, qty + 1))]   # no copy = every copy
        if body.status == "listed":
            for c in {l["copy"] for l in listings}:
                statuses[c] = "listed"
            for c, st in statuses.items():
                if st == "listed" and not any(l["copy"] == c for l in listings):
                    statuses[c] = "none"
        else:
            statuses = {c: body.status for c in statuses}
    doc = copies.build(statuses, listings)
    try:
        r = await db.collection_items.find_one_and_update(
            {"_id": it["_id"]}, {"$set": {"sale": doc}} if doc else {"$unset": {"sale": ""}}, return_document=True)
    finally:
        valuation_cache.bump()
    if r is None:
        raise HTTPException(404, "item not found")
    return {"id": item_id, "sale": sale_of(r)}


async def report(db) -> dict:
    """Published (listed, by platform) now, and sold totals from the exit history. Realised profit and
    average days listed only count sales where they are known (never counted as 0)."""
    items = await in_game(db, [i async for i in db.collection_items.find({"sale.status": "listed"})])
    by_status: dict[str, dict] = {}
    platforms: dict[str, dict] = {}
    for it in items:
        st = copies.copy_statuses(it)
        for status in {v for v in st.values() if v != "none"}:      # a stack with mixed copies counts under each status
            e = by_status.setdefault(status, {"stacks": 0, "cards": 0})
            e["stacks"] += 1
            e["cards"] += sum(1 for v in st.values() if v == status)
        listed = [l for l in copies.listings_all(it) if st.get(l["copy"]) == "listed"]
        for plat in {l["platform"] for l in listed}:
            p = platforms.setdefault(plat, {"stacks": 0, "cards": 0, "value": 0})
            mine = [l for l in listed if l["platform"] == plat]
            p["stacks"] += 1
            p["cards"] += len({l["copy"] for l in mine})
            p["value"] += sum(l.get("asking_base") or 0 for l in mine)
    sold = [x async for x in db.collection_exits.find(gf(reason="sold"))]
    rev = sum(x["total"] if x.get("total") is not None else (x.get("price") or 0) * x["quantity"]
              for x in sold if x.get("currency", "EUR") == "EUR")   # exact row total when present (bundle shares)
    net = sum(exit_net(x) or 0 for x in sold if x.get("currency", "EUR") == "EUR")   # received = price - fees - shipping
    bundles = {x["bundle_id"] for x in sold if x.get("bundle_id")}
    known = [x["realised"] for x in sold if x.get("realised") is not None]
    # `realised_known` counts sales, a bundle once (known when any of its rows is)
    known_sales = sum(1 for x in sold if not x.get("bundle_id") and x.get("realised") is not None) + len(
        {x["bundle_id"] for x in sold if x.get("bundle_id") and x.get("realised") is not None})
    days = [x["listed_days"] for x in sold if x.get("listed_days") is not None]
    return {
        "by_status": by_status,
        "listed_value": sum(listed_base(i) for i in items),
        "platforms": platforms,
        "sold": {"sales": sum(1 for x in sold if not x.get("bundle_id")) + len(bundles), "bundles": len(bundles), "cards": sum(x["quantity"] for x in sold), "revenue": rev, "net": net,
                 "fees": sum(x.get("fees") or 0 for x in sold),
                 "shipping": sum(x.get("shipping_paid") or 0 for x in sold),
                 "realised": sum(known) if known else None, "realised_known": known_sales,
                 "avg_days_to_sell": round(sum(days) / len(days), 1) if days else None},
    }
