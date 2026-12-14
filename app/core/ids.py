from collections.abc import Callable

from bson import ObjectId


def parse_oid(value) -> ObjectId | None:
    """`ObjectId` from a string / ObjectId, or None when it is not a valid id (also for None)."""
    if value is None:   # ObjectId(None) would mint a fresh id; a missing id is invalid
        return None
    try:
        return ObjectId(value)
    except Exception:  # noqa: BLE001  (InvalidId, TypeError)
        return None


def to_oid(value, error: Callable[[], Exception]) -> ObjectId:
    """`ObjectId` from a string / ObjectId; raises `error()` (a factory, so each caller keeps its own exception type
    and message) when the value is not a valid id."""
    oid = parse_oid(value)
    if oid is None:
        raise error()
    return oid
