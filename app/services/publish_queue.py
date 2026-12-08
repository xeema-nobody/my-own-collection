"""Assisted Vinted publish queue (roadmap 6e). The user confirms each item in the app; confirmed items wait in
`publish_queue` until a Claude session with Chrome claims one, fills Vinted's form, uploads and reports back.
The backend never drives the browser. One active (confirmed / publishing) entry per stack. Money is integer cents."""
import asyncio
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from bson import ObjectId

from app.game import current, gf
from app.config import BRANDS, settings
from app.db.models import PublishConfirmIn, PublishResultIn, StackSaleIn
from app.services import ownership as own
from app.services import copies, photos as photos_svc, sale, valuation_cache

ACTIVE = ("confirmed", "publishing")
MODES = ("create", "update", "republish")
STATES = ("confirmed", "publishing", "published", "failed", "cancelled", "removed")
VINTED_MAX_PHOTOS = 20
VINTED_BASE = "https://www.vinted.nl"
VINTED_ITEM_URL = re.compile(r"^https://www\.vinted\.nl/items/\d+([-/?#]\S*)?$")


class QueueError(Exception):
    def __init__(self, status: int, msg: str):
        super().__init__(msg)
        self.status = status


def _oid(v: str) -> ObjectId:
    try:
        return ObjectId(v)
    except Exception:
        raise QueueError(404, "queue item not found")


def _view(d: dict) -> dict:
    out = {**d, "id": str(d.pop("_id"))} if "_id" in d else dict(d)
    out.pop("_id", None)
    stack, copy = copies.parse(out.get("item_id") or "")
    out["stack_id"] = stack if copy else None      # collection copies only; listing / mystery entries have no copy
    out["copy"] = copy or None
    return out


def _dir(qid: str) -> Path:
    return Path(settings.publish_dir) / qid


def _clean(qid: str) -> None:
    shutil.rmtree(_dir(qid), ignore_errors=True)


def vinted_link(item: dict, copy: int = 1) -> str | None:
    """Vinted item url of one copy of the stack (copy 1 by default; listings without `copy` are copy 1's)."""
    for l in copies.listings_of(item, copy):
        if l.get("platform") == "vinted" and l.get("url"):
            return l["url"]
    return None


def _edit_url(link: str) -> str:
    """Vinted item page -> its edit page. https://www.vinted.nl/items/123-name -> .../items/123/edit (id only)."""
    tail = link.rstrip("/").split("/items/")[-1].split("?")[0]
    return f"{link.split('/items/')[0]}/items/{tail.split('-')[0]}/edit" if "/items/" in link else link


def _mode(link: str | None, republish: bool = False) -> str:
    """create without a stored Vinted link; with one: update the item in place, or republish (delete it, publish anew)."""
    return ("republish" if republish else "update") if link else "create"


