"""Step 23D (docs/investment-ledger.md H8): link copies that already exist to their opening / bundle. Idempotent, runs
once on boot (marker doc in `migrations`) and is also safe to run again.

- Openings: each `pulls[]` entry puts `origins {opening}` on its stack, capped at what the stack still has room for
  (newest openings first when the cap bites). A stack that already carries that opening is left alone.
- Purchase bundles: a stack with `acquired.bundle_id` of a purchase bundle gets `origins {bundle}` (the member quantity,
  at most the stack quantity). Exit rows of such stacks get the same.
- Old exit rows of pulled cards ("opened: <box>" in `acquired.source`): linked ONLY when exactly one opening has that
  name and the card is among its pulls. Ambiguous names stay unlinked (they show up as "sold without a link").
Rows that already have an `origins` key (written by the new code) are never touched."""
from datetime import datetime, timezone

from app.services import origins as og

MARKER = "origins_v1"


async def migrate(db, force: bool = False) -> dict:
    if not force and await db.migrations.find_one({"_id": MARKER}):
        return {"skipped": True}
    out = {"stacks": 0, "exits": 0}
    ops = [o async for o in db.openings.find({}).sort("created_at", -1)]
    bundles = {str(b["_id"]): b async for b in db.collection_bundles.find({"kind": "purchase"})}

    # --- stacks: openings (newest first) ---
    for o in ops:
        oid = str(o["_id"])
        for p in o.get("pulls") or []:
            st = await db.collection_items.find_one({"_id": _id(p.get("stack_id"))}, {"quantity": 1, "origins": 1})
            if not st or any(x["kind"] == "opening" and x["id"] == oid for x in og.clean(st.get("origins"))):
                continue
            room = og.untracked(st.get("origins"), st["quantity"])
            q = min(int(p.get("quantity") or 0), room)
            if q > 0:
                await db.collection_items.update_one({"_id": st["_id"]}, {"$set": {
                    "origins": og.norm(og.merge(st.get("origins"), og.with_origin("opening", oid, q)), st["quantity"])}})
                out["stacks"] += 1

    # --- stacks: purchase bundles ---
    members = {(bid, m.get("stack_id")): m.get("quantity") for bid, b in bundles.items() for m in b.get("members") or []}
    async for st in db.collection_items.find({"acquired.bundle_id": {"$in": list(bundles)}}, {"quantity": 1, "origins": 1, "acquired": 1}):
        bid = st["acquired"]["bundle_id"]
        if any(x["kind"] == "bundle" and x["id"] == bid for x in og.clean(st.get("origins"))):
            continue
        q = min(members.get((bid, str(st["_id"])), st["quantity"]) or st["quantity"], og.untracked(st.get("origins"), st["quantity"]))
        if q > 0:
            await db.collection_items.update_one({"_id": st["_id"]}, {"$set": {
                "origins": og.norm(og.merge(st.get("origins"), og.with_origin("bundle", bid, q)), st["quantity"])}})
            out["stacks"] += 1

    # --- exit rows ---
    by_name: dict[str, list[dict]] = {}
    for o in ops:
        by_name.setdefault(o["name"], []).append(o)
    async for x in db.collection_exits.find({"origins": {"$exists": False}}):
        a = x.get("acquired") or {}
        link = None
        if a.get("bundle_id") in bundles:
            link = og.with_origin("bundle", a["bundle_id"], x["quantity"])
        elif a.get("type") == "pulled" and str(a.get("source") or "").startswith("opened: ") and x.get("reason") != "opened":
            found = by_name.get(a["source"][len("opened: "):], [])
            if len(found) == 1 and any(p["card_id"] == x["card_id"] for p in found[0].get("pulls") or []):
                link = og.with_origin("opening", found[0]["_id"], x["quantity"])
        await db.collection_exits.update_one({"_id": x["_id"]}, {"$set": {"origins": link or []}})
        out["exits"] += 1 if link else 0
    await db.migrations.update_one({"_id": MARKER}, {"$set": {"at": datetime.now(timezone.utc), **out}}, upsert=True)
    return out


def _id(v):
    from bson import ObjectId
    try:
        return ObjectId(v)
    except Exception:  # noqa: BLE001
        return None
