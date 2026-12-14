"""Step 23D: backfill of `origins` (idempotent, never guesses an ambiguous box name)."""
from datetime import datetime, timezone

from bson import ObjectId

from app.db import migrate_origins_v1 as mig
from tests.collection.test_openings import PULL

NOW = datetime.now(timezone.utc)


def o(kind, id_, q):
    return {"kind": kind, "id": str(id_), "quantity": q}


async def stack(db, qty, **extra):
    r = await db.collection_items.insert_one({"stack_key": str(ObjectId()), "card_id": PULL, "quantity": qty, "language": "en",
                                              "condition": "NM", "created_at": NOW, **extra})
    return r.inserted_id


async def opening(db, name, pulls, when=0):
    r = await db.openings.insert_one({"game": "pokemon", "card_id": "box", "name": name, "quantity": 1, "date": "2026-11-01",
                                      "pulls": pulls, "created_at": datetime.fromtimestamp(1_700_000_000 + when, timezone.utc)})
    return r.inserted_id


async def exit_row(db, **kw):
    r = await db.collection_exits.insert_one({"game": "pokemon", "card_id": PULL, "quantity": 1, "reason": "sold", "created_at": NOW, **kw})
    return r.inserted_id


async def test_openings_link_stacks_capped_newest_first(db):
    s = await stack(db, 2)
    old = await opening(db, "Box", [{"card_id": PULL, "quantity": 2, "stack_id": str(s)}], when=0)
    new = await opening(db, "Box", [{"card_id": PULL, "quantity": 1, "stack_id": str(s)}], when=10)
    res = await mig.migrate(db, force=True)
    st = await db.collection_items.find_one({"_id": s})
    assert st["origins"] == [o("opening", new, 1), o("opening", old, 1)] and res["stacks"] == 2     # cap bites the older one


async def test_missing_stack_and_idempotent(db):
    s = await stack(db, 3)
    op = await opening(db, "Box", [{"card_id": PULL, "quantity": 2, "stack_id": str(s)},
                                   {"card_id": PULL, "quantity": 1, "stack_id": str(ObjectId())}])
    await mig.migrate(db, force=True)
    first = await db.collection_items.find_one({"_id": s})
    assert first["origins"] == [o("opening", op, 2)]
    again = await mig.migrate(db, force=True)
    assert again["stacks"] == 0 and (await db.collection_items.find_one({"_id": s}))["origins"] == first["origins"]
    assert (await mig.migrate(db)) == {"skipped": True}        # marker doc: the boot run happens once


async def test_purchase_bundle_stacks_and_exits(db):
    bid = ObjectId()
    s = await stack(db, 2, acquired={"type": "purchased", "price": 100, "bundle_id": str(bid)})
    await db.collection_bundles.insert_one({"_id": bid, "kind": "purchase", "game": "pokemon", "members": [{"stack_id": str(s), "quantity": 2}]})
    x = await exit_row(db, acquired={"type": "purchased", "price": 100, "bundle_id": str(bid)}, quantity=3)
    await mig.migrate(db, force=True)
    assert (await db.collection_items.find_one({"_id": s}))["origins"] == [o("bundle", bid, 2)]
    assert (await db.collection_exits.find_one({"_id": x}))["origins"] == [o("bundle", bid, 3)]


async def test_old_exits_link_only_when_exactly_one_opening_has_the_name(db):
    one = await opening(db, "Solo Box", [{"card_id": PULL, "quantity": 1, "stack_id": "x"}])
    await opening(db, "Twin Box", [{"card_id": PULL, "quantity": 1, "stack_id": "y"}], when=1)
    await opening(db, "Twin Box", [{"card_id": PULL, "quantity": 1, "stack_id": "z"}], when=2)
    a = await exit_row(db, acquired={"type": "pulled", "source": "opened: Solo Box"})
    b = await exit_row(db, acquired={"type": "pulled", "source": "opened: Twin Box"})
    c = await exit_row(db, acquired={"type": "pulled", "source": "opened: Solo Box"}, card_id="pokemon:other-9")   # card not in the pulls
    d = await exit_row(db, acquired={"type": "pulled", "source": "opened: Solo Box"}, origins=[o("opening", "keep", 1)])   # already written
    await mig.migrate(db, force=True)
    get = lambda i: db.collection_exits.find_one({"_id": i})  # noqa: E731
    assert (await get(a))["origins"] == [o("opening", one, 1)]
    assert (await get(b))["origins"] == [] and (await get(c))["origins"] == []
    assert (await get(d))["origins"] == [o("opening", "keep", 1)]