async def confirm(db, body: PublishConfirmIn) -> dict:
    """Queue the confirmed items. A stack that is already queued (confirmed / publishing) is refused, not duplicated."""
    results = []
    for it in body.items:
        if it.item_id.startswith("mystery:"):
            try:
                r = await confirm_mystery(db, it.item_id[8:], it)
                results.append({"item_id": it.item_id, "ok": True, **r})
            except QueueError as e:
                results.append({"item_id": it.item_id, "ok": False, "error": str(e)})
            continue
        stack_id, copy = copies.parse(it.item_id)
        try:
            oid = ObjectId(stack_id)
        except Exception:
            results.append({"item_id": it.item_id, "ok": False, "error": "stack not found"})
            continue
        stack = await db.collection_items.find_one({"_id": oid})
        if not stack:
            results.append({"item_id": it.item_id, "ok": False, "error": "stack not found"})
            continue
        if not copy or copy > stack["quantity"]:
            results.append({"item_id": it.item_id, "ok": False, "error": f"copy not found: this stack has {stack['quantity']}"})
            continue
        item_id = f"{stack_id}#{copy}"             # canonical id: one queue entry per copy
        if own.is_own(stack):
            results.append({"item_id": it.item_id, "ok": False, "error": "an own card cannot be published: move it to Selling first"})
            continue
        if ((await db.cards.find_one({"_id": stack["card_id"]}, {"kind": 1})) or {}).get("kind") == "other":
            results.append({"item_id": it.item_id, "ok": False, "error": "other items cannot be published yet"})
            continue
        if await db.publish_queue.find_one({"item_id": {"$in": copies.item_ids(stack_id, copy)}, "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
            results.append({"item_id": item_id, "ok": False, "error": "already in the queue"})
            continue
        n_photos = await db.photos.count_documents(photos_svc._copy_filter(stack_id, copy))
        if n_photos == 0:
            results.append({"item_id": item_id, "ok": False, "error": "no photos: add at least one"})
            continue
        link = vinted_link(stack, copy)
        sealed = ((await db.cards.find_one({"_id": stack["card_id"]}, {"kind": 1})) or {}).get("kind") == "sealed"
        doc = {"game": current(), "item_id": item_id, "stack_id": stack_id, "copy": copy, "card_id": stack["card_id"], "state": "confirmed", "mode": _mode(link, it.republish),
               "url": link, "payload": {**it.model_dump(exclude={"republish"}), "item_id": item_id, "category": "Sealed trading card products" if sealed else "Single trading cards", "brand": BRANDS.get(current(), BRANDS["pokemon"])},
               "photos": min(n_photos, VINTED_MAX_PHOTOS), "error": None,
               "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc)}
        r = await db.publish_queue.insert_one(doc)
        results.append({"item_id": item_id, "ok": True, "id": str(r.inserted_id), "mode": doc["mode"]})
    return {"queued": sum(r["ok"] for r in results), "failed": sum(not r["ok"] for r in results), "results": results}


async def confirm_listing(db, listing_id: str, republish: bool = False) -> dict:
    """Queue a deck sale listing (Step 8e). Same queue / extension as cards; item_id is `listing:<id>`. Needs a photo."""
    lid = ObjectId(listing_id) if ObjectId.is_valid(listing_id) else None
    l = await db.deck_listings.find_one({"_id": lid}) if lid else None
    if not l:
        raise QueueError(404, "listing not found")
    if l["state"] not in ("draft", "queued"):
        raise QueueError(409, f"listing is {l['state']}")
    item = f"listing:{listing_id}"
    if await db.publish_queue.find_one({"item_id": item, "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
        raise QueueError(409, "already in the queue")
    n = await db.photos.count_documents({"stack_id": item})
    if n == 0:
        raise QueueError(422, "no photos: add at least one")
    if not l.get("price"):
        raise QueueError(422, "set a price first")
    link = l.get("url")
    now = datetime.now(timezone.utc)
    payload = {"item_id": item, "title": l["title"], "description": l["description"], "price": l["price"], "currency": l.get("currency", "EUR"),
               "condition": l.get("condition", "Good"), "parcel": l.get("parcel", "medium"), "category": l.get("category") or "Card decks", "brand": BRANDS.get(current(), BRANDS["pokemon"])}
    doc = {"game": current(), "item_id": item, "card_id": None, "state": "confirmed", "mode": _mode(link, republish), "url": link, "payload": payload,
           "photos": min(n, VINTED_MAX_PHOTOS), "error": None, "created_at": now, "updated_at": now}
    r = await db.publish_queue.insert_one(doc)
    await db.deck_listings.update_one({"_id": lid}, {"$set": {"state": "queued", "updated_at": now}})
    return {"id": str(r.inserted_id), "mode": doc["mode"]}


async def confirm_mystery(db, product_id: str, row=None, republish: bool = False) -> dict:
    """Queue a mystery product (Step 10E). item_id `mystery:<id>`; text / price come from the user's confirmed row when
    given, else from the product. Same queue and extension as cards and deck listings. Needs a photo."""
    pid = ObjectId(product_id) if ObjectId.is_valid(product_id) else None
    p = await db.mystery_products.find_one(gf(_id=pid)) if pid else None
    if not p:
        raise QueueError(404, "mystery product not found")
    if p["state"] not in ("active", "queued", "listed"):
        raise QueueError(409, f"product is {p['state']}")
    if not p["items"]:
        raise QueueError(422, "the product has no items")
    item = f"mystery:{product_id}"
    if await db.publish_queue.find_one({"item_id": item, "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
        raise QueueError(409, "already in the queue")
    n = await db.photos.count_documents({"stack_id": item})
    if n == 0:
        raise QueueError(422, "no photos: add at least one")
    g = row.model_dump() if row is not None else {}
    republish = republish or bool(g.get("republish"))
    price = g.get("price") or p["price"]
    link = p.get("url")
    now = datetime.now(timezone.utc)
    payload = {"item_id": item, "title": g.get("title") or p["title"], "description": g.get("description") or p["description"], "price": price,
               "currency": p.get("currency", "EUR"), "condition": g.get("condition") or p.get("condition", "Good"),
               "parcel": g.get("parcel") or p.get("parcel", "medium"), "category": p.get("category") or "Trading card lots", "brand": BRANDS.get(current(), BRANDS["pokemon"])}
    doc = {"game": current(), "item_id": item, "card_id": None, "state": "confirmed", "mode": _mode(link, republish), "url": link, "payload": payload,
           "photos": min(n, VINTED_MAX_PHOTOS), "error": None, "created_at": now, "updated_at": now}
    r = await db.publish_queue.insert_one(doc)
    await db.mystery_products.update_one({"_id": pid}, {"$set": {"state": "queued", "updated_at": now}})
    return {"id": str(r.inserted_id), "mode": doc["mode"]}


async def list_queue(db, states: list[str] | None = None, limit: int = 200, item_id: str | None = None) -> list[dict]:
    q: dict = gf(**({"state": {"$in": states}} if states else {}))
    if item_id:     # `<stack>#<copy>` = that copy; a bare stack id = every copy of it (old single-copy callers)
        if ":" in item_id:
            q["item_id"] = item_id
        elif "#" in item_id:
            stack, copy = copies.parse(item_id)
            q["item_id"] = {"$in": copies.item_ids(stack, copy or 0)}
        else:
            q.update(copies.stack_filter(item_id))
    return [_view(d) async for d in db.publish_queue.find(q).sort("created_at", 1).limit(limit)]


async def _write_photos(db, qid: str, item_id: str, limit: int) -> list[str]:
    """Photos of the item (one copy of a stack, or a listing / mystery product), cover first, as 01.jpg ... in the temp
    folder; returns paths relative to the repo root."""
    stack, copy = copies.parse(item_id)
    ps = await photos_svc.list_for_copy(db, stack, copy) if copy else await photos_svc.list_for_stack(db, item_id)
    ps.sort(key=lambda p: (not p["cover"], p["order"]))
    folder = _dir(qid)
    await asyncio.to_thread(shutil.rmtree, folder, True)
    await asyncio.to_thread(folder.mkdir, 0o755, True, True)
    names = []
    for n, p in enumerate(ps[:limit], 1):
        data = await photos_svc.image(db, p["id"])
        name = f"{n:02d}.jpg"
        await asyncio.to_thread((folder / name).write_bytes, data)
        names.append(f"publish_tmp/{qid}/{name}")
    return names


async def claim_next(db) -> dict | None:
    """Oldest confirmed item -> publishing (atomic), photos written to the temp folder. None when the queue is empty.
    Refuses to hand out a second item while one is still publishing: the session works one at a time."""
    if await db.publish_queue.find_one({"state": "publishing"}, {"_id": 1}):
        raise QueueError(409, "an item is still publishing: report it (or release it) first")
    d = await db.publish_queue.find_one_and_update(
        gf(state="confirmed"), {"$set": {"state": "publishing", "updated_at": datetime.now(timezone.utc)}},
        sort=[("created_at", 1)], return_document=True)
    if not d:
        return None
    qid = str(d["_id"])
    try:
        files = await _write_photos(db, qid, d["item_id"], VINTED_MAX_PHOTOS)
        if not files:
            raise QueueError(409, "stack has no photos any more")
    except Exception:
        await db.publish_queue.update_one({"_id": d["_id"]}, {"$set": {"state": "confirmed"}})
        raise
    # the stored link may have been added after confirming: use the current one
    if d["item_id"].startswith("listing:"):
        l = await db.deck_listings.find_one({"_id": ObjectId(d["item_id"][8:])}, {"url": 1})
        link = (l or {}).get("url") or d.get("url")
    elif d["item_id"].startswith("mystery:"):
        m = await db.mystery_products.find_one({"_id": ObjectId(d["item_id"][8:])}, {"url": 1})
        link = (m or {}).get("url") or d.get("url")
    else:
        stack_id, copy = copies.parse(d["item_id"])
        stack = await db.collection_items.find_one({"_id": ObjectId(stack_id)}, {"sale": 1, "quantity": 1})
        link = vinted_link(stack or {}, copy or 1) or d.get("url")
    mode = "republish" if link and d.get("mode") == "republish" else _mode(link)   # republish survives until /deleted drops the link
    out = _view(d)
    out.update(files=files, photo_urls=[f"/api/publish/queue/{qid}/photo/{n}" for n in range(1, len(files) + 1)], url=link, mode=mode,
               open_url=(link if mode == "republish" else _edit_url(link)) if link else f"{VINTED_BASE}/items/new")
    return out


async def photo_path(db, qid: str, n: int) -> Path:
    """Photo n (1-based) of the item being published, for the browser extension. Only while state=publishing."""
    d = await db.publish_queue.find_one({"_id": _oid(qid), "state": "publishing"}, {"_id": 1})
    p = _dir(qid) / f"{n:02d}.jpg"
    if not d or not 1 <= n <= VINTED_MAX_PHOTOS or not p.is_file():
        raise QueueError(404, "photo not found")
    return p


async def release(db, qid: str) -> dict:
    """Give a claimed item back (publishing -> confirmed), e.g. the session stopped on a CAPTCHA."""
    r = await db.publish_queue.find_one_and_update(
        {"_id": _oid(qid), "state": "publishing"}, {"$set": {"state": "confirmed", "updated_at": datetime.now(timezone.utc)}},
        return_document=True)
    if not r:
        raise QueueError(409, "item is not publishing")
    _clean(qid)
    return _view(r)


async def cancel(db, qid: str) -> dict:
    r = await db.publish_queue.find_one_and_update(
        {"_id": _oid(qid), "state": {"$in": list(ACTIVE)}}, {"$set": {"state": "cancelled", "updated_at": datetime.now(timezone.utc)}},
        return_document=True)
    if not r:
        raise QueueError(409, "only confirmed or publishing items can be cancelled")
    _clean(qid)
    if r["item_id"].startswith("listing:"):
        await db.deck_listings.update_one({"_id": ObjectId(r["item_id"][8:]), "state": "queued"}, {"$set": {"state": "draft"}})
    elif r["item_id"].startswith("mystery:"):
        await _mystery_back(db, r["item_id"])
    return _view(r)


async def report(db, qid: str, body: PublishResultIn) -> dict:
    """The session's result. Published + url saves the stack's Vinted listing (Listed) and keeps its other listings."""
    d = await db.publish_queue.find_one({"_id": _oid(qid)})
    if not d:
        raise QueueError(404, "queue item not found")
    repair = d["state"] == "failed" and body.state == "published"     # the listing is live although the run marked it failed
    if d["state"] != "publishing" and not repair:
        raise QueueError(409, f"item is {d['state']}, not publishing")
    if body.state == "published":
        url = body.url if repair else (body.url or d.get("url"))
        if not url:
            raise QueueError(422, "published needs the item url")
        if repair and not VINTED_ITEM_URL.match(url):
            raise QueueError(422, "url must be a https://www.vinted.nl/items/<id> link")
        if d["item_id"].startswith("listing:"):
            await db.deck_listings.update_one({"_id": ObjectId(d["item_id"][8:])}, {"$set": {
                "state": "listed", "url": url, "updated_at": datetime.now(timezone.utc)}})
            stack = None
        elif d["item_id"].startswith("mystery:"):
            await db.mystery_products.update_one({"_id": ObjectId(d["item_id"][8:])}, {"$set": {
                "state": "listed", "url": url, "price": d["payload"]["price"], "updated_at": datetime.now(timezone.utc)}})
            stack = None
        else:
            stack_id, copy = copies.parse(d["item_id"])
            stack = await db.collection_items.find_one({"_id": ObjectId(stack_id)})
        if stack:
            p = d["payload"]
            existing = copies.listings_of(stack, copy)      # this copy's listings only: other copies are never touched
            old = next((l for l in existing if l.get("platform") == "vinted"), {})
            keep = [l for l in existing if l.get("platform") != "vinted"]
            keep = [{k: v for k, v in l.items() if k != "asking_base"} for l in keep]
            mine = {"platform": "vinted", "asking_price": p["price"], "currency": p["currency"], "url": url,
                    "listed_at": old.get("listed_at") or datetime.now(timezone.utc).date().isoformat(),
                    "notes": old.get("notes"), "shipping": old.get("shipping")}
            await sale.set_sale(db, stack_id, StackSaleIn(status="listed", listings=[*keep, mine], copy=copy))
            valuation_cache.bump()
        upd = {"state": "published", "url": url, "error": None}
    else:
        upd = {"state": "failed", "error": body.error or "failed"}
        if d["item_id"].startswith("mystery:"):
            await _mystery_back(db, d["item_id"])
    upd["updated_at"] = datetime.now(timezone.utc)
    r = await db.publish_queue.find_one_and_update({"_id": d["_id"]}, {"$set": upd}, return_document=True)
    _clean(qid)
    return _view(r)


async def _mystery_back(db, item_id: str) -> None:
    """A queue entry that did not publish: the product is editable again (listed products stay listed)."""
    pid = ObjectId(item_id[8:])
    p = await db.mystery_products.find_one({"_id": pid}, {"url": 1, "state": 1})
    if p and p["state"] == "queued":
        await db.mystery_products.update_one({"_id": pid}, {"$set": {"state": "listed" if p.get("url") else "active"}})


async def retry(db, qid: str) -> dict:
    r = await db.publish_queue.find_one_and_update(
        {"_id": _oid(qid), "state": "failed"}, {"$set": {"state": "confirmed", "error": None, "updated_at": datetime.now(timezone.utc)}},
        return_document=True)
    if not r:
        raise QueueError(409, "only failed items can be retried")
    if r["item_id"].startswith("mystery:"):
        await db.mystery_products.update_one({"_id": ObjectId(r["item_id"][8:]), "state": {"$in": ["active", "listed"]}}, {"$set": {"state": "queued"}})
    return _view(r)


async def remove_vinted(db, item_id: str) -> dict:
    """Forget one copy's Vinted publication (e.g. withdrawn on Vinted); `item_id` is `<stack>#<copy>` (a bare stack id =
    copy 1). Its published / failed queue entries become `removed` (history kept) and its Vinted listings leave the sale,
    so the next publish is a fresh create. The copy's other-platform listings stay; a `listed` copy left without
    listings becomes unpublished. Other copies are never touched. Nothing is sent to Vinted."""
    stack_id, copy = copies.parse(item_id)
    if not copy:
        raise QueueError(404, "copy not found")
    stack = await db.collection_items.find_one({"_id": _oid(stack_id)})
    if not stack:
        raise QueueError(404, "stack not found")
    if copy > stack["quantity"]:
        raise QueueError(404, "copy not found")
    ids = {"$in": copies.item_ids(stack_id, copy)}
    if await db.publish_queue.find_one({"item_id": ids, "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
        raise QueueError(409, "an item is waiting or publishing: cancel it first")
    removed, dropped = await _drop_vinted(db, stack, stack_id, copy)
    return {"item_id": f"{stack_id}#{copy}", "removed_entries": removed, "dropped_listings": dropped}


async def _drop_vinted(db, stack: dict, stack_id: str, copy: int) -> tuple[int, int]:
    """Shared by remove_vinted and deleted: earlier published / failed entries of the copy -> removed, its Vinted listings
    leave the sale (a `listed` copy left without listings becomes unpublished). Returns (entries, listings)."""
    ids = {"$in": copies.item_ids(stack_id, copy)}
    r = await db.publish_queue.update_many({"item_id": ids, "state": {"$in": ["published", "failed"]}},
                                           {"$set": {"state": "removed", "updated_at": datetime.now(timezone.utc)}})
    listings = copies.listings_of(stack, copy)
    keep = [l for l in listings if l.get("platform") != "vinted"]
    dropped = len(listings) - len(keep)
    if dropped:
        status = copies.copy_statuses(stack)[copy]
        if status == "listed" and not keep:
            status = "none"
        keep = [{k: v for k, v in l.items() if k != "asking_base"} for l in keep]
        await sale.set_sale(db, stack_id, StackSaleIn(status=status, listings=keep, copy=copy))
        valuation_cache.bump()
    return r.modified_count, dropped


async def deleted(db, qid: str) -> dict:
    """The extension deleted the old Vinted item and verified it gone (republish, Step 21). Drops the copy's Vinted
    listing in the app and turns the entry into a plain create (url None, `republished_from` = the old url), so a
    failed / retried entry never tries to delete again. Idempotent for the same entry."""
    d = await db.publish_queue.find_one({"_id": _oid(qid)})
    if not d:
        raise QueueError(404, "queue item not found")
    if d["state"] != "publishing":
        raise QueueError(409, f"item is {d['state']}, not publishing")
    if d["mode"] == "create" and d.get("republished_from"):
        return _view(d)                                           # second call: already dropped
    if d["mode"] != "republish":
        raise QueueError(409, "item is not a republish")
    item_id, old = d["item_id"], d.get("url")
    if item_id.startswith("listing:"):
        l = await db.deck_listings.find_one({"_id": ObjectId(item_id[8:])}, {"url": 1})
        old = (l or {}).get("url") or old
        await db.deck_listings.update_one({"_id": ObjectId(item_id[8:])}, {"$set": {"url": None, "updated_at": datetime.now(timezone.utc)}})
    elif item_id.startswith("mystery:"):
        m = await db.mystery_products.find_one({"_id": ObjectId(item_id[8:])}, {"url": 1})
        old = (m or {}).get("url") or old
        await db.mystery_products.update_one({"_id": ObjectId(item_id[8:])}, {"$set": {"url": None, "updated_at": datetime.now(timezone.utc)}})
    else:
        stack_id, copy = copies.parse(item_id)
        stack = await db.collection_items.find_one({"_id": _oid(stack_id)})
        if stack and copy and copy <= stack["quantity"]:
            old = vinted_link(stack, copy) or old
            await _drop_vinted(db, stack, stack_id, copy)
    r = await db.publish_queue.find_one_and_update(
        {"_id": d["_id"], "state": "publishing"},
        {"$set": {"mode": "create", "url": None, "republished_from": old, "updated_at": datetime.now(timezone.utc)}}, return_document=True)
    return _view(r)
