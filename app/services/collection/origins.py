"""Origins (Step 23, docs/investment-ledger.md section 6.1): which copies of a stack came from which opening or bundle.

A stack (or deck card, or exit row) carries `origins: [{kind: "opening" | "bundle", id, quantity}]`. The sum of the
quantities is at most the stack quantity; the rest are untracked copies (added by hand, bought one by one). The link is
by quantity, never by copy number (decision H1/H3): when copies leave, the untracked ones go first, then the origins in
list order (oldest first), so a recovery is never claimed that the user cannot prove. Pure functions, no Mongo."""

KINDS = ("opening", "bundle")


def clean(origins) -> list[dict]:
    """Valid entries only (known kind, id, positive integer quantity), same (kind, id) merged, order kept."""
    acc: dict[tuple[str, str], int] = {}
    for o in origins or []:
        try:
            k, i, q = o["kind"], str(o["id"]), int(o["quantity"])
        except (KeyError, TypeError, ValueError):
            continue
        if k in KINDS and i and q > 0:
            acc[(k, i)] = acc.get((k, i), 0) + q
    return [{"kind": k, "id": i, "quantity": q} for (k, i), q in acc.items()]


def total(origins) -> int:
    return sum(o["quantity"] for o in origins or [])


def norm(origins, quantity: int) -> list[dict]:
    """Drop empty / unknown entries and cap the sum at `quantity` (the newest entries lose first)."""
    out, room = [], max(quantity, 0)
    for o in clean(origins):
        q = min(o["quantity"], room)
        if q > 0:
            out.append({**o, "quantity": q})
            room -= q
    return out


def merge(a, b) -> list[dict]:
    """Add the quantities per (kind, id); `a` keeps its order, new entries of `b` go last."""
    return clean([*(a or []), *(b or [])])


def untracked(origins, quantity: int) -> int:
    return max(quantity - total(norm(origins, quantity)), 0)


def take(origins, stack_quantity: int, n: int) -> tuple[list[dict], list[dict]]:
    """`n` copies leave a stack of `stack_quantity`. Returns (taken, left): the origin split of the leaving copies and
    of the remaining ones. Untracked copies leave first, then origins in list order (decision H3)."""
    o = norm(origins, stack_quantity)
    n = max(min(n, stack_quantity), 0)
    need = n - min(untracked(o, stack_quantity), n)
    taken, left = [], []
    for x in o:
        t = min(x["quantity"], need)
        need -= t
        if t:
            taken.append({**x, "quantity": t})
        if x["quantity"] - t:
            left.append({**x, "quantity": x["quantity"] - t})
    return taken, left


def share(net: int | None, part: int, whole: int) -> int | None:
    """`part` of `whole` copies of a sale row that earned `net` cents, half up, integer maths. None when net is unknown."""
    if net is None or whole <= 0:
        return None
    return (2 * net * part + whole) // (2 * whole)


def set_fields(origins, quantity: int) -> tuple[dict, dict]:
    """Mongo `($set, $unset)` fragments that store `origins` (normalised to `quantity`) or remove the key when empty."""
    o = norm(origins, quantity)
    return ({"origins": o}, {}) if o else ({}, {"origins": ""})


def after_take(doc: dict, n: int) -> tuple[list[dict], dict, dict]:
    """`n` copies leave the stack `doc`: (taken, $set, $unset) for the origins of the copies that stay."""
    taken, left = take(doc.get("origins"), doc["quantity"], n)
    s, u = set_fields(left, doc["quantity"] - n)
    return taken, s, u


def with_origin(kind: str, id_, quantity: int) -> list[dict]:
    return clean([{"kind": kind, "id": str(id_), "quantity": quantity}])
