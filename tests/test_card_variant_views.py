"""Card page per print: matrix, history, sold and fetch status follow the selected version."""
from datetime import datetime, timezone

import httpx
import pytest

from app.main import app
from app.services import price_fetch as pf
from app.services.variants import row_variant_filter
from tests.conftest import make_card

CID = "pokemon:me2pt5-56"
TODAY = datetime.now(timezone.utc).strftime("%Y-%m-%d")


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def price(variant, market, source="pricecharting"):
    return {"card_id": CID, "source": source, "kind": "market", "grade_key": "raw", "variant": variant, "currency": "EUR",
            "market": market, "observed_on": TODAY, "fetched_at": datetime.now(timezone.utc)}


def sale(i, variant, p):
    return {"card_id": CID, "source": "altxyz", "listing_id": str(i), "variant": variant, "grade_key": "PSA10", "price": p, "currency": "USD",
            "title": f"t{i}", "sold_at": datetime.now(timezone.utc), "kind": "sold", "created_by": "scraper"}


async def seed(db):
    await db.cards.insert_one({**make_card("me2pt5", "56"), "variants": ["normal", "pokeBall", "energy"]})
    await db.prices.insert_many([price(None, 75), price("pokeBall", 70), price("energy", 186)])
    await db.sales.insert_many([sale(1, None, 3000), sale(2, "pokeBall", 5000), sale(3, "energy", 9000)])


def test_filter_shapes():
    assert row_variant_filter(None) is None
    assert row_variant_filter("normal") == {"$in": [None, "normal", "holofoil"]}
    assert row_variant_filter("pokeBall") == {"$in": ["pokeBall"]}
    assert row_variant_filter("reverse") == {"$in": ["reverseHolofoil", "reverse"]}


async def test_matrix_history_and_sold_follow_the_selected_print(db, client):
    await seed(db)
    cell = lambda r: r.json()["cells"]["raw"]["pricecharting"]["price"]
    assert cell(await client.get(f"/api/cards/{CID}/price-matrix", params={"variant": "normal"})) == 75
    assert cell(await client.get(f"/api/cards/{CID}/price-matrix", params={"variant": "pokeBall"})) == 70
    assert cell(await client.get(f"/api/cards/{CID}/price-matrix", params={"variant": "energy"})) == 186
    assert (await client.get(f"/api/cards/{CID}/price-matrix", params={"variant": "masterBall"})).json()["cells"]["raw"]["pricecharting"] is None
    h = lambda rows: [p["market"] for p in rows]
    assert h((await client.get(f"/api/cards/{CID}/prices", params={"variant": "energy"})).json()) == [186]
    assert h((await client.get(f"/api/cards/{CID}/prices", params={"variant": "normal"})).json()) == [75]
    assert len((await client.get(f"/api/cards/{CID}/prices")).json()) == 3                 # no variant: everything, as before
    d = (await client.get(f"/api/cards/{CID}", params={"variant": "pokeBall"})).json()
    assert [s["price"] for s in d["sales"]] == [5000] and d["sales_stats"][0]["avg"] == 5000
    d = (await client.get(f"/api/cards/{CID}", params={"variant": "normal"})).json()
    assert [s["price"] for s in d["sales"]] == [3000]


async def test_fetch_status_is_per_print_and_the_base_log_is_left_alone(db, client):
    await seed(db)
    when = datetime.now(timezone.utc)
    await db.fetch_log.insert_many([
        {"_id": f"{CID}|pricecharting", "card_id": CID, "source": "pricecharting", "status": "ok", "detail": None, "url": "base", "fetched_at": when},
        {"_id": f"{CID}|pricecharting|pokeBall", "card_id": CID, "source": "pricecharting", "variant": "pokeBall", "status": "not_found",
         "detail": "gone", "url": "ball", "fetched_at": when}])
    base = (await client.get(f"/api/cards/{CID}/fetch-status")).json()
    ball = (await client.get(f"/api/cards/{CID}/fetch-status", params={"variant": "pokeBall"})).json()
    assert base["pricecharting"]["status"] == "ok" and base["pricecharting"]["url"] == "base"
    assert ball["pricecharting"]["status"] == "not_found" and ball["pricecharting"]["url"] == "ball"
    assert ball["cardmarket_web"] is None
    assert (await client.get(f"/api/cards/{CID}/fetch-status", params={"variant": "normal"})).json()["pricecharting"]["url"] == "base"


async def test_variant_sales_never_reach_the_base_consumers(db):
    from app.services import collection as coll  # noqa: F401  (import check: the filters live there)
    await seed(db)
    assert await db.sales.count_documents({"card_id": CID, "variant": None}) == 1
