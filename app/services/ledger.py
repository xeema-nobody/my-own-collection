"""Investment ledger (Step 23, docs/investment-ledger.md): what was spent per opening / bundle / bought item, what is
held now and what really came back when the copies were sold. Derived on read, nothing is stored.

- `opening` line: cost = the box cost snapshot of the opened units; its copies are the stacks / exit rows whose `origins`
  name the opening. `bundle` line: cost = the bundle total; copies from `origins` of kind bundle. `item` line: a bought
  stack or exit row, cost = unit price x the copies NOT claimed by an origin (those belong to their opening / bundle).
- Recovered = net of the sold exit rows x (origin copies / exit copies) (fees and shipping already out). Gifted / removed
  copies recover nothing and are counted as given away. Unpriced held copies are counted, never valued 0.
- Money = integer cents; totals add EUR only, other currencies are listed apart (same rule as `purchases.report`)."""
from collections import defaultdict

from app.game import gf
from app.services import bundles as bundles_svc
from app.services import collection as coll
from app.services import deck_cards, purchases
from app.services import origins as og
from app.services import sale

LINES = ("opening", "bundle", "item")
EMPTY_COPIES = {"total": 0, "held_own": 0, "held_selling": 0, "held_deck": 0, "held_mystery": 0, "sold": 0, "given": 0, "other": 0}


def _blank(line: str, id_: str, label: str, date: str | None, cost: int | None, currency: str, units: int, total: int) -> dict:
    return {"line": line, "id": id_, "label": label, "date": date, "units": units, "cost": cost, "currency": currency,
            "copies": {**EMPTY_COPIES, "total": total}, "held_value": 0, "unpriced": 0, "received": 0, "received_other": {},
            "listed": 0, "given_value": None}


def _held(ln: dict, side: str, n: int, per_copy: int | None) -> None:
    ln["copies"][side] += n
    if per_copy is None:
        ln["unpriced"] += n
    else:
        ln["held_value"] += per_copy * n


def _per_copy(v: dict) -> int | None:
    return None if v["value"] is None else round(v["value"] / v["item"]["quantity"])


def _sold(ln: dict, x: dict, n: int) -> None:
    ln["copies"]["sold"] += n
    net = og.share(coll.exit_net(x), n, x["quantity"])
    if net is None:
        return
    if x.get("currency", "EUR") == "EUR":
        ln["received"] += net
    else:
        ln["received_other"][x["currency"]] = ln["received_other"].get(x["currency"], 0) + net


def finish(ln: dict) -> dict:
    """Derived numbers of a line (percent, remaining, result) once its parts are summed."""
    c = ln["copies"]
    c["other"] = max(c["total"] - sum(c[k] for k in ("held_own", "held_selling", "held_deck", "held_mystery", "sold", "given")), 0)
    cost, eur = ln["cost"], ln["currency"] == "EUR"
    ln["recovered_pct"] = bundles_svc.pct_of(ln["received"], cost) if eur else None
    ln["remaining"] = None if cost is None or not eur else cost - ln["received"]
    ln["result"] = None if cost is None or not eur else ln["received"] + ln["held_value"] - cost
    ln["recovered"] = cost is not None and eur and ln["received"] >= cost
    return ln


async def _values(db) -> tuple[dict, dict]:
    """{stack_id: valuation row} of the collection (all kinds, both sides) and of the deck cards."""
    return ({str(v["item"]["_id"]): v for v in await coll.valuate(db, kind="all")},
            {str(v["item"]["_id"]): v for v in await deck_cards.valuate(db)})


