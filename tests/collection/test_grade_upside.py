"""Step 11: grading upside projection (pure `project` + `annotate`, no network)."""
from datetime import datetime, timedelta, timezone

from hypothesis import given
from hypothesis import strategies as st

from app.config import settings
from app.services.collection import grade_upside as gu

NOW = datetime(2026, 12, 3, tzinfo=timezone.utc)
RATES = {"EUR": 1.0, "USD": 0.5}


def entry(cents, cur="EUR"):
    return {"market": cents, "currency": cur}


def card(prices: dict | None = None, source="pricecharting"):
    """prices = {grade_slot: cents}; one market source."""
    lp = {source: {"market": {g: {"_": entry(c)} for g, c in (prices or {}).items()}}}
    return {"_id": "pokemon:a-1", "tcg": "pokemon", "kind": "card", "variants": ["normal"], "latest_price": lp}


ITEM = {"card_id": "pokemon:a-1", "variant": None, "quantity": 1}


def proj(c, raw=1000, company="PSA", fee=2500, min_net=500, sales=None, item=None):
    return gu.project(c, item or ITEM, raw, RATES, sales or [], company, fee, min_net, NOW)


def sale(grade_key, cents, days=1, source="altxyz"):
    return {"card_id": "pokemon:a-1", "grade_key": grade_key, "price": cents, "currency": "EUR",
            "source": source, "sold_at": NOW - timedelta(days=days)}


def test_exact_psa9_wins_not_estimated():
    u = proj(card({"PSA9": 9000, "G9": 7000}))
    c = u["grades"]["9"]
    assert (c["value"], c["estimated"], c["match"], c["grade_key_used"]) == (9000, False, "exact", "PSA9")
    assert c["net"] == 9000 - 1000 - 2500


def test_bucket_fallback_is_estimated():
    c = proj(card({"G9": 7000}))["grades"]["9"]
    assert (c["value"], c["estimated"], c["match"]) == (7000, True, "bucket")


def test_lower_grade_fallback():
    c = proj(card({"PSA8": 4000}))["grades"]["9"]
    assert (c["value"], c["estimated"], c["match"], c["grade_key_used"]) == (4000, True, "lower", "PSA8")


def test_nothing_graded_is_none_never_raw():
    c = card({"raw": 1000})
    u = proj(c)
    assert u["grades"] == {"8": None, "9": None, "10": None}
    assert u["best_net"] is None and u["worth"] is False


def test_psa10_only():
    u = proj(card({"PSA10": 30000}))
    assert u["grades"]["8"] is None and u["grades"]["9"] is None
    assert u["grades"]["10"]["value"] == 30000
    assert u["best_net"] == 30000 - 1000 - 2500
    assert u["worth"] is False  # worth is judged on 9


def test_net_per_copy_quantity_ignored():
    it = {**ITEM, "quantity": 3}
    c = proj(card({"PSA9": 9000}), item=it)["grades"]["9"]
    assert c["value"] == 9000 and c["net"] == 9000 - 1000 - 2500


def test_raw_unit_none_gives_net_none():
    u = proj(card({"PSA9": 9000}), raw=None)
    c = u["grades"]["9"]
    assert c["value"] == 9000 and c["net"] is None and u["worth"] is False and u["best_net"] is None


def test_currency_conversion():
    c = card()
    c["latest_price"] = {"pricecharting": {"market": {"PSA9": {"_": entry(20000, "USD")}}}}
    assert proj(c)["grades"]["9"]["value"] == 10000


def test_company_switch_never_reads_other_company():
    c = card({"PSA9": 9000, "BGS9": 6000})
    assert proj(c, company="BGS")["grades"]["9"]["value"] == 6000
    assert proj(card({"PSA9": 9000}), company="BGS")["grades"]["9"] is None
    assert proj(card({"PSA9": 9000, "G9": 5000}), company="CGC")["grades"]["9"]["value"] == 5000


def test_sold_median_wins_with_enough_sales():
    s = [sale("PSA9", 8000), sale("PSA9", 9000, 2), sale("PSA9", 10000, 3)]
    c = proj(card({"PSA9": 1}), sales=s)["grades"]["9"]
    assert (c["value"], c["price_kind"], c["sample_size"], c["thin"]) == (9000, "sold", 3, False)


def test_thin_flag():
    c = proj(card(), sales=[sale("PSA9", 9000)])["grades"]["9"]
    assert c["thin"] is True and c["value"] == 9000


def test_worth_threshold_edges():
    # net9 = value - raw - fee
    assert proj(card({"PSA9": 4000}), raw=1000, fee=2500, min_net=500)["worth"] is True     # == min
    assert proj(card({"PSA9": 3999}), raw=1000, fee=2500, min_net=500)["worth"] is False    # below
    assert proj(card({"PSA10": 9000}))["worth"] is False                                   # no 9


def test_best_net_is_max():
    u = proj(card({"PSA8": 3000, "PSA9": 9000, "PSA10": 20000}))
    assert u["best_net"] == 20000 - 3500


@given(g=st.integers(1, 10**6), raw=st.one_of(st.none(), st.integers(0, 10**6)), fee=st.integers(0, 10**5))
def test_net_property(g, raw, fee):
    u = proj(card({"PSA9": g}), raw=raw, fee=fee)
    c = u["grades"]["9"]
    assert c["value"] == g
    if raw is None:
        assert c["net"] is None
    else:
        assert c["net"] == g - raw - fee
    for cell in u["grades"].values():
        if cell is None:
            continue
        assert cell["value"] is None or isinstance(cell["value"], int)


