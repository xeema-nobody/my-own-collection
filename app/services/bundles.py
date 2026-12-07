"""Bundles (roadmap Step 18, docs/bundles.md): sell or buy several stacks for one price.

Money = integer cents. The split is server-side and exact: shares always add up to the typed total.
"""


def allocate(total: int, weights: list[int]) -> list[int]:
    """Split `total` cents over `weights` in proportion. Floor every share, then hand the missing cents (at most
    n - 1) one by one to the biggest fractional remainders; a tie goes to the item first in the list.
    All weights zero (typed so by the user) = equal split. The result always sums to `total`."""
    if total < 0 or not weights or any(w < 0 for w in weights):
        raise ValueError("total >= 0 and at least one weight >= 0 needed")
    w = list(weights) if sum(weights) > 0 else [1] * len(weights)
    s = sum(w)
    shares = [total * x // s for x in w]
    rem = [total * x % s for x in w]
    missing = total - sum(shares)
    for i in sorted(range(len(w)), key=lambda i: (-rem[i], i))[:missing]:
        shares[i] += 1
    return shares


def split_fees(amount: int | None, weights: list[int]) -> list[int | None]:
    """Fees / shipping of the whole bundle over the same weights (same rounding rule). None stays None."""
    if amount is None:
        return [None] * len(weights)
    return allocate(amount, weights)


def per_copy(share: int, quantity: int) -> int:
    """Per-copy cents of a stack share, half up (the exact share is kept elsewhere)."""
    return (2 * share + quantity) // (2 * quantity)