async def _lines(db) -> tuple[dict, dict]:
    """All lines keyed `(line, id)` plus the member detail per line (for the detail endpoint)."""
    out: dict[tuple[str, str], dict] = {}
    detail: dict[tuple[str, str], dict] = defaultdict(lambda: {"held": [], "sold": [], "given": []})
    cards: dict = {}

    # ---- origin lines: openings and purchase bundles -----------------------------------------------------------
    for o in [o async for o in db.openings.find(gf())]:
        a = o.get("acquired") or {}
        cost = round(a["price"] * o["quantity"]) if (a.get("price") or 0) > 0 else None
        out[("opening", str(o["_id"]))] = _blank("opening", str(o["_id"]), o["name"], o.get("date"), cost, a.get("currency") or "EUR",
                                                 o["quantity"], sum(p["quantity"] for p in o.get("pulls") or []))
    for b in [b async for b in db.collection_bundles.find(gf(kind="purchase"))]:
        n = sum(m.get("quantity") or 0 for m in b.get("members") or [])
        out[("bundle", str(b["_id"]))] = _blank("bundle", str(b["_id"]), b.get("source") or f"Bundle of {len(b.get('members') or [])} cards",
                                                b.get("date"), b.get("total"), b.get("currency") or "EUR", n, n)
        out[("bundle", str(b["_id"]))]["status"] = b.get("status")

    vals, dvals = await _values(db)
    names = {}

    async def name_of(card_id: str) -> str:
        if card_id not in names:
            c = await db.cards.find_one({"_id": card_id}, {"name": 1})
            names[card_id] = (c or {}).get("name") or card_id
        return names[card_id]

    def member(source: str, it: dict, n: int, v: dict | None, name: str) -> dict:
        return {"source": source, "stack_id": str(it["_id"]), "card_id": it["card_id"], "name": name, "ownership": it.get("ownership") or "selling",
                "quantity": n, "value": None if v is None or v["value"] is None else round(v["value"] * n / it["quantity"])}

    # ---- held copies: collection stacks, deck cards, mystery products ------------------------------------------
    every = await coll.in_game(db, await db.collection_items.find({}).to_list(None))
    stacks = {str(i["_id"]): i for i in every}
    for it in [i for i in every if i.get("origins")]:
        v = vals.get(str(it["_id"]))
        listed = sale.status_of(it) == "listed"
        side = "held_own" if it.get("ownership") == "own" else "held_selling"
        for x in og.norm(it.get("origins"), it["quantity"]):
            ln = out.get((x["kind"], x["id"]))
            if ln is None:
                continue
            _held(ln, side, x["quantity"], None if v is None else _per_copy(v))
            ln["listed"] += x["quantity"] if listed else 0
            detail[(x["kind"], x["id"])]["held"].append(member("collection", it, x["quantity"], v, await name_of(it["card_id"])))
    for it in [d async for d in db.deck_cards.find({**gf(), "origins.0": {"$exists": True}})]:
        v = dvals.get(str(it["_id"]))
        for x in og.norm(it.get("origins"), it["quantity"]):
            ln = out.get((x["kind"], x["id"]))
            if ln is None:
                continue
            _held(ln, "held_deck", x["quantity"], None if v is None else _per_copy(v))
            detail[(x["kind"], x["id"])]["held"].append(member("deck", it, x["quantity"], v, await name_of(it["card_id"])))
    for p in [p async for p in db.mystery_products.find(gf())]:
        for it in p.get("items") or []:
            for x in og.norm(it.get("origins"), it["quantity"]):
                ln = out.get((x["kind"], x["id"]))
                if ln is None or p.get("state") == "sold":
                    continue                      # inside a sold mystery product: no proceeds are linked, shows as "other"
                unit = it.get("unit_value")
                _held(ln, "held_mystery", x["quantity"], unit)
                detail[(x["kind"], x["id"])]["held"].append({
                    "source": "mystery", "stack_id": it["stack_id"], "card_id": it["card_id"], "name": it["name"], "ownership": "selling",
                    "quantity": x["quantity"], "value": None if unit is None else unit * x["quantity"]})

    # ---- exit rows: sold (received) and given away, plus the bought-item lines ----------------------------------
    exits = [x async for x in db.collection_exits.find(gf())]
    for x in exits:
        for og_ in og.clean(x.get("origins")):
            ln = out.get((og_["kind"], og_["id"]))
            if ln is None:
                continue
            if x.get("reason") == "sold":
                _sold(ln, x, og_["quantity"])
                detail[(og_["kind"], og_["id"])]["sold"].append({
                    "exit_id": str(x["_id"]), "card_id": x["card_id"], "name": await name_of(x["card_id"]), "date": x.get("date"),
                    "quantity": og_["quantity"], "net": og.share(coll.exit_net(x), og_["quantity"], x["quantity"]),
                    "currency": x.get("currency", "EUR"), "platform": x.get("platform")})
            elif x.get("reason") in ("gifted", "removed"):
                ln["copies"]["given"] += og_["quantity"]
                detail[(og_["kind"], og_["id"])]["given"].append({
                    "exit_id": str(x["_id"]), "card_id": x["card_id"], "name": await name_of(x["card_id"]), "date": x.get("date"),
                    "quantity": og_["quantity"], "reason": x.get("reason")})

    # ---- bought items: cost of the copies no origin claims ------------------------------------------------------
    rows = await purchases.rows(db)
    exit_by_id = {str(x["_id"]): x for x in exits}
    for r in rows:
        if r["cost"] != "spent":
            continue
        src = exit_by_id.get(r["exit_id"]) if r["exit_id"] else stacks.get(r["id"])
        if src is None or src.get("reason") == "opened":      # an opened box's cost is on its opening line
            continue
        n = r["quantity"] - og.total(og.norm(src.get("origins"), r["quantity"]))
        if n <= 0:
            continue
        ln = _blank("item", r["id"], r["name"], r["date"], round(r["unit_price"] * n), r["currency"], n, n)
        ln["kind"] = r["kind"]
        if r["exit_id"]:
            if src.get("reason") == "sold":
                _sold(ln, src, n)
                detail[("item", r["id"])]["sold"].append({"exit_id": r["id"], "card_id": r["card_id"], "name": r["name"], "date": src.get("date"),
                                                           "quantity": n, "net": og.share(coll.exit_net(src), n, src["quantity"]),
                                                           "currency": src.get("currency", "EUR"), "platform": src.get("platform")})
            else:
                ln["copies"]["given"] += n
        else:
            v = vals.get(r["id"])
            _held(ln, "held_own" if src.get("ownership") == "own" else "held_selling", n, None if v is None else _per_copy(v))
            ln["listed"] += n if sale.status_of(src) == "listed" else 0
            detail[("item", r["id"])]["held"].append(member("collection", src, n, v, r["name"]))
        out[("item", r["id"])] = ln
    return out, detail


