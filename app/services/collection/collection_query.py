"""Filter / sort / page / total / facets over valuated collection rows (`collection.valuate` output).

Pure functions over the cached rows (services/valuation_cache.py), so a warm request costs a few ms
even at 10k stacks. Money = integer cents. Rows are read-only."""
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone

from app.providers.catalog.common import norm
from app.services.collection import acquisition, copies, ownership, placement
from app.services.collection.collection import present
from app.services.trade import sale

SORTS = ("added", "value", "unit", "cost", "pl", "qty", "name", "set", "updated", "fetched", "asking", "listed", "place", "upside", "published")
DEFAULT_DESC = {"published", "added", "value", "unit", "cost", "pl", "qty", "updated", "fetched", "asking", "listed", "upside"}


@dataclass
class Query:
    q: str | None = None
    tcg: str | None = None
    set: str | None = None
    rarity: str | None = None
    type: str | None = None
    language: str | None = None
    condition: str | None = None
    graded: bool | None = None
    grader: str | None = None
    grade: str | None = None
    acquisition: str | None = None          # purchased|pulled|traded|gift|other|unset
    cost_missing: bool | None = None
    needs_price: bool | None = None
    stale: bool | None = None
    price_min: int | None = None            # cents per copy
    price_max: int | None = None
    pl: str | None = None                   # positive | negative
    card_id: str | None = None
    sale: str | None = None                 # listed (published) | none (not published)
    platform: str | None = None             # a listing exists on this platform
    has_photos: bool | None = None          # needs extra["photo_ids"] (stack ids that have photos)
    ownership: str | None = None            # own | selling (a row with none is selling); None / all = both
    place: str | None = None                # Step 10B: `none` (has unplaced copies) or a place id; extra["place_ids"] = it + below
    in_own: bool | None = None              # Step 10C: the card is (True) / is not (False) in the own collection; own rows count as in
    grade_company: str | None = None        # Step 11: PSA|BGS|CGC, projects grading upside (singles); extra["upside"] = {stack_id: block}
    grading_fee: int | None = None          # cents per card, default GRADING_FEE_CENTS
    worth_grading: bool | None = None       # net at grade 9 >= min net (True) / not (False)
    sort: str = "added"
    order: str | None = None
    page: int = 1
    page_size: int = 50
    extra: dict = field(default_factory=dict)


def grade_str(g) -> str:
    """9.0 -> "9", 9.5 -> "9.5" (grades are stored as numbers, filtered as text)."""
    return f"{g:g}" if isinstance(g, (int, float)) else str(g)


def _pl(r: dict) -> int | None:
    return None if r["value"] is None or r["cost"] is None else r["value"] - r["cost"]


def _unit(r: dict) -> float | None:
    return None if r["value"] is None else r["value"] / r["item"]["quantity"]


def _updated(r: dict) -> str | None:
    """Date of the price behind the value (observed_on, else upstream as_of)."""
    if r.get("observed_on"):
        return str(r["observed_on"])[:10]
    a = r.get("as_of")
    return a.strftime("%Y-%m-%d") if a is not None and hasattr(a, "strftime") else None


def _fetched(r: dict) -> str | None:
    """When the price behind the value was last fetched, as sortable ISO text (UTC, to the second); old data without a
    fetch time falls back to its observation day (what the Singles cell shows). None = no price."""
    t = r.get("fetched_at")
    if isinstance(t, datetime):
        t = (t.astimezone(timezone.utc) if t.tzinfo else t).strftime("%Y-%m-%dT%H:%M:%S")
    if t:
        return str(t)[:19]
    return str(r["observed_on"])[:10] if r.get("observed_on") else None


def _card(r: dict) -> dict:
    return r["card"] or {}


def _in_place(it: dict, q: Query) -> bool:
    cur = placement.norm(it.get("placements"), it["quantity"])
    if q.place == "none":
        return placement.unplaced(it["quantity"], cur) > 0
    return any(x["place_id"] in q.extra.get("place_ids", {q.place}) for x in cur)


def _primary_place(r: dict, paths: dict) -> str | None:
    """Path of the place holding most copies of a stack (ties: first), None when nothing is placed."""
    cur = [x for x in placement.norm(r["item"].get("placements"), r["item"]["quantity"]) if x["place_id"] in paths]
    return paths[max(cur, key=lambda x: x["quantity"])["place_id"]].lower() if cur else None


