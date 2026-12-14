"""Step 10B: pure placement helpers (per-copy placements on a stack)."""
from hypothesis import given
from hypothesis import strategies as st

from app.services.collection import placement as pl

A, B, C = "a", "b", "c"


def P(*pairs):
    return [{"place_id": p, "quantity": q} for p, q in pairs]


def test_norm_merges_drops_zero_and_clamps():
    assert pl.norm(P((A, 2), (A, 1), (B, 0))) == P((A, 3))
    assert pl.norm(P((A, 2), (B, 3)), 4) == P((A, 2), (B, 2))     # clamp from the end
    assert pl.norm(None) == []


def test_unplaced_counts_the_rest():
    assert pl.unplaced(5, P((A, 2))) == 3
    assert pl.unplaced(2, P((A, 3))) == 0
    assert pl.unplaced(2, None) == 2


def test_trim_removes_unplaced_first():
    assert pl.trim(4, P((A, 2)), 3) == P((A, 2))        # 2 unplaced, one leaves
    assert pl.trim(4, P((A, 2)), 1) == P((A, 1))        # unplaced gone, one placed copy leaves
    assert pl.trim(4, P((A, 2), (B, 1)), 1) == P((A, 1))  # later rows are shed first


def test_take_unplaced_first_then_last_row():
    left, taken = pl.take(5, P((A, 2), (B, 1)), 3)       # 2 unplaced -> 1 from B
    assert taken == P((B, 1)) and left == P((A, 2))
    left, taken = pl.take(5, P((A, 2), (B, 1)), 4)       # 2 unplaced, B 1, A 1
    assert taken == P((B, 1), (A, 1)) and left == P((A, 1))
    left, taken = pl.take(5, P((A, 2)), 2)
    assert taken == [] and left == P((A, 2))


def test_merge_adds_per_place():
    assert pl.merge(P((A, 1), (B, 2)), P((B, 1), (C, 3))) == P((A, 1), (B, 3), (C, 3))


def test_relocate_unplaced_first_split_and_target_row():
    new, moved = pl.relocate(5, P((A, 2)), 2, B)            # 3 unplaced
    assert moved == 2 and new == P((A, 2), (B, 2))
    new, moved = pl.relocate(5, P((A, 2)), 4, B)            # 3 unplaced + 1 from A
    assert moved == 4 and new == P((A, 1), (B, 4))
    new, moved = pl.relocate(5, P((A, 2), (B, 1)), 5, B)    # copies already in B stay put
    assert moved == 4 and new == P((B, 5))


def test_relocate_from_place_and_unplace():
    new, moved = pl.relocate(5, P((A, 2), (B, 1)), 2, C, frm=A)
    assert moved == 2 and new == P((B, 1), (C, 2))
    new, moved = pl.relocate(5, P((A, 2), (B, 1)), 9, C, frm=A)   # capped by what A holds
    assert moved == 2
    new, moved = pl.relocate(5, P((A, 2), (B, 1)), 5, None)       # no place: unplaced stay, rows empty
    assert moved == 3 and new == []
    new, moved = pl.relocate(5, P((A, 2)), 1, None, frm=A)
    assert moved == 1 and new == P((A, 1))


def test_remove_place():
    assert pl.remove_place(P((A, 1), (B, 2)), A) == P((B, 2))


rows = st.lists(st.tuples(st.sampled_from([A, B, C]), st.integers(0, 6)), max_size=6)


@given(qty=st.integers(1, 20), raw=rows, n=st.integers(1, 25), to=st.sampled_from([A, B, C, None]))
def test_relocate_keeps_the_invariant(qty, raw, n, to):
    cur = pl.norm(P(*raw), qty)
    new, moved = pl.relocate(qty, cur, n, to)
    assert 0 <= moved <= n
    assert pl.placed(new) <= qty and all(r["quantity"] > 0 for r in new)
    assert len({r["place_id"] for r in new}) == len(new)


@given(qty=st.integers(1, 20), raw=rows, k=st.integers(0, 20))
def test_take_and_trim_keep_the_invariant(qty, raw, k):
    cur = pl.norm(P(*raw), qty)
    k = min(k, qty)
    left, taken = pl.take(qty, cur, k)
    assert pl.placed(left) + pl.placed(taken) == pl.placed(cur)
    assert pl.placed(left) <= qty - k
    t = pl.trim(qty, cur, qty - k)
    assert pl.placed(t) <= qty - k
