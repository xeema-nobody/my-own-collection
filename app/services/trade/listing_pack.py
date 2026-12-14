"""Listing pack (roadmap 6c): per stack a ready title / description / price / photo list for Vinted, and a
Cardmarket stock sheet. Nothing is published or marked here; marking Listed goes through `sale.set_sale`.
Money is integer cents; a stack without a price gets `price None` + a warning, never 0."""
import csv
import io
import zipfile

from bson import ObjectId

from app.core.variants import label as variant_label
from app.services.collection import collection as svc
from app.services.collection import copies
from app.services.collection import ownership as own
from app.services.collection import photos as photos_svc

VINTED_TITLE_MAX = 100  # Vinted's own limits; truncation is reported as a warning
VINTED_DESC_MAX = 2000
STRATEGIES = ("market", "under", "floor")
LANG = {"en": "English", "ja": "Japanese", "es": "Spanish", "it": "Italian", "fr": "French", "de": "German",
        "pt": "Portuguese", "ko": "Korean", "zh": "Chinese"}
COND = {"NM": "Near Mint", "EX": "Excellent", "LP": "Lightly Played", "MP": "Moderately Played", "HP": "Heavily Played", "DMG": "Damaged"}
# Cardmarket grades: MT NM EX GD LP PL PO. Assumed mapping from our five levels (see decisions.md).
CM_COND = {"NM": "NM", "EX": "EX", "LP": "EX", "MP": "GD", "HP": "LP", "DMG": "PL"}
# Vinted mapping decided with the user 2026-11-11 (docs/vinted-sell-flow.md); editable per row in the Publish table.
VINTED_COND = {"raw": "Very good", "slab": "New without tags", "sealed": "New with tags"}
VINTED_PARCEL = {"raw": "small", "slab": "medium", "sealed": "medium"}
CM_COLUMNS = ["name", "set", "number", "language", "condition", "quantity", "price", "comment"]


def _grade_text(g: dict) -> str:
    company = g.get("grader_name") if g["company"] == "OTHER" else g["company"]
    grade = g["grade"]
    return f"{company or 'Other'} {int(grade) if float(grade).is_integer() else grade}"


# Closing lines of a Vinted description, after two empty lines. The minimum applies to single cards / slabs / sealed
# (a deck or a mystery box is always above it), offers apply to every listing.
MIN_ORDER_EUR = 5
MIN_ORDER_LINE = f"🛒 Minimum order €{MIN_ORDER_EUR}: if this item costs less, I'm happy to combine it with others to reach it."
OFFERS_LINE = "🤝 Fair offers are welcome, just send me a message."


def with_footer(desc: str, limit: int, warnings: list[str] | None = None, min_order: bool = True) -> str:
    """`desc` + two empty lines + the footer lines; the body is shortened (never the footer) to stay within `limit`."""
    footer = "\n\n\n" + "\n".join(([MIN_ORDER_LINE] if min_order else []) + [OFFERS_LINE])
    return _cut(desc, limit - len(footer), "description", warnings if warnings is not None else []) + footer


def _cut(text: str, limit: int, what: str, warnings: list[str]) -> str:
    if len(text) <= limit:
        return text
    warnings.append(f"{what} cut to {limit} characters")
    return text[:limit - 1].rstrip() + "…"


def price_for(row: dict, strategy: str, pct: int) -> int | None:
    """Asking price per copy in base-currency cents, or None when the stack has no price."""
    qty = row["item"]["quantity"]
    if row["value"] is None:
        return None
    if strategy == "floor":
        lo = (row.get("spread") or {}).get("min")
        base = lo if lo is not None else row["value"]
    elif strategy == "under":
        base = row["value"] * (100 - pct) / 100
    else:
        base = row["value"]
    return max(1, round(base / qty))


# Sub-sets that print their own number prefix: the prefix already says it, so the set name drops the suffix.
GALLERY = {"TG": " Trainer Gallery", "GG": " Galarian Gallery"}


