"""Scan sessions: a phone scanning session, adds made from it, and undo (split out of scan.py, Step 24G)."""
import logging
from datetime import timedelta, timezone

from bson import ObjectId

from app.core.time import utcnow
from app.db.models import CollectionIn, DeckCardIn
from app.game import current, gf, stamp
from app.services.collection import collection as collection_svc
from app.services.collection import copies, placement, reservation
from app.services.collection import origins as og
from app.services.decks import deck_cards as deck_svc
from app.services.pricing import valuation_cache

log = logging.getLogger(__name__)


SESSION_IDLE_MIN = 30  # an open session with no activity for this long is treated as closed
UNDO_WINDOW_MIN = 10


class ScanError(Exception):
    """Business-rule failure; `status` is the HTTP code the router answers with."""
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status = status


def _session_out(s: dict | None) -> dict | None:
    return None if not s else {"id": str(s["_id"]), "created_at": s["created_at"].isoformat(),
                                "mode": s.get("mode", "raw")}  # docs from before the mode existed are raw


async def start_session(db, mode: str = "raw") -> dict:
    """Laptop opens a session in raw or slab mode (the phone follows); any older open one is closed (one at a time)."""
    now = utcnow()
    await db.scan_sessions.update_many(gf(status="open"), {"$set": {"status": "closed", "closed_at": now}})
    res = await db.scan_sessions.insert_one(stamp({"status": "open", "mode": mode, "created_at": now, "last_activity": now}))
    return _session_out({"_id": res.inserted_id, "created_at": now, "mode": mode})


async def current_session(db) -> dict | None:
    """The open, not idle-expired session (what the phone polls), or None."""
    cutoff = utcnow() - timedelta(minutes=SESSION_IDLE_MIN)
    s = await db.scan_sessions.find_one(gf(status="open", last_activity={"$gte": cutoff}), sort=[("_id", -1)])
    return _session_out(s)


async def close_session(db, session_id: str) -> bool:
    try:
        oid = ObjectId(session_id)
    except Exception:
        return False
    r = await db.scan_sessions.update_one({"_id": oid, "status": "open"},
                                          {"$set": {"status": "closed", "closed_at": utcnow()}})
    return bool(r.matched_count)


async def add_scanned(db, body: CollectionIn, session_id: str | None = None) -> dict:
    """Add through the normal stack merge, then log it for the laptop's "added: ..." toast."""
    key = collection_svc.stack_key(body)
    before = await db.collection_items.find_one({"stack_key": key}, {"acquired": 1})
    if body.grading and body.grading.company == "OTHER" and not body.grading.grader_name:
        raise ScanError(422, "type the grader's name for an Other slab")
    stack = await collection_svc.add(db, body)
    added = 0 if stack.get("duplicate") else body.quantity
    card = await db.cards.find_one({"_id": body.card_id}, {"name": 1, "set.name": 1, "number": 1})
    label = f"{card['name']}, {(card.get('set') or {}).get('name', '?')}"
    if body.grading:
        g = body.grading
        label += f" ({(g.grader_name or 'Other') if g.company == 'OTHER' else g.company} {g.grade:g})"
    now = utcnow()
    ev = {"game": current(), "at": now, "kind": "add", "card_id": body.card_id, "label": label, "stack_id": stack["id"],
          "quantity_added": added, "quantity_after": stack["quantity"],
          "type_conflict": bool(stack.get("type_conflict")), "condition": body.condition,
          "grading": body.grading.model_dump() if body.grading else None, "language": body.language,
          "session_id": session_id, "existed": before is not None,
          "prev_acquired": before.get("acquired") if before else None, "place_id": body.place_id if added else None}
    res = await db.scan_events.insert_one(ev)
    if session_id:
        try:
            await db.scan_sessions.update_one({"_id": ObjectId(session_id), "status": "open"}, {"$set": {"last_activity": now}})
        except Exception:
            pass
    return {"stack": stack, "event": _event_out({**ev, "_id": res.inserted_id}), "label": label}


async def add_deck_scanned(db, body: DeckCardIn, session_id: str | None = None) -> dict:
    """Add copies to the Deck cards inventory (never the collection), logged like a normal scanned add."""
    stack = await deck_svc.add(db, body)
    card = await db.cards.find_one({"_id": body.card_id}, {"name": 1, "set.name": 1})
    label = f"{card['name']}, {(card.get('set') or {}).get('name', '?')} (deck cards)"
    now = utcnow()
    ev = {"game": current(), "at": now, "kind": "add", "inventory": "deck", "card_id": body.card_id, "label": label, "stack_id": stack["id"],
          "quantity_added": body.quantity, "quantity_after": stack["quantity"], "type_conflict": False,
          "condition": None, "grading": None, "language": body.language, "session_id": session_id, "existed": False,
          "prev_acquired": None, "place_id": body.place_id}
    res = await db.scan_events.insert_one(ev)
    if session_id:
        try:
            await db.scan_sessions.update_one({"_id": ObjectId(session_id), "status": "open"}, {"$set": {"last_activity": now}})
        except Exception:
            pass
    return {"stack": stack, "event": _event_out({**ev, "_id": res.inserted_id}), "label": label}


