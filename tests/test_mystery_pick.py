"""Step 10E: the pure mystery picker (eligibility + seeded proposal). No database."""
from hypothesis import given, settings
from hypothesis import strategies as st

from app.services.collection import mystery_pick as mp


def crow(sid, value, qty=1, kind=None, own=False, sale=None, grading=None):
    item = {"_id": sid, "card_id": f"c-{sid}", "quantity": qty, "ownership": "own" if own else "selling"}
    if sale:
        item["sale"] = {"status": sale}
    if grading:
        item["grading"] = grading
    return {"item": item, "card": {"_id": f"c-{sid}", "name": f"Card {sid}", **({"kind": kind} if kind else {})},
            "value": value, "needs_price": False}


def drow(sid, value, qty=1, own=False):
    return {"item": {"_id": sid, "card_id": f"d-{sid}", "quantity": qty, "ownership": "own" if own else "selling"},
            "card": {"_id": f"d-{sid}", "name": f"Deck {sid}"}, "value": value}


def stacks(kind="booster", slabs=False, c=(), d=(), blocked=(), reserved=None):
    return mp.eligible(list(c), list(d), kind=kind, include_slabs=slabs, blocked=set(blocked), reserved=reserved or {})


def ids(st_):
    return {(s["source"], s["stack_id"]) for s in st_}


def test_booster_takes_singles_and_deck_cards_only():
    got = stacks("booster", c=[crow("a", 100), crow("s", 500, kind="sealed"), crow("g", 900, grading={"company": "PSA", "grade": 10}),
                               crow("o", 50, kind="other")], d=[drow("x", 80)])
    assert ids(got) == {("collection", "a"), ("deck", "x")}


def test_box_adds_sealed_and_slabs_only_when_ticked():
    c = [crow("a", 100), crow("s", 500, kind="sealed"), crow("g", 900, grading={"company": "PSA", "grade": 10})]
    assert ids(stacks("box", c=c)) == {("collection", "a"), ("collection", "s")}
    assert ids(stacks("box", slabs=True, c=c)) == {("collection", "a"), ("collection", "s"), ("collection", "g")}
    assert ids(stacks("booster", slabs=True, c=c)) == {("collection", "a"), ("collection", "g")}   # the tick is the user's choice, sealed stays box-only


def test_never_own_unpriced_on_sale_blocked_or_reserved():
    c = [crow("own", 100, own=True), crow("none", None), crow("sale", 100, sale="ready"), crow("busy", 100), crow("ok", 100)]
    d = [drow("dres", 100, qty=2), drow("down", 100, own=True)]
    got = stacks(c=c, d=d, blocked={"busy"}, reserved={"dres": 2})
    assert ids(got) == {("collection", "ok")}


def test_deck_cards_offer_only_their_free_copies():
    got = stacks(d=[drow("x", 100, qty=4)], reserved={"x": 3})
    assert got[0]["free"] == 1


def test_zero_value_is_a_real_price_missing_is_not():
    assert ids(stacks(c=[crow("z", 0), crow("n", None)])) == {("collection", "z")}


def test_unit_value_is_stack_value_per_copy():
    assert stacks(c=[crow("a", 300, qty=3)])[0]["unit_value"] == 100


def test_other_items_only_when_asked_and_never_a_mystery_product():
    c = [crow("o", 50, qty=2, kind="other"), crow("m", 900, kind="other")]
    c[1]["card"]["mystery_id"] = "p1"
    got = mp.eligible(c, [], kind="box", include_slabs=False, blocked=set(), reserved={}, extra=True)
    assert ids(got) == {("collection", "o")}


POOL = [{"source": "collection", "stack_id": str(i), "card_id": f"c{i}", "name": f"n{i}", "free": 1 + i % 3, "unit_value": 20 + 15 * i}
        for i in range(30)]


def test_same_seed_same_picks_other_seed_differs():
    a, b = mp.propose(POOL, 5000, 70, 85, seed=7), mp.propose(POOL, 5000, 70, 85, seed=7)
    assert a == b
    assert any(mp.propose(POOL, 5000, 70, 85, seed=s)["picks"] != a["picks"] for s in range(8, 20))


def test_total_lands_inside_the_range_when_the_pool_allows():
    r = mp.propose(POOL, 5000, 70, 85, seed=1)
    assert r["reached"] and 3500 <= r["total"] <= 4250 and 0.70 <= r["ratio"] <= 0.85


def test_rerolls_spread_over_the_range_instead_of_sitting_at_the_low_end():
    ratios = [mp.propose(POOL, 5000, 70, 85, seed=s)["ratio"] for s in range(40)]
    assert min(ratios) >= 0.70 and max(ratios) <= 0.85 and max(ratios) - min(ratios) > 0.05


def test_thin_pool_reports_not_reached_and_stays_under_the_ceiling():
    r = mp.propose([POOL[0]], 100000, 70, 85, seed=1)
    assert r["reached"] is False and r["total"] <= 85000
    assert mp.propose([], 5000, 70, 85, seed=1) == {"picks": [], "total": 0, "ratio": 0.0, "reached": False, "seed": 1}


def test_an_item_above_the_ceiling_is_never_picked():
    r = mp.propose([{**POOL[0], "unit_value": 9000, "free": 5}], 5000, 70, 85, seed=3)
    assert r["picks"] == []


def test_never_more_copies_than_free():
    r = mp.propose([{**POOL[0], "unit_value": 10, "free": 2}], 5000, 70, 85, seed=3)
    assert r["picks"][0]["quantity"] == 2


@settings(max_examples=60, deadline=None)
@given(price=st.integers(100, 100000), seed=st.integers(0, 10**6), lo=st.integers(40, 80), span=st.integers(0, 20),
       vals=st.lists(st.tuples(st.integers(1, 20000), st.integers(1, 5)), max_size=25))
def test_property_never_over_ceiling_never_over_free(price, seed, lo, span, vals):
    pool = [{"source": "collection", "stack_id": str(i), "card_id": f"c{i}", "name": "n", "free": f, "unit_value": v}
            for i, (v, f) in enumerate(vals)]
    hi = lo + span
    r = mp.propose(pool, price, lo, hi, seed=seed)
    assert r["total"] * 100 <= price * hi
    assert r["total"] == sum(p["quantity"] * p["unit_value"] for p in r["picks"])
    by = {p["stack_id"]: p for p in pool}
    assert all(0 < p["quantity"] <= by[p["stack_id"]]["free"] for p in r["picks"])
    assert r["reached"] == (r["total"] * 100 >= price * lo) if r["picks"] else r["reached"] is False


def test_collection_copies_reserved_by_a_deck_are_not_free():
    got = {s["stack_id"]: s["free"] for s in stacks(c=[crow("a", 400, qty=4), crow("b", 100, qty=2)], reserved={"a": 3, "b": 2})}
    assert got == {"a": 1}                                  # b is fully reserved, a has one free copy
