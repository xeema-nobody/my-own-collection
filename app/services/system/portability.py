"""Collection export / import (JSON lossless, CSV for spreadsheets). Import upserts on `stack_key`."""
import csv
import io
import json
from datetime import datetime

from pydantic import ValidationError

from app.core.time import utcnow
from app.db.models import CollectionIn
from app.services.collection import acquisition
from app.services.collection import copies as copies_svc
from app.services.collection.collection import stack_key
from app.services.pricing import valuation_cache
from app.services.scan import slab

FORMAT, VERSION = "moc-collection", 1
MAX_ROWS = 20000
# `name`, `set`, `number` are for humans reading the sheet; import ignores them.
CSV_COLUMNS = ["card_id", "name", "set", "number", "variant", "language", "condition",
               "grade_company", "grade", "cert_number", "quantity", "acquired_type", "acquired_price",
               "acquired_currency", "acquired_date", "acquired_source", "notes", "tags", "ownership"]


def _item_row(d: dict) -> dict:
    """Stored item -> CollectionIn-shaped dict (no ids, no stack_key)."""
    row = {k: d.get(k) for k in ("card_id", "variant", "language", "condition", "grading",
                                 "quantity", "acquired", "notes")}
    row["ownership"] = "own" if d.get("ownership") == "own" else "selling"
    row["tags"] = d.get("tags") or []
    if d.get("copy_conditions"):          # CSV splits the stack per condition; import ignores the key (stacks are per condition)
        row["copy_conditions"] = d["copy_conditions"]
    if d.get("origins"):                  # Step 23: JSON keeps the link to openings / bundles; import ignores it (like copy_conditions)
        row["origins"] = d["origins"]
    row["created_at"] = d["created_at"].isoformat() if d.get("created_at") else None
    return row


async def export_items(db) -> list[dict]:
    from app.services.collection.collection import in_game
    return [_item_row(d) for d in await in_game(db, [d async for d in db.collection_items.find().sort("created_at", 1)])]


def to_json(items: list[dict]) -> str:
    return json.dumps({"format": FORMAT, "version": VERSION,
                       "exported_at": utcnow().isoformat(), "items": items},
                      ensure_ascii=False, indent=1)


def _per_condition(items: list[dict]):
    """(item, condition, copies): one entry per condition of a stack, so per-copy conditions survive a CSV round trip as
    separate stacks (same key rule as the Cardmarket sheet). A stack without overrides stays one row."""
    for i in items:
        if not i.get("copy_conditions"):
            yield i, i["condition"], i["quantity"]
            continue
        counts: dict[str | None, int] = {}
        for cond in copies_svc.conditions({"quantity": i["quantity"], "condition": i["condition"],
                                           "copy_conditions": i["copy_conditions"]}).values():
            counts[cond] = counts.get(cond, 0) + 1
        for cond, n in counts.items():
            yield i, cond, n


async def to_csv(db, items: list[dict]) -> str:
    ids = list({i["card_id"] for i in items})
    cards = {c["_id"]: c async for c in db.cards.find({"_id": {"$in": ids}},
                                                        {"name": 1, "set.name": 1, "number": 1})}
    out = io.StringIO()
    w = csv.DictWriter(out, CSV_COLUMNS, lineterminator="\n")
    w.writeheader()
    for i, cond, qty in _per_condition(items):
        c, g, a = cards.get(i["card_id"], {}), i["grading"] or {}, i["acquired"] or {}
        w.writerow({
            "card_id": i["card_id"], "name": c.get("name"), "set": (c.get("set") or {}).get("name"),
            "number": c.get("number"), "variant": i["variant"], "language": i["language"],
            "condition": cond, "grade_company": g.get("company"), "grade": g.get("grade"),
            "cert_number": g.get("cert_number"), "quantity": qty,
            "acquired_type": a.get("type"), "acquired_price": a.get("price"), "acquired_currency": a.get("currency"),
            "acquired_date": a.get("date"), "acquired_source": a.get("source"),
            "notes": i["notes"], "tags": ";".join(i["tags"]), "ownership": i.get("ownership") or "selling"})
    return out.getvalue()