async def undo(db, event_id: str) -> dict:
    """Take back the most recent scanned add (only that one, only within UNDO_WINDOW_MIN). Quantity goes down by
    what the add put in; the stack is deleted when that empties it (a mistaken add, so no exit row)."""
    try:
        oid = ObjectId(event_id)
    except Exception:
        raise ScanError(404, "nothing to undo")
    ev = await db.scan_events.find_one({"_id": oid, "kind": {"$in": ["add", None]}})
    if not ev:
        raise ScanError(404, "nothing to undo")
    if ev.get("quantity_added") == 0:
        raise ScanError(409, "that slab was already in the collection, nothing was added")
    if ev.get("undone"):
        raise ScanError(409, "already undone")
    at = ev["at"] if ev["at"].tzinfo else ev["at"].replace(tzinfo=timezone.utc)
    if utcnow() - at > timedelta(minutes=UNDO_WINDOW_MIN):
        raise ScanError(409, "too late to undo, fix it on the laptop")
    if await db.scan_events.find_one({"_id": {"$gt": oid}, "kind": {"$in": ["add", None]}, "undone": {"$ne": True}}):
        raise ScanError(409, "only the last card can be undone")
    deck = ev.get("inventory") == "deck"
    coll = db.deck_cards if deck else db.collection_items
    stack = await coll.find_one({"_id": ObjectId(ev["stack_id"])})
    if not stack or stack["quantity"] < ev["quantity_added"]:
        raise ScanError(409, "that stack changed on the laptop, fix it there")
    left = stack["quantity"] - ev["quantity_added"]
    if not deck and max(left, 0) < await reservation.held(db, ev["stack_id"]):
        raise ScanError(409, "that stack is reserved by a deck, fix it on the laptop")
    try:
        if left <= 0:
            await coll.delete_one({"_id": stack["_id"]})
            await db.photos.delete_many({"stack_id": str(stack["_id"])})
            if not deck:
                await copies.drop(db, str(stack["_id"]), stack["quantity"], set(range(1, stack["quantity"] + 1)))
        else:
            pls = stack.get("placements")
            if ev.get("place_id"):      # the added copies sit in that place: they leave it first
                pls, _ = placement.relocate(stack["quantity"], pls, ev["quantity_added"], None, frm=ev["place_id"])
            fields = {"quantity": left, "updated_at": utcnow(),
                      "placements": placement.trim(stack["quantity"], pls, left)}
            if ev.get("existed") and not deck:
                fields["acquired"] = ev.get("prev_acquired")  # undo the weighted-average cost merge too
            upd: dict = {"$set": fields}
            _, o_set, o_unset = og.after_take(stack, ev["quantity_added"])   # scanned copies carry no origin: untracked leave first
            fields.update(o_set)
            if o_unset:
                upd["$unset"] = dict(o_unset)
            gone = set(range(left + 1, stack["quantity"] + 1))   # the copies just added are the top ones
            if not deck and stack.get("sale"):
                sale_doc = copies.sale_after(stack, gone)
                if sale_doc:
                    fields["sale"] = sale_doc
                else:
                    upd.setdefault("$unset", {})["sale"] = ""
            if not deck:
                cc_set, cc_unset = copies.condition_patch(stack, gone)
                fields.update(cc_set)
                if cc_unset:
                    upd.setdefault("$unset", {}).update(cc_unset)
            await coll.update_one({"_id": stack["_id"]}, upd)
            if not deck:
                await copies.drop(db, str(stack["_id"]), stack["quantity"], gone)   # their photos, listings, queue entries
    finally:
        valuation_cache.bump()
    await db.scan_events.update_one({"_id": oid}, {"$set": {"undone": True}})
    res = await db.scan_events.insert_one({
        "game": ev.get("game") or current(), "at": utcnow(), "kind": "undo", "card_id": ev["card_id"], "label": ev["label"],
        "stack_id": ev["stack_id"], "quantity_added": ev["quantity_added"], "quantity_after": max(left, 0),
        "type_conflict": False, "session_id": ev.get("session_id"), "undoes": event_id})
    return {"label": ev["label"], "quantity": max(left, 0), "deleted": left <= 0, "event_id": str(res.inserted_id)}


def _event_out(e: dict) -> dict:
    return {"id": str(e["_id"]), "at": e["at"].isoformat(), "kind": e.get("kind") or "add", "card_id": e["card_id"],
            "label": e["label"], "quantity_added": e["quantity_added"], "quantity_after": e["quantity_after"],
            "type_conflict": e.get("type_conflict", False), "condition": e.get("condition"),
            "grading": e.get("grading"), "language": e.get("language"), "session_id": e.get("session_id"),
            "undoes": e.get("undoes")}


async def events_after(db, after: str | None, session_id: str | None = None) -> dict:
    """Events newer than `after`. Without it only the cursor is returned, so a fresh page shows no history."""
    if after is None:
        last = await db.scan_events.find_one(gf(), sort=[("_id", -1)])
        return {"events": [], "latest": str(last["_id"]) if last else None}
    try:
        q: dict = gf(_id={"$gt": ObjectId(after)})
        if session_id:
            q["session_id"] = session_id
        cur = db.scan_events.find(q).sort("_id", 1).limit(50)
    except Exception:
        return {"events": [], "latest": None}
    evs = [_event_out(e) async for e in cur]
    return {"events": evs, "latest": evs[-1]["id"] if evs else after}
