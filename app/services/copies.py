"""Per-copy state of a collection stack (docs/decisions.md "Per-copy Vinted publications").

A stack has `quantity` copies numbered 1..quantity. Per copy we keep: photos (`photos.copy`), sale status + listings
(`sale.copies`, `sale.listings[].copy`) and Vinted queue entries (`publish_queue.item_id` = `<stack>#<copy>`).
A missing copy number always means copy 1 (old data, no migration). The stack-level `sale.status` stays stored and is
derived from the copies (strongest wins), so every existing filter / preset / report query keeps working.

Pure helpers first (no database), then `drop`, which keeps photos and queue entries consistent when copies leave."""
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.config import settings
from app.services import photos as photos_svc

STRENGTH = ("listed", "reserved", "ready", "withdrawn")   # strongest first; "none" when nothing is set
ACTIVE = ("confirmed", "publishing")


def combine(statuses) -> str:
    """Stack status from its copies' statuses: listed > reserved > ready > withdrawn > none."""
    have = set(statuses)
    return next((s for s in STRENGTH if s in have), "none")


def copy_of(listing: dict) -> int:
    return listing.get("copy") or 1


def copy_statuses(item: dict) -> dict[int, str]:
    """{copy: status} for 1..quantity. Old data (no `sale.copies`): copy 1 takes the stack status; the other copies take
    it too unless it is `listed`, because an old listing reads as copy 1's."""
    qty = item.get("quantity") or 1
    sale = item.get("sale") or {}
    if "copies" in sale:
        stored = sale["copies"] or {}
        return {c: stored.get(str(c)) or "none" for c in range(1, qty + 1)}
    st = sale.get("status") or "none"
    return {c: (st if c == 1 or st != "listed" else "none") for c in range(1, qty + 1)}


def listings_all(item: dict) -> list[dict]:
    """Stored listings with `copy` filled in (default 1); listings of copies beyond the quantity are ignored."""
    qty = item.get("quantity") or 1
    return [{**l, "copy": copy_of(l)} for l in (item.get("sale") or {}).get("listings") or [] if copy_of(l) <= qty]


def listings_of(item: dict, copy: int) -> list[dict]:
    return [l for l in listings_all(item) if l["copy"] == copy]


def build(statuses: dict[int, str], listings: list[dict], now: datetime | None = None) -> dict | None:
    """The `sale` document for these copy statuses, or None when no copy is for sale."""
    active = {str(c): s for c, s in sorted(statuses.items()) if s and s != "none"}
    if not active:
        return None
    return {"status": combine(active.values()), "copies": active, "listings": listings,
            "updated_at": now or datetime.now(timezone.utc)}


def normalize(item: dict) -> dict:
    """What the API returns as `sale`: stack status, a status for every copy (also for old data) and listings with `copy`."""
    sale = item.get("sale")
    if not sale:
        return {"status": "none", "listings": []}      # every copy "none"; the client treats a missing `copies` that way
    return {"status": sale.get("status") or "none",
            "copies": {str(c): s for c, s in copy_statuses(item).items()},
            "listings": listings_all(item), "updated_at": sale.get("updated_at")}


def renumber_map(old_qty: int, removed: set[int]) -> dict[int, int]:
    """Surviving copy -> its new number (copies above a removed one move down)."""
    return {old: new for new, old in enumerate((c for c in range(1, old_qty + 1) if c not in removed), 1)}


def sale_after(item: dict, removed: set[int]) -> dict | None:
    """`sale` of the stack once `removed` copies left: their status and listings go, the rest is renumbered."""
    mapping = renumber_map(item["quantity"], removed)
    old = copy_statuses(item)
    statuses = {new: old[c] for c, new in mapping.items()}
    listings = [{**l, "copy": mapping[l["copy"]]} for l in listings_all(item) if l["copy"] in mapping]
    return build(statuses, listings)


def item_ids(stack_id: str, copy: int) -> list[str]:
    """Queue `item_id` forms of one copy: canonical `<stack>#<copy>`; copy 1 also matches the old bare stack id."""
    return [stack_id, f"{stack_id}#1"] if copy == 1 else [f"{stack_id}#{copy}"]


def stack_filter(stack_id: str) -> dict:
    """Mongo filter matching the queue entries of every copy of a stack."""
    return {"item_id": {"$regex": f"^{re.escape(stack_id)}(#[0-9]+)?$"}}


def parse(item_id: str) -> tuple[str, int | None]:
    """`<stack>#<copy>` -> (stack, copy); a bare stack id -> (stack, 1); `listing:` / `mystery:` ids -> (id, None)."""
    if ":" in item_id:
        return item_id, None
    stack, _, c = item_id.partition("#")
    if not c:
        return stack, 1
    return stack, int(c) if c.isdigit() and int(c) >= 1 else 0


def stack_of(item_id: str) -> str:
    return item_id.split("#")[0]


async def drop(db, stack_id: str, old_qty: int, removed: set[int]) -> None:
    """Copies `removed` (numbers before the change; old quantity `old_qty`) have left the stack: delete their photos,
    cancel / retire their queue entries and renumber the survivors' photos and queue entries. Idempotent per call only
    (the stack document is updated by the caller first, then this; there are no transactions)."""
    if not removed:
        return
    now = datetime.now(timezone.utc)
    await photos_svc.remove_copies(db, stack_id, sorted(removed))
    for c in sorted(removed):
        ids = {"$in": item_ids(stack_id, c)}
        async for e in db.publish_queue.find({"item_id": ids, "state": {"$in": list(ACTIVE)}}, {"_id": 1}):
            shutil.rmtree(Path(settings.publish_dir) / str(e["_id"]), ignore_errors=True)
        await db.publish_queue.update_many({"item_id": ids, "state": {"$in": list(ACTIVE)}}, {"$set": {"state": "cancelled", "updated_at": now}})
        await db.publish_queue.update_many({"item_id": ids, "state": {"$in": ["published", "failed"]}}, {"$set": {"state": "removed", "updated_at": now}})
    for old, new in renumber_map(old_qty, removed).items():
        if old != new:    # ascending: a copy only ever moves into a slot that is already free
            item = f"{stack_id}#{new}"
            await db.publish_queue.update_many(
                {"item_id": {"$in": item_ids(stack_id, old)}, "state": {"$nin": ["removed", "cancelled"]}},
                {"$set": {"item_id": item, "payload.item_id": item, "copy": new, "updated_at": now}})