def _oid(i):
    from bson import ObjectId
    try:
        return ObjectId(i)
    except Exception:  # noqa: BLE001
        return None


def _keep(ln: dict, kind: str | None, status: str | None, since: str | None, until: str | None, q: str | None) -> bool:
    if kind and ln["line"] != kind:
        return False
    if status == "recovered" and not ln["recovered"]:
        return False
    if status == "open" and ln["recovered"]:
        return False
    if not purchases._in_period(ln["date"], since, until):
        return False
    return not q or q.strip().lower() in (ln["label"] or "").lower()


def _totals(lines: list[dict]) -> dict:
    eur = [ln for ln in lines if ln["currency"] == "EUR"]
    known = [ln for ln in eur if ln["cost"] is not None]
    other: dict[str, int] = defaultdict(int)
    for ln in lines:
        if ln["currency"] != "EUR" and ln["cost"]:
            other[ln["currency"]] += ln["cost"]
    return {"lines": len(lines), "cost": sum(ln["cost"] for ln in known), "cost_unknown": sum(1 for ln in eur if ln["cost"] is None),
            "received": sum(ln["received"] for ln in eur), "held_value": sum(ln["held_value"] for ln in eur),
            "unpriced": sum(ln["unpriced"] for ln in eur), "result": sum(ln["result"] for ln in known),
            "not_recovered": sum(1 for ln in known if not ln["recovered"]), "currency_other": dict(other),
            "listed": sum(ln["listed"] for ln in lines)}


async def ledger(db, kind: str | None = None, status: str | None = None, since: str | None = None, until: str | None = None,
                 q: str | None = None, limit: int = 50, offset: int = 0) -> dict:
    lines, _ = await _lines(db)
    kept = [finish(ln) for ln in lines.values()]
    kept = [ln for ln in kept if _keep(ln, kind, status, since, until, q)]
    kept.sort(key=lambda ln: (ln["date"] or "", ln["id"]), reverse=True)
    return {"items": kept[offset:offset + limit], "total_lines": len(kept), "totals": _totals(kept)}


async def line_detail(db, line: str, id_: str) -> dict | None:
    lines, detail = await _lines(db)
    ln = lines.get((line, id_))
    if ln is None:
        return None
    return {**finish(ln), **detail[(line, id_)]}


async def labels(db, origin_lists: list) -> dict[str, dict]:
    """`{"<kind>:<id>": {label, cost, currency, date}}` for every origin named in the given lists (small, no valuation)."""
    want = {(x["kind"], x["id"]) for lst in origin_lists for x in og.clean(lst)}
    out: dict[str, dict] = {}
    ops = [i for k, i in want if k == "opening"]
    if ops:
        for o in [o async for o in db.openings.find({"_id": {"$in": [x for x in map(_oid, ops) if x]}})]:
            a = o.get("acquired") or {}
            out[f"opening:{o['_id']}"] = {"label": o["name"], "cost": round(a["price"] * o["quantity"]) if (a.get("price") or 0) > 0 else None,
                                          "currency": a.get("currency") or "EUR", "date": o.get("date")}
    bs = [i for k, i in want if k == "bundle"]
    if bs:
        for b in [b async for b in db.collection_bundles.find({"_id": {"$in": [x for x in map(_oid, bs) if x]}})]:
            out[f"bundle:{b['_id']}"] = {"label": b.get("source") or "Bundle", "cost": b.get("total"), "currency": b.get("currency") or "EUR",
                                         "date": b.get("date")}
    return out


async def with_labels(db, rows: list[dict]) -> list[dict]:
    """Rows with an `origins` list get each entry's label / cost (in place, returns the rows)."""
    lab = await labels(db, [r.get("origins") for r in rows if r.get("origins")])
    for r in rows:
        if r.get("origins"):
            r["origins"] = [{**x, **{k: v for k, v in (lab.get(f"{x['kind']}:{x['id']}") or {}).items()}} for x in og.clean(r["origins"])]
    return rows