def _matches(r: dict, q: Query, text: str) -> bool:
    it, c = r["item"], _card(r)
    g = it.get("grading")
    if q.card_id and it["card_id"] != q.card_id:
        return False
    if q.ownership in ("own", "selling") and ownership.of(it) != q.ownership:
        return False
    if q.place and not _in_place(it, q):
        return False
    if q.in_own is not None and (ownership.is_own(it) or it["card_id"] in q.extra.get("own_index", {})) != q.in_own:
        return False
    if q.graded is not None and bool(g) != q.graded:
        return False
    if q.language and it.get("language") != q.language:
        return False
    if q.condition and q.condition not in set(copies.conditions(it).values()):   # any copy of the stack counts
        return False
    if q.grader and (not g or g.get("company") != q.grader):
        return False
    if q.grade and (not g or grade_str(g.get("grade")) != q.grade):
        return False
    if q.acquisition and ((it.get("acquired") or {}).get("type")) != (None if q.acquisition == "unset" else q.acquisition):
        return False
    if q.cost_missing is not None and (r["cost"] is None) != q.cost_missing:
        return False
    if q.needs_price is not None and r["needs_price"] != q.needs_price:
        return False
    if q.stale is not None and bool(r.get("stale")) != q.stale:
        return False
    if q.pl:
        pl = _pl(r)
        if pl is None or (pl <= 0 if q.pl == "positive" else pl >= 0):
            return False
    if q.price_min is not None or q.price_max is not None:
        u = _unit(r)
        if u is None or (q.price_min is not None and u < q.price_min) or (q.price_max is not None and u > q.price_max):
            return False
    if q.sale:
        if sale.status_of(it) != q.sale:
            return False
    if q.has_photos is not None and (str(it["_id"]) in q.extra.get("photo_ids", ())) != q.has_photos:
        return False
    if q.worth_grading is not None and bool((q.extra.get("upside", {}).get(str(it["_id"])) or {}).get("worth")) != q.worth_grading:
        return False
    if q.platform and not any(l["platform"] == q.platform for l in sale.sale_of(it).get("listings") or []):
        return False
    if q.tcg and c.get("tcg") != q.tcg:
        return False
    if q.set and (c.get("set") or {}).get("id") != q.set:
        return False
    if q.rarity and c.get("rarity") != q.rarity:
        return False
    if q.type and q.type not in (c.get("types") or []):
        return False
    if text and text not in (c.get("search_text") or ""):
        return False
    return True


SORT_KEYS = {
    "added": lambda r: r["item"]["created_at"],
    "value": lambda r: r["value"],
    "unit": lambda r: None if r["value"] is None else r["value"] / max(r["item"]["quantity"], 1),  # per copy, as the Unit column
    "cost": lambda r: r["cost"],
    "pl": _pl,
    "qty": lambda r: r["item"]["quantity"],
    "name": lambda r: _card(r).get("name_norm") if _card(r) else None,
    "set": lambda r: ((_card(r).get("set") or {}).get("name", ""), _card(r).get("number_sort", 0), _card(r).get("number", ""))
        if _card(r) else None,
    "updated": _updated,
    "fetched": _fetched,
    "published": lambda r: 1 if sale.status_of(r["item"]) == "listed" else 0,   # published first (desc default)
    "asking": lambda r: sale.listed_base(r["item"]) or None,
    "listed": lambda r: max((l.get("listed_at") or "" for l in sale.sale_of(r["item"]).get("listings") or []),
                            default="") or None,
}


def _net9(r: dict, upside: dict) -> int | None:
    return (((upside.get(str(r["item"]["_id"])) or {}).get("grades") or {}).get("9") or {}).get("net")


def sort_rows(rows: list[dict], sort: str, order: str | None, paths: dict | None = None,
              upside: dict | None = None) -> list[dict]:
    """Sort by `sort`; stacks with no value for that key (None) always go last. Ties keep the
    newest-first order of the stack id so paging is stable."""
    if sort == "place":
        key = lambda r: _primary_place(r, paths or {})
    elif sort == "upside":
        key = lambda r: _net9(r, upside or {})
    else:
        key = SORT_KEYS.get(sort, SORT_KEYS["added"])
    desc = (order == "desc") if order else sort in DEFAULT_DESC
    ordered = sorted(rows, key=lambda r: str(r["item"]["_id"]))  # stable base order
    have = [r for r in ordered if key(r) is not None]
    rest = [r for r in ordered if key(r) is None]
    return sorted(have, key=key, reverse=desc) + rest


