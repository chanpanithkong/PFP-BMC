"""Each xdist worker gets its own Postgres database and Redis index, so test files run in parallel."""
import asyncio
import os
import subprocess
import sys

WORKER = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
PG = os.environ.get("TEST_DATABASE_HOST", "localhost")
DB_NAME = f"pfe_{WORKER}"
os.environ.update(
    DEMO="true",
    DATABASE_URL=f"postgresql+asyncpg://pfe:pfe@{PG}:5432/{DB_NAME}",
    REDIS_URL=f"redis://{os.environ.get('TEST_REDIS_HOST', 'localhost')}:6379/{int(WORKER[2:]) + 1}",
    JWT_SECRET="test-only-secret-that-is-long-enough-000000",
    PUBLIC_ORIGINS="http://test",
    COOKIE_SECURE="false",
    MINIO_ENDPOINT="storage.invalid:9000",
)

import asyncpg  # noqa: E402
import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select, text, update  # noqa: E402

from app.core.database import SessionLocal, engine  # noqa: E402
from app.core.redis import rds  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Account, Event  # noqa: E402
from app.services.events import close_queue  # noqa: E402
from app.services.storage import storage  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
async def database():
    conn = await asyncpg.connect(f"postgresql://pfe:pfe@{PG}:5432/postgres")
    await conn.execute(f'DROP DATABASE IF EXISTS "{DB_NAME}" WITH (FORCE)')
    await conn.execute(f'CREATE DATABASE "{DB_NAME}" TEMPLATE template0')
    await conn.close()
    # The real migration builds the schema, so the tests also cover it.
    await asyncio.to_thread(subprocess.run, [sys.executable, "-m", "alembic", "upgrade", "head"], check=True)
    yield
    await close_queue()
    await rds.aclose()
    await engine.dispose()


@pytest.fixture(autouse=True)
async def clean(database):
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE account, listing, offer, media, event"))
    await rds.flushdb()


@pytest.fixture
def files(monkeypatch):
    """In-memory object storage. The live smoke test covers MinIO itself."""
    box: dict[str, bytes] = {}

    async def put(key, body, mime):
        box[key] = body

    async def get(key):
        return box[key]

    async def delete(key):
        box.pop(key, None)

    for name, fn in {"put": put, "get": get, "delete": delete}.items():
        monkeypatch.setattr(storage, name, fn)
    return box


@pytest.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app), base_url="http://test") as c:
        yield c


LOT = {
    "title": "Twenty young ducks",
    "species": "duck",
    "breed": "Khmer local duck",
    "age": 3,
    "kg": "1.80",
    "sex": "mixed",
    "quantity": 20,
    "vaccine": "Newcastle, June",
    "lineage": "Farm flock",
    "notes": "Healthy and active",
    "price": "2.00",
    "currency": "USD",
    "province": "battambang",
    "district": "Banan",
    "commune": "Kantueu Pir",
}


class World:
    """Short verbs for the acceptance tests. Everything goes through the public HTTP API."""

    def __init__(self, client: AsyncClient):
        self.c = client
        self.n = 10

    async def user(self, role: str = "buyer") -> "User":
        self.n += 1
        phone = f"+8559900000{self.n}"[:13]
        assert (await self.c.post("/api/otp", json={"phone": phone})).status_code == 200
        res = await self.c.post("/api/login", json={"phone": phone, "code": "123456"})
        assert res.status_code == 200, res.text
        user = User(self.c, res.json()["access_token"], res.json()["account"]["id"], phone)
        if role in ("moderator", "admin"):
            async with SessionLocal() as db:
                await db.execute(update(Account).where(Account.id == user.id).values(role=role))
                await db.commit()
        return user

    async def staff(self) -> "User":
        if not hasattr(self, "_staff"):
            self._staff = await self.user("admin")
        return self._staff

    async def seller(self) -> "User":
        seller = await self.user()
        await seller.post("/profile", {"name": "Sok Farm", "contact": "t.me/sokfarm"}, 200)
        await (await self.staff()).post(f"/staff/seller/{seller.id}/approve", {}, 200)
        return seller

    async def lot(self, seller: "User", publish: bool = True, **changes) -> dict:
        lot = await seller.post("/listings", LOT | changes, 201)
        if publish:
            await (await self.staff()).post(f"/staff/listing/{lot['id']}/approve", {}, 200)
        return lot

    async def reserved(self, **changes):
        """Return (seller, buyer, lot, offer) for a lot that one buyer reserved."""
        seller, buyer = await self.seller(), await self.user()
        lot = await self.lot(seller, **changes)
        offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": lot["total"]}, 201)
        await seller.post(f"/offers/{offer['id']}/accept", None, 200)
        return seller, buyer, lot, offer

    async def search(self, **params) -> list[dict]:
        res = await self.c.get("/api/listings", params=params)
        assert res.status_code == 200, res.text
        return res.json()["items"]

    async def events(self, target: str) -> list[Event]:
        async with SessionLocal() as db:
            return list(await db.scalars(select(Event).where(Event.target == target).order_by(Event.created_at)))


class User:
    def __init__(self, client: AsyncClient, token: str, id: str, phone: str):
        self.c, self.id, self.phone = client, id, phone
        self.token = token
        self.headers = {"Authorization": f"Bearer {token}"}

    async def call(self, method: str, path: str, expect: int, **kw):
        res = await self.c.request(method, f"/api{path}", headers=self.headers, **kw)
        assert res.status_code == expect, f"{method} {path}: {res.status_code} {res.text}"
        return res.json()

    async def post(self, path: str, body=None, expect: int = 200):
        return await self.call("POST", path, expect, json=body)

    async def get(self, path: str, expect: int = 200):
        return await self.call("GET", path, expect)

    async def thread(self, offer_id: str) -> dict:
        return next(t for t in (await self.get("/offers"))["items"] if t["id"] == offer_id)


@pytest.fixture
def world(client):
    return World(client)