# Catalog set id -> the name buyers know on Vinted (the catalog name is wrong or inconsistent for titles).
SET_LABEL = {"cel25c": "Celebrations 25th", "me55c": "30th Celebration", "svp": "Scarlet & Violet Promos"}
# Special reprint sets: many cards look exactly like the old print and the catalog number is the OLD set's number
# (Cleffa 20 in Celebrations: Classic Collection), so titles / descriptions carry set and name only, no number.
REPRINT_SETS = {"cel25c", "me55c", "30th-c"}


def _card_number(c: dict) -> str:
    """Number shown in titles: empty for reprint sets (the number is the old set's, it would mislead)."""
    return "" if (c.get("set") or {}).get("id") in REPRINT_SETS else str(c.get("number", ""))


def _set_label(c: dict) -> str:
    """Set name for titles, e.g. 'Lost Origin Trainer Gallery' + TG09 -> 'Lost Origin' (the TG prefix says it)."""
    sid = (c.get("set") or {}).get("id")
    if sid in SET_LABEL:
        return SET_LABEL[sid]
    name, num = (c.get("set") or {}).get("name", ""), str(c.get("number", ""))
    suffix = GALLERY.get(num[:2].upper()) if num[2:3].isdigit() else None
    return name[:-len(suffix)] if suffix and name.endswith(suffix) else name


def is_sealed(row: dict) -> bool:
    return (row.get("card") or {}).get("kind") == "sealed"


def _kind(row: dict) -> str:
    return "sealed" if is_sealed(row) else "slab" if row["item"].get("grading") else "raw"


def _sealed_text(row: dict) -> tuple[str, str]:
    it, c = row["item"], row["card"]
    name = c["name"]
    lines = [f"✨ {name} - sealed", f"Language: {LANG.get(it.get('language', 'en'), it.get('language'))}",
             "Condition: brand new, factory sealed"]
    if it["quantity"] > 1:
        lines.append(f"Quantity available: {it['quantity']}")
    lines += ["📦 Packed carefully and shipped with care.", "💬 Questions? Send me a message!"]
    title = f"{name} - sealed" + (f" - {LANG.get(it['language'], it['language'])}" if it.get("language", "en") != "en" else "")
    return title, "\n".join(lines)


def _text(row: dict) -> tuple[str, str]:
    if is_sealed(row):
        return _sealed_text(row)
    it, c = row["item"], row["card"] or {}
    g = it.get("grading")
    name, label, num = c.get("name", "Card"), _set_label(c), _card_number(c)
    where = f"{label} {num}".strip()
    lines = [f"✨ {name} - {where}"]
    if it.get("variant") and len(c.get("variants") or []) > 1:  # only worth saying when the card has several versions
        lines.append(f"Variant: {variant_label(it['variant'])}")
    lines.append(f"Language: {LANG.get(it.get('language', 'en'), it.get('language'))}")
    if g:
        lines.append(f"Graded: {_grade_text(g)}" + (f", cert {g['cert_number']}" if g.get("cert_number") else ""))
        if g.get("report_url"):
            lines.append(f"Report: {g['report_url']}")
    else:
        lines.append(f"Condition: {COND.get(it.get('condition'), it.get('condition'))}")
    if it["quantity"] > 1 and not g:
        lines.append(f"Quantity available: {it['quantity']}")
    lines.append("📦 Packed carefully and shipped with care.")
    lines.append("💬 Questions, or want to combine several cards? Send me a message!")
    title_bits = [name, where, _grade_text(g) if g else it.get("condition", "")]  # short code (NM, EX, LP...); full name is in the description
    if it.get("language", "en") != "en":
        title_bits.append(LANG.get(it["language"], it["language"]))
    return " - ".join(b for b in title_bits if b), "\n".join(lines)