async def test_annotate_uses_db_sales_and_skips_unpriced(db):
    c = card({"PSA9": 9000})
    await db.cards.insert_one(c)
    await db.collection_items.insert_one({**ITEM, "stack_key": "k"})
    row = {"item": {**ITEM, "_id": "s1"}, "card": c, "value": 1000}
    row2 = {"item": {**ITEM, "_id": "s2"}, "card": c, "value": None}
    out = await gu.annotate(db, [row, row2], "PSA", 2500)
    assert out["s1"]["grades"]["9"]["net"] == 9000 - 1000 - 2500
    assert out["s2"]["grades"]["9"]["net"] is None and out["s2"]["raw_unit"] is None


def test_defaults(monkeypatch):
    assert settings.grading_fee_cents == 2500 and settings.grading_min_net_cents == 500
    assert settings.grading_default_company == "PSA"


# ---- 11D: a normal fetch of a raw single already stores the graded keys --------------------------------

async def test_normal_fetch_stores_graded_keys_for_a_raw_single(db):
    """No stack is graded and no grade is passed to the adapters: PriceCharting returns the whole grade table and
    alt.xyz one sold point per graded key, `store_scraped_points` stores them all, `project` reads them."""
    from pathlib import Path

    from app.providers.price import altxyz, pricecharting
    from app.providers.price.base import sold_points
    from app.services.pricing.pricing import store_scraped_points
    fx = lambda n: (Path(__file__).resolve().parents[1] / "fixtures" / n).read_text()
    today = datetime(2026, 10, 27).date()
    c = {"_id": "pokemon:mew-205", "tcg": "pokemon", "kind": "card", "name": "Mew ex", "number": "205",
         "variants": ["normal"], "latest_price": {}, "set": {"id": "sv3pt5", "name": "151"}, "rarity": "Hyper Rare"}
    await db.cards.insert_one(c)
    pc = pricecharting.parse_product(fx("pricecharting/product_mew_ex_205.html"), "u", today)
    sales = altxyz.parse_sold(fx("altxyz/sold_mew_ex_205.html"), {**c, "images": {}})
    pts = pc.points + sold_points(sales, "altxyz", today, "u")
    keys = {(p["source"], p["grade_key"]) for p in pts}
    assert {("pricecharting", "G8"), ("pricecharting", "G9"), ("pricecharting", "PSA10"), ("altxyz", "PSA10")} <= keys
    await store_scraped_points(db, c["_id"], pts, "2026-10-27")
    stored = await db.cards.find_one({"_id": c["_id"]})
    rates = {"EUR": 1.0, "USD": 0.9}
    u = gu.project(stored, ITEM, 1000, rates, [], "PSA", 2500, 500, datetime(2026, 10, 28, tzinfo=timezone.utc))
    assert u["grades"]["8"] and u["grades"]["8"]["match"] == "bucket" and u["grades"]["8"]["estimated"]
    assert u["grades"]["9"] and u["grades"]["10"]


# ---- Step 13: population is information only -----------------------------------------------------------

POP = {"PSA": {**{str(g): 0 for g in range(1, 11)}, "8": 3020, "9": 8985, "10": 5563},
       "CGC": {**{str(g): 1 for g in range(1, 11)}, "10": 0}}


def with_pop(c, pop=POP):
    return {**c, "grade_pop": pop, "grade_pop_at": datetime(2026, 12, 1, tzinfo=timezone.utc)}


def test_pop_follows_company_and_total_is_sum_of_all_grades():
    c = with_pop(card({"G8": 2000}))
    p = proj(c)["pop"]
    assert {k: p[k] for k in ("8", "9", "10", "total", "as_of")} == {
        "8": 3020, "9": 8985, "10": 5563, "total": 17568, "as_of": "2026-12-01T00:00:00+00:00"}
    assert p["source"] == "pricecharting" and p["official"] is False
    q = proj(c, company="CGC")["pop"]
    assert q["10"] == 0 and q["8"] == 1 and q["total"] == 9   # zero stays 0, not None
    b = proj(c, company="BGS")["pop"]
    assert (b["8"], b["9"], b["10"], b["total"], b["as_of"], b["source"]) == (None,) * 6
    assert proj(card({}))["pop"]["total"] is None and gu.project(None, ITEM, None, RATES, [], "PSA", 2500, 500, NOW)["pop"]["8"] is None


def test_pop_never_changes_price_cells_or_worth():
    base = card({"G8": 2000, "G9": 6000, "PSA10": 20000})
    a, b = proj(base), proj(with_pop(base))
    assert {k: a[k] for k in ("grades", "best_net", "worth", "raw_unit", "fee")} == \
           {k: b[k] for k in ("grades", "best_net", "worth", "raw_unit", "fee")}


def test_pop_without_any_graded_price_keeps_cells_none():
    u = proj(with_pop(card({})))
    assert u["grades"] == {"8": None, "9": None, "10": None}
    assert u["best_net"] is None and u["worth"] is False and u["pop"]["10"] == 5563


async def test_normal_fetch_stores_grade_pop_for_a_raw_single(db):
    from pathlib import Path

    from app.providers.price import pricecharting
    from app.services.pricing.sales import store_grade_pop
    html = (Path(__file__).resolve().parents[1] / "fixtures" / "pricecharting/product_mew_ex_205.html").read_text()
    await db.cards.insert_one({"_id": "pokemon:mew-205", "tcg": "pokemon", "kind": "card", "name": "Mew ex",
                               "variants": ["normal"], "latest_price": {}})
    await store_grade_pop(db, "pokemon:mew-205", pricecharting.parse_product(html, "u", NOW.date()).pop)
    stored = await db.cards.find_one({"_id": "pokemon:mew-205"})
    assert proj(stored)["pop"]["10"] == 5563 and proj(stored, company="CGC")["pop"]["10"] == 1355
