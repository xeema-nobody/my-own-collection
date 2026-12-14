"""Purchases and the spent-vs-received comparison (Step 19D). Derived on read, nothing is written:
stacks still owned (`acquired`), the cost snapshot every exit row keeps, and the bundle purchase records.
Money = integer cents; an unknown cost is counted apart, never as 0."""
from collections import defaultdict

from app.game import gf
from app.services.collection import collection as coll

SPENT_TYPES = ("purchased", "traded")
FREE_TYPES = ("pulled", "gift", "other")
EXIT_STATUS = {"sold": "sold", "gifted": "gifted", "removed": "removed"}


def cost_state(acq: dict | None) -> str:
    """spent = a paid purchase / trade with a price; free = pulled / gift / other; no_cost = nothing usable recorded."""
    if not acq or not acq.get("type"):
        return "no_cost"
    if acq["type"] in SPENT_TYPES:
        return "spent" if (acq.get("price") or 0) > 0 else "no_cost"
    return "free" if acq["type"] in FREE_TYPES else "no_cost"


def _day(v) -> str | None:
    if v is None:
        return None
    return v.date().isoformat() if hasattr(v, "date") else str(v)[:10]


async def _cards(db, ids: set[str]) -> dict:
    return {c["_id"]: c async for c in db.cards.find({"_id": {"$in": list(ids)}}, {"name": 1, "number": 1, "set.name": 1, "kind": 1, "tcg": 1})}


def _row(base: dict, card: dict | None, status: str, qty: int, acq: dict | None, date, exit_id: str | None = None) -> dict:
    acq = acq or {}
    unit = acq.get("price")
    state = cost_state(acq or None)
    kind = coll.row_kind({"card": card or {}, "item": base})
    return {
        "id": exit_id or str(base["_id"]), "card_id": base["card_id"], "name": (card or {}).get("name") or base["card_id"],
        "number": (card or {}).get("number"), "set": ((card or {}).get("set") or {}).get("name"), "kind": kind,
        "quantity": qty, "unit_price": unit,
        "total": unit * qty if state == "spent" else None, "currency": acq.get("currency") or "EUR",
        "date": _day(acq.get("date")) or _day(date), "source": acq.get("source"), "type": acq.get("type"),
        "bundle_id": acq.get("bundle_id"), "status": status, "exit_id": exit_id, "cost": state}


async def rows(db) -> list[dict]:
    """Every owned stack and every exit row of the current game as one purchase row."""
    stacks = await coll.in_game(db, await db.collection_items.find({}).to_list(None))
    exits = [x async for x in db.collection_exits.find(gf())]
    cards = await _cards(db, {s["card_id"] for s in stacks} | {x["card_id"] for x in exits})
    out = [_row(s, cards.get(s["card_id"]), "owned", s["quantity"], s.get("acquired"), s.get("created_at")) for s in stacks]
    for x in exits:
        r = _row(x, cards.get(x["card_id"]), EXIT_STATUS.get(x.get("reason"), "removed"), x["quantity"], x.get("acquired"), x.get("date") or x.get("created_at"), str(x["_id"]))
        r["sold_date"] = x.get("date")
        r["reason"] = x.get("reason")
        out.append(r)
    return out


def _in_period(day: str | None, since: str | None, until: str | None) -> bool:
    if day is None:
        return since is None and until is None
    return (since is None or day >= since) and (until is None or day <= until)