async def _photo_ids(db, stack_id: str, copy: int | None = None) -> list[str]:
    """Photo ids in listing order (cover first): one copy's, or the whole stack's when `copy` is None."""
    ps = await photos_svc.list_for_copy(db, stack_id, copy) if copy else await photos_svc.list_for_stack(db, stack_id)
    ps.sort(key=lambda p: (not p["cover"], p["order"]))  # cover first
    return [p["id"] for p in ps]


async def _stored_vinted(db, stack_id: str, copy: int, item: dict) -> dict | None:
    """What the copy was last published with on Vinted: text + mapping from the newest published queue entry, price from
    the stored Vinted listing (the user may have changed it since). None when never published or no Vinted listing."""
    listing = next((l for l in copies.listings_of(item, copy) if l.get("platform") == "vinted"), None)
    last = await db.publish_queue.find_one({"item_id": {"$in": copies.item_ids(stack_id, copy)}, "state": "published"}, sort=[("updated_at", -1)])
    if not listing or not last:
        return None
    p = last["payload"]
    return {"title": p["title"], "description": p["description"], "condition": p["condition"], "parcel": p["parcel"],
            "price": listing["asking_price"]}


async def _queued_vinted(db, stack_id: str, copy: int) -> dict | None:
    """Payload of the copy's active (confirmed / publishing) queue entry, shown instead of today's market price."""
    cur = await db.publish_queue.find_one({"item_id": {"$in": copies.item_ids(stack_id, copy)}, "state": {"$in": ["confirmed", "publishing"]}},
                                          sort=[("updated_at", -1)])
    if not cur:
        return None
    p = cur["payload"]
    return {k: p[k] for k in ("title", "description", "condition", "parcel", "price")}


async def build_pack(db, ids: list[str], platform: str, strategy: str = "market", pct: int = 5) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"strategy must be one of {', '.join(STRATEGIES)}")
    stack_ids = list(dict.fromkeys(copies.stack_of(i) for i in ids))
    items = await db.collection_items.find({"_id": {"$in": [svc.oid(i) for i in stack_ids]}}).to_list(None)
    for it in items:
        own.guard_selling(it, "a listing pack")
    found = {str(i["_id"]) for i in items}
    rows = {str(r["item"]["_id"]): r for r in await svc.valuate_items(db, items)}
    out, missing = [], [i for i in ids if copies.stack_of(i) not in found]
    per_copy = platform == "vinted"       # a Vinted publication is one copy; the Cardmarket stock sheet is one row per stack
    wanted: list[tuple[str, int | None]] = []
    for i in dict.fromkeys(ids):
        sid, c = copies.stack_of(i), copies.parse(i)[1]
        r = rows.get(sid)
        if not r:
            continue
        if not per_copy:
            wanted.append((sid, None))
        elif "#" in i:
            wanted.append((sid, c))      # `<stack>#<copy>`: that copy (0 = malformed, reported below)
        else:
            wanted += [(sid, n) for n in range(1, r["item"]["quantity"] + 1)]   # a bare stack id: every copy
    for sid, copy in dict.fromkeys(wanted):
        r = rows[sid]
        if copy is not None and not 1 <= copy <= r["item"]["quantity"]:
            missing.append(f"{sid}#{copy}")
            continue
        warnings: list[str] = []
        one = {**r, "item": {**r["item"], "quantity": 1, "condition": copies.condition_of(r["item"], copy)}} if copy else r   # a single copy: no quantity line, its own condition
        title, desc = _text(one)
        price = price_for(r, strategy, pct)
        if price is None:
            warnings.append("needs price: no market price for this stack")
        photos = await _photo_ids(db, sid, copy)
        if not photos:
            warnings.append("no photos")
        if platform == "vinted":
            title = _cut(title, VINTED_TITLE_MAX, "title", warnings)
            desc = with_footer(desc, VINTED_DESC_MAX, warnings)
        elif r["item"].get("grading"):
            warnings.append("slab: not a Cardmarket single, left out of the sheet")
        elif is_sealed(r):
            warnings.append("slab: sealed product, not a Cardmarket single, left out of the sheet")   # `slab` prefix = UI skips it
        stored = await _stored_vinted(db, sid, copy, r["item"]) if copy else None
        market = price
        queued = await _queued_vinted(db, sid, copy) if copy else None
        if queued:  # confirmed / publishing: what is about to go out wins over everything, incl. the stored listing
            stored = {k: queued[k] for k in ("title", "description", "condition", "parcel", "price")}
            title, desc, price = queued["title"], queued["description"], queued["price"]
            warnings = [w for w in warnings if not w.startswith("needs price")]
        elif stored:  # an earlier publish: its edited price / text win, the market price stays a suggestion only
            title, desc, price = stored["title"], stored["description"], stored["price"]
            warnings = [w for w in warnings if not w.startswith("needs price")]
        out.append({"item_id": f"{sid}#{copy}" if copy else sid, "stack_id": sid, "copy": copy, "card_id": r["item"]["card_id"], "title": title, "description": desc,
                    "price": price, "market_price": market, "stored": stored, "queued": bool(queued), "currency": "EUR",
                    "sale": copies.normalize(r["item"]) if r["item"].get("sale") else None, "quantity": r["item"]["quantity"], "photos": photos,
                    "slab": bool(r["item"].get("grading")), "sealed": is_sealed(r), "vinted_condition": (stored or {}).get("condition") or VINTED_COND[_kind(r)],
                    "vinted_parcel": (stored or {}).get("parcel") or VINTED_PARCEL[_kind(r)],
                    "vinted_url": next((l.get("url") for l in copies.listings_of(r["item"], copy or 1)
                                        if l.get("platform") == "vinted" and l.get("url")), None),
                    "warnings": warnings})
    return {"platform": platform, "strategy": strategy, "pct": pct, "items": out, "missing": missing}


