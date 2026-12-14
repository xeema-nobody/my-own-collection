"""Trade > Sold (Step 20B): the exit history (sold / gifted / removed) filtered and paged by line, read-only.
A line is one exit row or one whole bundle sale: a bundle's rows are never split across pages. Money = integer cents."""
from collections import defaultdict

from app.game import gf
from app.services.collection import collection as coll
from app.services.trade.purchases import _in_period


async def list_sold(db, since: str | None = None, until: str | None = None, platform: str | None = None, reason: str | None = None,
                    kind: str | None = None, q: str | None = None, limit: int = 30, offset: int = 0) -> dict:
    raw = [x async for x in db.collection_exits.find(gf()).sort([("created_at", -1), ("_id", -1)])]
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": list({x["card_id"] for x in raw})}}, {"name": 1, "kind": 1})}
    q = (q or "").strip().lower()
    plat = (platform or "").strip().lower()

    def keep(x: dict) -> bool:
        c = cards.get(x["card_id"]) or {}
        return ((not reason or x.get("reason") == reason) and (not plat or (x.get("platform") or "").lower() == plat)
                and (not kind or coll.row_kind({"card": c, "item": x}) == kind) and _in_period(x.get("date"), since, until)
                and (not q or q in (c.get("name") or x["card_id"]).lower()))

    rows = [x for x in raw if keep(x)]
    lines: list[list[dict]] = []
    at: dict[str, int] = {}
    for x in rows:   # newest first; a bundle sits at the place of its first row
        b = x.get("bundle_id")
        if b and b in at:
            lines[at[b]].append(x)
        else:
            if b:
                at[b] = len(lines)
            lines.append([x])
    page = [x for line in lines[offset:offset + limit] for x in line]
    eur = [x for x in rows if x.get("currency", "EUR") == "EUR"]
    other: dict[str, int] = defaultdict(int)
    for x in rows:
        if x.get("currency", "EUR") != "EUR" and (n := coll.exit_net(x)):
            other[x["currency"]] += n
    return {"items": await coll.exit_views(db, page), "total_lines": len(lines),
            "totals": {"cards": sum(x["quantity"] for x in rows), "received": sum(coll.exit_net(x) or 0 for x in eur),
                       "realised_known": sum(x["realised"] for x in eur if x.get("realised") is not None), "currency_other": dict(other)}}
