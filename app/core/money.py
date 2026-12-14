def cents(v) -> int | None:
    """Upstream price in major units as integer cents. Upstream sends 0 / null for "no data"; a price of 0 is never real,
    so both are missing (None), never 0."""
    return None if not v else round(float(v) * 100)