def cardmarket_csv(pack: dict, rows_by_id: dict[str, dict]) -> str:
    """Stock sheet for the pack's raw stacks. Prices in euros with 2 decimals (empty when unknown)."""
    buf = io.StringIO()
    w = csv.DictWriter(buf, CM_COLUMNS, extrasaction="ignore")
    w.writeheader()
    for p in pack["items"]:
        r = rows_by_id[p["item_id"]]
        it, c = r["item"], r["card"] or {}
        if it.get("grading") or is_sealed(r):
            continue
        by_cond: dict = {}
        for cond in copies.conditions(it).values():      # copies with different conditions are different stock lines
            by_cond[cond] = by_cond.get(cond, 0) + 1
        for cond, qty in by_cond.items():
            w.writerow({"name": c.get("name"), "set": (c.get("set") or {}).get("name"), "number": c.get("number"),
                        "language": LANG.get(it.get("language", "en")), "condition": CM_COND.get(cond),
                        "quantity": qty, "price": f"{p['price'] / 100:.2f}" if p["price"] is not None else "",
                        "comment": p["description"].splitlines()[1] if len(p["description"].splitlines()) > 1 else ""})
    return buf.getvalue()


async def cardmarket_sheet(db, ids: list[str], strategy: str, pct: int) -> str:
    pack = await build_pack(db, ids, "cardmarket", strategy, pct)
    items = await db.collection_items.find({"_id": {"$in": [ObjectId(i) for i in ids if ObjectId.is_valid(i)]}}).to_list(None)
    rows = {str(r["item"]["_id"]): r for r in await svc.valuate_items(db, items)}
    return cardmarket_csv(pack, rows)


async def photos_zip(db, stack_id: str, copy: int | None = None) -> bytes | None:
    """Photos of one stack (or one copy of it) in listing order (cover first) as 01.jpg, 02.jpg ...; None when it has none."""
    ids = await _photo_ids(db, stack_id, copy)
    if not ids:
        return None
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:  # JPEGs are already compressed
        for n, pid in enumerate(ids, 1):
            z.writestr(f"{n:02d}.jpg", await photos_svc.image(db, pid))
    return buf.getvalue()
