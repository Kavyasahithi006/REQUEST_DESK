import asyncio

import httpx

from app.config import Settings
from app.main import create_app


def get_ready(status_checker: object) -> httpx.Response:
    app = create_app(
        Settings(_env_file=None),
        database_checker=status_checker,
    )

    async def request() -> httpx.Response:
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            return await client.get("/ready")

    return asyncio.run(request())


def test_ready_returns_503_when_database_is_unavailable() -> None:
    response = get_ready(lambda: False)

    assert response.status_code == 503
