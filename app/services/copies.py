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

STRENGTH = ("listed",)   # a copy is published (listed) or not; old stored ready / reserved / withdrawn read as "none"
ACTIVE = ("confirmed", "publishing")


def combine(statuses) -> str:
    """Stack status from its copies' statuses: listed when any copy is listed, else none."""
    have = set(statuses)
    return next((s for s in STRENGTH if s in have), "none")


def copy_of(listing: dict) -> int:
    return listing.get("copy") or 1


def copy_statuses(item: dict) -> dict[int, str]:
    """{copy: "listed" | "none"} for 1..quantity. Old data (no `sale.copies`): a stack `listed` reads as copy 1 listed."""
    qty = item.get("quantity") or 1
    sale = item.get("sale") or {}
    if "copies" in sale:
        stored = sale["copies"] or {}
        return {c: "listed" if stored.get(str(c)) == "listed" else "none" for c in range(1, qty + 1)}
    return {c: "listed" if c == 1 and sale.get("status") == "listed" else "none" for c in range(1, qty + 1)}


def listings_all(item: dict) -> list[dict]:
    """Stored listings with `copy` filled in (default 1); listings of copies beyond the quantity are ignored."""
    qty = item.get("quantity") or 1
    return [{**l, "copy": copy_of(l)} for l in (item.get("sale") or {}).get("listings") or [] if copy_of(l) <= qty]


def listings_of(item: dict, copy: int) -> list[dict]:
    return [l for l in listings_all(item) if l["copy"] == copy]


def published_platforms(item: dict) -> dict[int, list[str]]:
    """{copy: sorted platforms of its listings} for the published (listed) copies only."""
    st = copy_statuses(item)
    return {c: sorted({l["platform"] for l in listings_of(item, c)}) for c, s in st.items() if s == "listed"}


def default_copies(item: dict, n: int, platform: str | None = None) -> list[int]:
    """The `n` copies a sale takes when the caller names none: copies published on `platform` first (ascending), then
    copies published elsewhere (ascending), then unpublished copies from the top. Sorted, never more than the stack has."""
    qty = item.get("quantity") or 1
    n = max(0, min(n, qty))
    pub = published_platforms(item)
    first = [c for c in sorted(pub) if platform and platform in pub[c]]
    second = [c for c in sorted(pub) if c not in first]
    rest = [c for c in range(qty, 0, -1) if c not in pub]
    return sorted((first + second + rest)[:n])


def check_copies(wanted: list[int], qty: int) -> str | None:
    """Error text for a list of copy numbers to take out of a stack of `qty` copies, or None."""
    if not wanted:
        return "copies must name at least one copy"
    if len(set(wanted)) != len(wanted):
        return "copies must not repeat a copy number"
    if any(not 1 <= c <= qty for c in wanted):
        return f"copies must be between 1 and {qty}"
    return None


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
    return {"status": "listed" if sale.get("status") == "listed" else "none",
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


def conditions(item: dict) -> dict[int, str | None]:
    """{copy: condition} for 1..quantity: the copy's own override (`copy_conditions`, only stored when it differs) or the stack's."""
    base = item.get("condition")
    stored = item.get("copy_conditions") or {}
    return {c: stored.get(str(c)) or base for c in range(1, (item.get("quantity") or 1) + 1)}


def condition_of(item: dict, copy: int | None) -> str | None:
    return conditions(item).get(copy or 1, item.get("condition"))


def conditions_after(item: dict, removed: set[int]) -> dict[str, str] | None:
    """`copy_conditions` once `removed` copies left: the survivors keep their condition under their new number."""
    base, old = item.get("condition"), conditions(item)
    out = {str(new): old[c] for c, new in renumber_map(item["quantity"], removed).items() if old[c] != base}
    return out or None


def condition_patch(item: dict, removed: set[int] = frozenset()) -> tuple[dict, dict]:
    """(`$set`, `$unset`) parts that keep `copy_conditions` right after `removed` copies left (nothing when there is none)."""
    new = conditions_after(item, set(removed))
    if new:
        return {"copy_conditions": new}, {}
    return {}, ({"copy_conditions": ""} if item.get("copy_conditions") else {})


def conditions_of_copies(item: dict, numbers) -> list[str | None]:
    """The conditions of these copies, in the order given."""
    cur = conditions(item)
    return [cur.get(n, item.get("condition")) for n in numbers]


def appended_patch(target: dict, new_conditions: list[str | None]) -> tuple[dict, dict]:
    """(`$set`, `$unset`) of `copy_conditions` on `target` after copies with these conditions were appended after
    `target["quantity"]`. An entry equal to the target's own condition (or None) is not stored."""
    base, qty = target.get("condition"), target.get("quantity") or 1
    out = dict(target.get("copy_conditions") or {})
    for i, c in enumerate(new_conditions, 1):
        if c and c != base:
            out[str(qty + i)] = c
    if out:
        return {"copy_conditions": out}, {}
    return {}, ({"copy_conditions": ""} if target.get("copy_conditions") else {})


def fresh_conditions(base: str | None, conditions_: list[str | None]) -> dict[str, str] | None:
    """`copy_conditions` of a NEW stack (stack condition `base`) holding copies with these conditions."""
    out = {str(n): c for n, c in enumerate(conditions_, 1) if c and c != base}
    return out or None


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