def _csv_row(r: dict) -> dict:
    v = {k: (val.strip() if isinstance(val, str) else val) or None for k, val in r.items()}
    row = {"card_id": v.get("card_id"), "variant": v.get("variant"),
           "language": v.get("language") or "en", "condition": v.get("condition"),
           "quantity": v.get("quantity") or 1, "notes": r.get("notes") or None,
           "ownership": v.get("ownership") or "selling",
           "tags": [t.strip() for t in (v.get("tags") or "").split(";") if t.strip()]}
    if v.get("grade_company") or v.get("grade"):
        row["grading"] = {"company": v.get("grade_company"), "grade": v.get("grade"),
                          "cert_number": v.get("cert_number")}
    if any(v.get(k) for k in ("acquired_type", "acquired_price", "acquired_date", "acquired_source")):
        a = {"type": v.get("acquired_type"), "price": v.get("acquired_price"), "date": v.get("acquired_date"),
             "source": v.get("acquired_source")}
        if v.get("acquired_currency"):
            a["currency"] = v["acquired_currency"]
        row["acquired"] = a
    return row


def parse(raw: bytes, fmt: str) -> list[dict]:
    """Bytes -> list of row dicts. Raises ValueError on a malformed file."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as e:
        raise ValueError("file is not UTF-8") from e
    if fmt == "csv":
        rows = [_csv_row(r) for r in csv.DictReader(io.StringIO(text))]
    else:
        try:
            doc = json.loads(text)
        except json.JSONDecodeError as e:
            raise ValueError(f"invalid JSON: {e}") from e
        if not isinstance(doc, dict) or doc.get("format") != FORMAT:
            raise ValueError("not a moc-collection export")
        if doc.get("version") != VERSION:
            raise ValueError(f"unsupported export version {doc.get('version')}")
        rows = doc.get("items")
        if not isinstance(rows, list):
            raise ValueError("`items` must be a list")
    if len(rows) > MAX_ROWS:
        raise ValueError(f"too many rows (max {MAX_ROWS})")
    return rows


async def import_items(db, rows: list[dict], mode: str = "set") -> dict:
    """`set`: quantity is overwritten, so re-importing a file is a no-op. `add`: quantity is added."""
    res = {"created": 0, "updated": 0, "errors": []}
    now = utcnow()
    known = {c["_id"] async for c in db.cards.find(
        {"_id": {"$in": list({r["card_id"] for r in rows if isinstance(r, dict)
                              and isinstance(r.get("card_id"), str)})}}, {"_id": 1})}
    for n, r in enumerate(rows, 1):
        try:
            if not isinstance(r, dict):
                raise ValueError("row is not an object")
            created = r.get("created_at")
            item = CollectionIn.model_validate({k: v for k, v in r.items() if k != "created_at"})
            if item.card_id not in known:
                raise ValueError(f"card not found: {item.card_id}")
            if created is not None and not isinstance(created, str):
                raise ValueError("created_at must be an ISO date string")
            created = datetime.fromisoformat(created) if created else now
        except (ValidationError, ValueError) as e:
            msg = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()) \
                if isinstance(e, ValidationError) else str(e)
            res["errors"].append({"row": n, "error": msg})
            continue
        key = stack_key(item)
        doc = item.model_dump(mode="json", exclude={"quantity", "place_id"})
        if doc.get("grading"):
            doc["grading"] = await slab.enrich_grading(db, doc["grading"])
        existing = await db.collection_items.find_one({"stack_key": key}, {"acquired": 1})
        if mode == "set" and existing is not None and doc.get("acquired") is not None \
                and "type" not in (r.get("acquired") or {}):
            # file from before acquisition types: keep the type already set here
            doc["acquired"]["type"] = (acquisition.norm(existing.get("acquired")) or {}).get("type")
        edit = ("acquired", "notes", "tags")  # mutable fields: a `set` import restores them too
        on_insert = {k: v for k, v in doc.items() if mode == "set" and k not in edit or mode == "add"}
        upd = {"$setOnInsert": {**on_insert, "stack_key": key, "created_at": created},
               "$set": {"updated_at": now}}
        if mode == "add":
            upd["$inc"] = {"quantity": item.quantity}
        else:
            upd["$set"].update({"quantity": item.quantity, **{k: doc[k] for k in edit}})
        out = await db.collection_items.update_one({"stack_key": key}, upd, upsert=True)
        if mode == "set" and existing is not None:
            before, after = acquisition.norm(existing.get("acquired")), acquisition.norm(doc["acquired"])
            if before != after:
                await acquisition.log_edit(db, {**existing, "stack_key": key, "card_id": item.card_id},
                                           "import", before, after)
        res["created" if out.upserted_id else "updated"] += 1
    valuation_cache.bump()
    return res
