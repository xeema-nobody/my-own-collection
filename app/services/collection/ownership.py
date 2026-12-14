"""Ownership (Step 10A): `own` | `selling` is a second axis on every inventory row (collection stacks, sealed, deck cards).

A row with no `ownership` counts as selling, so the app works before the migration and old exports import unchanged.
Selling keys stay exactly as they were; an own stack's `stack_key` carries the suffix `|own`, so the unique indexes
stay as they are and stacks merge by key inside the same ownership only. Pure helpers only: the move logic is
`services/ownership_move.py`."""
from fastapi import HTTPException

OWN, SELLING = "own", "selling"
SCOPES = ("all", OWN, SELLING)
SUFFIX = "|own"


def of(item: dict | None) -> str:
    return OWN if (item or {}).get("ownership") == OWN else SELLING


def is_own(item: dict | None) -> bool:
    return of(item) == OWN


def key(base: str, ownership: str | None) -> str:
    """`base` = the stack key as it was before ownership existed."""
    return base + SUFFIX if ownership == OWN else base


def base_key(stack_key: str) -> str:
    return stack_key[:-len(SUFFIX)] if stack_key.endswith(SUFFIX) else stack_key


def flt(scope: str | None) -> dict:
    """Mongo filter for a scope; a missing field matches selling."""
    if scope == OWN:
        return {"ownership": OWN}
    if scope == SELLING:
        return {"ownership": {"$ne": OWN}}
    return {}


def by_scope(rows: list[dict], scope: str | None) -> list[dict]:
    """Valuation rows (`{"item": ...}`) of one ownership; same list when nothing is dropped (cache identity)."""
    if scope in (None, "all"):
        return rows
    out = [r for r in rows if of(r["item"]) == scope]
    return rows if len(out) == len(rows) else out


def guard_selling(item: dict, action: str) -> None:
    """Own rows are inert for selling: 409, move them to Selling first."""
    if is_own(item):
        raise HTTPException(409, f"an own card cannot be used for {action}: move it to Selling first")