def totals(rows: list[dict], upside: dict | None = None) -> dict:
    cs = acquisition.cost_stats(rows)
    out = {"stacks": len(rows), "cards": sum(r["item"]["quantity"] for r in rows),
            "value": sum(r["value"] or 0 for r in rows), "cost": cs["cost"], "pl": cs["pl"],
            "pl_ex_pulled": cs["pl_ex_pulled"], "cost_basis_cost": cs["cost_basis_cost"],
            "cost_basis_cost_ex_pulled": cs["cost_basis_cost_ex_pulled"], "cost_missing": cs["cost_missing"],
            "needs_price": sum(1 for r in rows if r["needs_price"]),
            "unpriced": sum(1 for r in rows if r["value"] is None),
            "listed_stacks": sum(1 for r in rows if sale.status_of(r["item"]) == "listed"),
            "listed_value": sum(sale.listed_base(r["item"]) for r in rows)}
    if upside is not None:   # Step 11: sum of the positive net at 9 over the filtered stacks, x copies
        out["worth_stacks"] = sum(1 for r in rows if (upside.get(str(r["item"]["_id"])) or {}).get("worth"))
        out["grading_potential"] = sum(n * r["item"]["quantity"] for r in rows
                                       if (n := _net9(r, upside)) is not None and n > 0)
    return out


def wants_upside(q: Query) -> bool:
    return q.grade_company is not None or q.sort == "upside" or q.worth_grading is not None


def upside_rows(rows: list[dict], q: Query) -> list[dict]:
    """Rows the grading projection runs on: the filtered set minus the upside filter itself, and only stacks
    with a raw price (no raw price = no net)."""
    text = norm(q.q) if q.q else ""
    free = replace(q, worth_grading=None)
    return [r for r in rows if r["value"] is not None and _matches(r, free, text)]


def query(rows: list[dict], q: Query) -> dict:
    text = norm(q.q) if q.q else ""
    hit = [r for r in rows if _matches(r, q, text)]
    up = q.extra.get("upside")
    hit = sort_rows(hit, q.sort, q.order, q.extra.get("place_paths"), up)
    page = hit[(q.page - 1) * q.page_size: q.page * q.page_size]
    items = [present(r) for r in page]
    if up is not None:
        for it, r in zip(items, page):
            it["grade_upside"] = up.get(str(r["item"]["_id"]))
    if "place_rows" in q.extra:
        from app.services.collection import places
        places.annotate(items, q.extra["place_rows"])
    if "own_index" in q.extra:
        from app.services.collection import owned
        owned.annotate(items, q.extra["own_index"], q.extra.get("place_paths") or {})
    return {"total": len(hit), "items": items, "totals": totals(hit, up)}


def facets(rows: list[dict]) -> dict:
    """Distinct values with stack counts for the filter dropdowns (whole collection)."""
    def count(values) -> list[dict]:
        out: dict[str, int] = {}
        for v in values:
            if v not in (None, ""):
                out[v] = out.get(v, 0) + 1
        return [{"value": k, "count": n} for k, n in sorted(out.items())]

    sets: dict[str, dict] = {}
    for r in rows:
        s = _card(r).get("set") or {}
        if s.get("id"):
            e = sets.setdefault(s["id"], {"value": s["id"], "label": s.get("name") or s["id"], "count": 0})
            e["count"] += 1
    gr = [r["item"]["grading"] for r in rows if r["item"].get("grading")]
    grades = count(grade_str(g.get("grade")) for g in gr)
    grades.sort(key=lambda e: float(e["value"]) if e["value"].replace(".", "", 1).isdigit() else -1, reverse=True)
    return {"sets": sorted(sets.values(), key=lambda e: e["label"].lower()),
            "rarities": count(_card(r).get("rarity") for r in rows),
            "types": count(t for r in rows for t in (_card(r).get("types") or [])),
            "languages": count(r["item"].get("language") for r in rows),
            "conditions": count(c for r in rows for c in set(copies.conditions(r["item"]).values())),
            "graders": count(g.get("company") for g in gr), "grades": grades,
            "sale_statuses": count(sale.status_of(r["item"]) for r in rows),
            "ownerships": count(ownership.of(r["item"]) for r in rows),
            "platforms": count(l["platform"] for r in rows for l in sale.sale_of(r["item"]).get("listings") or [])}