async def list_purchases(db, kind: str | None = None, since: str | None = None, until: str | None = None, source: str | None = None,
                         type: str | None = None, status: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    """Bought items (cost known and paid), newest first; a bundle purchase is one grouped line with its members."""
    items = [r for r in await rows(db) if r["cost"] == "spent"]
    q = (q or "").strip().lower()
    items = [r for r in items if (not kind or r["kind"] == kind) and (not type or r["type"] == type) and (not status or r["status"] == status)
             and (not source or (r["source"] or "").lower() == source.lower()) and _in_period(r["date"], since, until)
             and (not q or q in (r["name"] or "").lower())]
    items.sort(key=lambda r: (r["date"] or "", r["id"]), reverse=True)
    bundles = {str(b["_id"]): b async for b in db.collection_bundles.find(gf(kind="purchase"))}
    lines, seen = [], {}
    for r in items:
        bid = r["bundle_id"]
        if bid and bid in bundles:
            if bid not in seen:
                b = bundles[bid]
                seen[bid] = {"line": "bundle", "bundle_id": bid, "date": b.get("date") or r["date"], "source": b.get("source"), "currency": b.get("currency", "EUR"),
                             "total": b.get("total"), "members": [], "quantity": 0}
                lines.append(seen[bid])
            seen[bid]["members"].append(r)
            seen[bid]["quantity"] += r["quantity"]
        else:
            lines.append({"line": "item", **r})
    eur = [r for r in items if r["currency"] == "EUR"]
    page = lines[offset:offset + limit]
    return {"items": page, "total_lines": len(lines), "totals": {"spent": sum(r["total"] for r in eur), "quantity": sum(r["quantity"] for r in items),
            "currency_other": _other(items)}}


def _other(items: list[dict]) -> dict:
    o: dict[str, int] = defaultdict(int)
    for r in items:
        if r["currency"] != "EUR" and r["total"]:
            o[r["currency"]] += r["total"]
    return dict(o)


def _month(day: str | None) -> str | None:
    return day[:7] if day else None


async def _given_away_boxes(db, since: str | None, until: str | None) -> int:
    """Cost of opened boxes (EUR) whose pulled copies were all gifted / removed: nothing held, nothing sold, nothing came back."""
    from app.services.collection import ledger
    lines, _ = await ledger._lines(db)
    total = 0
    for ln in lines.values():
        c = ln["copies"]
        if ln["line"] == "opening" and ln["cost"] and ln["currency"] == "EUR" and c["total"] > 0 and _in_period(ln["date"], since, until) \
                and c["given"] >= c["total"] and not (c["sold"] or c["held_own"] or c["held_selling"] or c["held_deck"] or c["held_mystery"]):
            total += ln["cost"]
    return total


async def report(db, since: str | None = None, until: str | None = None) -> dict:
    """Spent (what was paid), received (sold net), net cash, realised profit, owned at cost, unrecovered. Period filters
    purchases by their date and sales by the sale date; other currencies are listed apart."""
    allrows = await rows(db)
    spent_rows = [r for r in allrows if r["cost"] == "spent" and _in_period(r["date"], since, until)]
    eur = [r for r in spent_rows if r["currency"] == "EUR"]
    spent = sum(r["total"] for r in eur)
    owned_at_cost = sum(r["total"] for r in eur if r["status"] == "owned")
    # F2: an opened box is not lost money: its pulls are tracked on the ledger line. Unrecovered = copies gifted / removed
    # plus the cost of boxes whose pulls were all given away.
    opened_cost = sum(r["total"] for r in eur if r.get("reason") == "opened")
    unrecovered = sum(r["total"] for r in eur if r["status"] in ("gifted", "removed") and r.get("reason") != "opened")
    unrecovered += await _given_away_boxes(db, since, until)
    sold = [x async for x in db.collection_exits.find(gf(reason="sold"))]
    sold = [x for x in sold if _in_period(x.get("date"), since, until) and x.get("currency", "EUR") == "EUR"]
    received = sum(coll.exit_net(x) or 0 for x in sold)
    # linked = the sold copy has a recorded cost or an origin (opening / bundle); unlinked = no input record at all
    unlinked = [x for x in sold if cost_state(x.get("acquired")) != "spent" and not x.get("origins")]
    received_unlinked = sum(coll.exit_net(x) or 0 for x in unlinked)
    known = [x["realised"] for x in sold if x.get("realised") is not None]
    by_month: dict[str, dict] = {}
    for r in eur:
        if (m := _month(r["date"])):
            by_month.setdefault(m, {"month": m, "spent": 0, "received": 0})["spent"] += r["total"]
    for x in sold:
        if (m := _month(x.get("date"))):
            by_month.setdefault(m, {"month": m, "spent": 0, "received": 0})["received"] += coll.exit_net(x) or 0
    by_kind: dict[str, int] = defaultdict(int)
    by_source: dict[str, int] = defaultdict(int)
    for r in eur:
        by_kind[r["kind"]] += r["total"]
        by_source[r["source"] or "unknown"] += r["total"]
    by_platform: dict[str, int] = defaultdict(int)
    for x in sold:
        by_platform[x.get("platform") or "unknown"] += coll.exit_net(x) or 0
    in_p = [r for r in allrows if _in_period(r["date"], since, until)]
    return {
        "since": since, "until": until, "spent": spent, "received": received, "net_cash": received - spent,
        "received_linked": received - received_unlinked, "received_unlinked": received_unlinked, "opened_cost": opened_cost,
        "realised": sum(known) if known else None, "owned_at_cost": owned_at_cost, "unrecovered": unrecovered,
        "exits_cost": spent - owned_at_cost,
        "free_count": sum(r["quantity"] for r in in_p if r["cost"] == "free"),
        "no_cost_count": sum(1 for r in in_p if r["cost"] == "no_cost" and r["status"] == "owned"),
        "by_month": sorted(by_month.values(), key=lambda m: m["month"]),
        "by_kind": dict(by_kind), "by_source": dict(by_source), "by_platform": dict(by_platform),
        "currency_other": _other(spent_rows),
    }
