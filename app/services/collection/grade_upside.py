"""Step 11: what a raw single would fetch graded 8 / 9 / 10 at one grader, and the net after the fee.

Computed per request, nothing stored. Reuses the headline resolver (`valuation.resolve_item`) on a virtual
graded item, so sold / market / bucket / lower-grade rules are the ones in pricing.md. Money = integer cents
(base currency); a grade with no graded price is None (never the raw price, never 0).
Net = graded price - raw price of one copy - grading fee; per copy (quantity is not applied).
`worth` = net at grade 9 >= min net (a raw NM card rarely comes back a 10)."""
from datetime import datetime, timedelta

from app.config import settings
from app.core.time import utcnow
from app.services.pricing.pricing import get_rates
from app.services.pricing.valuation import resolve_item

GRADES = (8, 9, 10)
COMPANIES = ("PSA", "BGS", "CGC")


def _cell(card: dict, item: dict, company: str, grade: int, rates: dict, sales: list[dict], now: datetime,
          raw_unit: int | None, fee: int) -> dict | None:
    virtual = {"card_id": item["card_id"], "variant": item.get("variant"), "quantity": 1,
               "grading": {"company": company, "grade": grade}}
    r = resolve_item(card, virtual, rates, sales, now=now)
    if r["match"] == "needs_graded_price" or r["value"] is None:
        return None
    net = None if raw_unit is None else r["value"] - raw_unit - fee
    return {"value": r["value"], "net": net, "estimated": r["estimated"], "thin": r["thin"],
            "sample_size": r["sample_size"], "price_kind": r["price_kind"], "source": r["source"],
            "grade_key_used": r["grade_key_used"], "match": r["match"]}


def _iso(at):
    return at.isoformat() if hasattr(at, "isoformat") else at


def _pop(card: dict | None, company: str) -> dict:
    """Information only (Step 13): count per grade at this grader (plain 10), `total` = grades 1..10, None when the card has
    no population for the grader (0 is a real zero). Never read by net / best_net / worth.
    Step 15: `source` (grader id or `pricecharting`), `official` (the grader's own report), `top` (Pristine / Black Label
    counts, tooltip only), `url`, `as_of`."""
    counts = ((card or {}).get("grade_pop") or {}).get(company)
    if not counts:
        return {"8": None, "9": None, "10": None, "total": None, "as_of": None, "source": None, "official": False,
                "top": None, "url": None}
    meta = (((card or {}).get("grade_pop_meta") or {}).get(company)) or {}
    source = meta.get("source") or (card or {}).get("grade_pop_source") or "pricecharting"
    return {**{str(g): counts.get(str(g)) for g in GRADES},
            "total": sum(counts.get(str(g)) or 0 for g in range(1, 11)),
            "as_of": _iso(meta.get("at") or (card or {}).get("grade_pop_at")), "source": source,
            "official": source != "pricecharting", "top": meta.get("top"), "url": meta.get("url")}


def project(card: dict | None, item: dict, raw_unit: int | None, rates: dict, sales: list[dict], company: str,
            fee: int, min_net: int, now: datetime | None = None) -> dict:
    """Pure: the `grade_upside` block of one stack."""
    now = now or utcnow()
    cells = {str(g): (_cell(card, item, company, g, rates, sales, now, raw_unit, fee) if card else None)
             for g in GRADES}
    nets = [c["net"] for c in cells.values() if c and c["net"] is not None]
    n9 = (cells["9"] or {}).get("net")
    return {"company": company, "fee": fee, "raw_unit": raw_unit, "grades": cells,
            "best_net": max(nets) if nets else None, "worth": n9 is not None and n9 >= min_net,
            "pop": _pop(card, company)}


def raw_unit_of(row: dict) -> int | None:
    """Raw price of one copy (base cents), None when the single has no raw price."""
    q = max(row["item"].get("quantity") or 1, 1)
    return None if row.get("value") is None else round(row["value"] / q)


async def annotate(db, rows: list[dict], company: str | None = None, fee: int | None = None,
                   min_net: int | None = None) -> dict:
    """`{stack_id (str): grade_upside}` for singles rows. Rates and the sales of every involved card
    come from one read each."""
    company = company or settings.grading_default_company
    fee = settings.grading_fee_cents if fee is None else fee
    min_net = settings.grading_min_net_cents if min_net is None else min_net
    now = utcnow()
    rates = await get_rates(db)
    ids = list({r["item"]["card_id"] for r in rows})
    since = now - timedelta(days=settings.sold_window_days)
    sales: dict[str, list[dict]] = {}
    if ids:
        async for s in db.sales.find({"card_id": {"$in": ids}, "variant": None, "sold_at": {"$gte": since, "$lte": now},
                                      "grade_key": {"$ne": "raw"}}):
            sales.setdefault(s["card_id"], []).append(s)
    return {str(r["item"]["_id"]): project(r["card"], r["item"], raw_unit_of(r), rates,
                                           sales.get(r["item"]["card_id"], []), company, fee, min_net, now)
            for r in rows}
