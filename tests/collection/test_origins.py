from app.services.collection import origins as og

OP, BU = "opening", "bundle"


def o(kind, id_, q):
    return {"kind": kind, "id": id_, "quantity": q}


def test_norm_drops_empty_and_caps_sum():
    raw = [o(OP, "a", 2), o(BU, "b", 0), {"kind": "x", "id": "z", "quantity": 1}, o(BU, "c", 3), {"bad": 1}]
    assert og.norm(raw, 4) == [o(OP, "a", 2), o(BU, "c", 2)]
    assert og.norm(raw, 0) == [] and og.norm(None, 3) == []


def test_clean_merges_same_origin_and_keeps_order():
    assert og.clean([o(OP, "a", 1), o(BU, "b", 2), o(OP, "a", 3)]) == [o(OP, "a", 4), o(BU, "b", 2)]


def test_merge_adds_per_origin():
    assert og.merge([o(OP, "a", 1)], [o(OP, "a", 2), o(BU, "b", 1)]) == [o(OP, "a", 3), o(BU, "b", 1)]
    assert og.merge(None, None) == []


def test_take_untracked_first_then_origins_in_order():
    stack = [o(OP, "a", 1), o(BU, "b", 1)]          # stack of 4: 2 untracked
    assert og.take(stack, 4, 1) == ([], stack)      # sells 1 -> an untracked copy
    assert og.take(stack, 4, 2) == ([], stack)
    t, left = og.take(stack, 4, 3)                  # sells 3 -> 2 untracked + the oldest origin
    assert t == [o(OP, "a", 1)] and left == [o(BU, "b", 1)]
    t, left = og.take(stack, 4, 4)
    assert t == stack and left == []


def test_take_more_than_stack_takes_all():
    t, left = og.take([o(OP, "a", 2)], 2, 9)
    assert t == [o(OP, "a", 2)] and left == []
    assert og.take(None, 3, 2) == ([], [])


def test_take_partial_origin():
    t, left = og.take([o(OP, "a", 3)], 3, 1)
    assert t == [o(OP, "a", 1)] and left == [o(OP, "a", 2)]


def test_untracked_count():
    assert og.untracked([o(OP, "a", 1)], 3) == 2 and og.untracked(None, 2) == 2 and og.untracked([o(OP, "a", 5)], 3) == 0


def test_share_half_up_integer():
    assert og.share(6000, 1, 1) == 6000
    assert og.share(100, 1, 3) == 33 and og.share(100, 2, 3) == 67
    assert og.share(5, 1, 2) == 3          # half up
    assert og.share(None, 1, 2) is None and og.share(10, 1, 0) is None


def test_set_fields():
    assert og.set_fields([o(OP, "a", 2)], 3) == ({"origins": [o(OP, "a", 2)]}, {})
    assert og.set_fields([], 3) == ({}, {"origins": ""})
    assert og.set_fields([o(OP, "a", 2)], 0) == ({}, {"origins": ""})


def test_after_take():
    doc = {"quantity": 3, "origins": [o(OP, "a", 2)]}
    t, s, u = og.after_take(doc, 2)
    assert t == [o(OP, "a", 1)] and s == {"origins": [o(OP, "a", 1)]} and u == {}
    t, s, u = og.after_take(doc, 3)
    assert t == [o(OP, "a", 2)] and s == {} and u == {"origins": ""}
    assert og.after_take({"quantity": 2}, 1) == ([], {}, {"origins": ""})
