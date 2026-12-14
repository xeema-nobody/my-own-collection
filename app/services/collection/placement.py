"""Storage placement (Step 10B), pure helpers: `placements = [{place_id, quantity}]` on a stack (collection stack,
sealed or deck card). Copies not listed are "no place". Invariant: one row per place, quantity > 0, sum <= quantity.
Missing field = every copy unplaced (no migration). Nothing here touches the database."""


def placed(pl: list[dict] | None) -> int:
    return sum(r["quantity"] for r in pl or [])


def unplaced(qty: int, pl: list[dict] | None) -> int:
    return max(qty - placed(pl), 0)


def norm(pl: list[dict] | None, qty: int | None = None) -> list[dict]:
    """Merge rows of one place, drop empty rows, and (with `qty`) shed the excess from the last rows."""
    acc: dict[str, int] = {}
    for r in pl or []:
        if r.get("quantity", 0) > 0 and r.get("place_id"):
            acc[r["place_id"]] = acc.get(r["place_id"], 0) + r["quantity"]
    out = [{"place_id": p, "quantity": q} for p, q in acc.items()]
    if qty is not None:
        over = placed(out) - max(qty, 0)
        for r in reversed(out):
            cut = min(over, r["quantity"]) if over > 0 else 0
            r["quantity"] -= cut
            over -= cut
        out = [r for r in out if r["quantity"] > 0]
    return out


def trim(qty: int, pl: list[dict] | None, new_qty: int) -> list[dict]:
    """Placements after the stack shrinks from `qty` to `new_qty`: unplaced copies leave first."""
    return norm(pl, new_qty)


def take(qty: int, pl: list[dict] | None, n: int) -> tuple[list[dict], list[dict]]:
    """Remove `n` copies from a stack: unplaced first, then placed rows from the last. Returns (stack placements
    left, placements taken); the unplaced part of what was taken is implicit."""
    cur = norm(pl, qty)
    n = max(min(n, qty), 0)
    from_rows = max(n - unplaced(qty, cur), 0)
    left, taken = [dict(r) for r in cur], []
    for r in reversed(left):
        cut = min(from_rows, r["quantity"])
        if cut:
            taken.append({"place_id": r["place_id"], "quantity": cut})
            r["quantity"] -= cut
            from_rows -= cut
    return [r for r in left if r["quantity"] > 0], taken


def merge(a: list[dict] | None, b: list[dict] | None) -> list[dict]:
    return norm([*(a or []), *(b or [])])


def add(pl: list[dict] | None, place_id: str, n: int) -> list[dict]:
    return merge(pl, [{"place_id": place_id, "quantity": n}])


def remove_place(pl: list[dict] | None, place_id: str) -> list[dict]:
    return [r for r in norm(pl) if r["place_id"] != place_id]


def relocate(qty: int, pl: list[dict] | None, n: int, to: str | None, frm: str | None = None) -> tuple[list[dict], int]:
    """Put up to `n` copies of a stack in place `to` (None = no place). Sources: `frm` only when given, else the
    unplaced copies first, then the other places from the last row. Copies already in `to` stay. Returns
    (new placements, copies moved)."""
    cur = norm(pl, qty)
    n = max(n, 0)
    if frm is not None:
        rows = [r for r in cur if r["place_id"] == frm and frm != to]
        n = min(n, sum(r["quantity"] for r in rows))
        free = 0
    else:
        free = unplaced(qty, cur) if to is not None else 0
        rows = [r for r in cur if r["place_id"] != to]
    from_free = min(n, free)
    need = min(n - from_free, sum(r["quantity"] for r in rows))
    moved = from_free + need
    out = [dict(r) for r in cur]
    for r in reversed(out):
        if r["place_id"] in {x["place_id"] for x in rows} and need:
            cut = min(need, r["quantity"])
            r["quantity"] -= cut
            need -= cut
    out = [r for r in out if r["quantity"] > 0]
    return (add(out, to, moved) if to is not None and moved else out), moved
