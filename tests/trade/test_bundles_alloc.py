"""Step 18A: bundle allocation maths (docs/bundles.md section 1.1). Pure functions, no db."""
import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.services.trade.bundles import allocate, per_copy, split_fees


def test_sale_example_20_10_sold_for_24():
    assert allocate(2400, [2000, 1000]) == [1600, 800]


def test_sale_example_four_cards_listed_1350_sold_1200():
    shares = allocate(1200, [300, 300, 450, 300])
    assert sum(shares) == 1200
    assert shares == [267, 267, 400, 266]   # 88.9 %: 450 -> exactly 400, the two missing cents go to the first tied remainders


def test_purchase_example_25_20_20_paid_50():
    assert allocate(5000, [2500, 2000, 2000]) == [1923, 1539, 1538]   # extra cent to the biggest remainder, then first


def test_ties_go_to_first_in_list():
    assert allocate(100, [1, 1, 1]) == [34, 33, 33]
    assert allocate(2, [5, 5, 5]) == [1, 1, 0]


def test_zero_weight_gets_nothing_unless_all_zero():
    assert allocate(1000, [0, 500, 500]) == [0, 500, 500]
    assert allocate(1000, [0, 0, 0, 0]) == [250, 250, 250, 250]   # typed zeros: equal split
    assert allocate(10, [0, 0, 0]) == [4, 3, 3]


def test_one_item_and_zero_total():
    assert allocate(777, [123]) == [777]
    assert allocate(0, [100, 200]) == [0, 0]


def test_huge_cent_counts_stay_exact():
    total = 10**15 + 7
    shares = allocate(total, [10**12 + 1, 3, 10**9])
    assert sum(shares) == total and all(s >= 0 for s in shares)


def test_premium_total_above_reference():
    assert allocate(3000, [1000, 500]) == [2000, 1000]


def test_bad_input():
    with pytest.raises(ValueError):
        allocate(-1, [1])
    with pytest.raises(ValueError):
        allocate(5, [])
    with pytest.raises(ValueError):
        allocate(5, [-1, 2])


def test_split_fees_same_rule_and_none():
    assert split_fees(None, [1, 2]) == [None, None]
    assert split_fees(100, [1, 1, 1]) == [34, 33, 33]
    assert split_fees(0, [1, 1]) == [0, 0]


def test_per_copy_rounds_half_up_and_single_copy_exact():
    assert per_copy(1923, 1) == 1923
    assert per_copy(1001, 2) == 501      # 500.5 -> 501
    assert per_copy(1000, 3) == 333
    assert per_copy(0, 4) == 0


@given(st.integers(0, 10**9), st.lists(st.integers(0, 10**7), min_size=1, max_size=30))
def test_property_exact_sum_nonneg_equalish(total, weights):
    shares = allocate(total, weights)
    assert len(shares) == len(weights) and sum(shares) == total and all(s >= 0 for s in shares)
    if len(set(weights)) == 1:   # equal weights (or all zero): shares differ by at most one cent, extra cents first
        assert max(shares) - min(shares) <= 1
        assert shares == sorted(shares, reverse=True)


@given(st.integers(0, 10**8), st.lists(st.integers(1, 10**6), min_size=1, max_size=20))
def test_property_monotone_in_weight(total, weights):
    shares = allocate(total, weights)
    for i in range(len(weights)):
        for j in range(len(weights)):
            if weights[i] > weights[j]:
                assert shares[i] >= shares[j] - 1
