"""Wiring smoke test (Step 24J): every GET route without path parameters answers without a server error on an empty database.
Catches broken imports / dependency wiring after moving modules around; the behaviour itself is tested per domain."""
import httpx
import pytest

from app.main import app

# the OpenAPI document lists every included router, whatever FastAPI does internally with them
ROUTES = sorted({p for p, ops in app.openapi()["paths"].items() if "get" in ops and "{" not in p})


@pytest.fixture
async def client(db):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as c:
        yield c


def test_there_are_routes_to_check():
    assert len(ROUTES) > 40


@pytest.mark.parametrize("path", ROUTES)
async def test_get_route_does_not_fail_with_a_server_error(client, path):
    r = await client.get(path)
    assert r.status_code < 500, f"{path}: {r.status_code} {r.text[:200]}"
