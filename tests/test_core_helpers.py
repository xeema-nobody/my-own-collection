"""app/core (Step 24E): ids, time, money helpers."""
from datetime import timezone

import pytest
from bson import ObjectId

from app.core.ids import parse_oid, to_oid
from app.core.money import cents
from app.core.time import utcnow

OID = "64b7f0a2c9e77a1b2c3d4e5f"


def test_parse_oid():
    assert parse_oid(OID) == ObjectId(OID)
    o = ObjectId()
    assert parse_oid(o) == o
    assert parse_oid("nope") is None and parse_oid(None) is None and parse_oid("") is None


def test_to_oid_raises_the_callers_own_error():
    assert to_oid(OID, lambda: KeyError("x")) == ObjectId(OID)
    with pytest.raises(KeyError):
        to_oid("bad", lambda: KeyError("x"))
    with pytest.raises(KeyError):
        to_oid(None, lambda: KeyError("x"))


def test_utcnow_is_timezone_aware_utc():
    assert utcnow().tzinfo == timezone.utc


def test_cents_zero_and_none_are_missing():
    assert cents(None) is None and cents(0) is None and cents(0.0) is None
    assert cents(1.25) == 125 and cents("2.5") == 250 and cents(19.99) == 1999
