"""AT-11 Messaging, AT-16 Trust, AT-17 Notifications, AT-18 Operations."""
import asyncio
import json
import subprocess
import sys
from datetime import timezone

import pytest
import uvicorn
import websockets
from arq import Retry
from redis.exceptions import ConnectionError as RedisDown
from sqlalchemy import text, update
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.main import app
from app.models import Account
from app.services import events
from app.worker import send_telegram


async def talk(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller, negotiable=True)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "30"}, 201)
    return seller, buyer, lot, offer


async def test_at11_chat_is_private_and_persists(world):
    seller, buyer, lot, offer = await talk(world)
    stranger, staff = await world.user(), await world.staff()
    path = f"/offers/{offer['id']}/message"
    await buyer.post(path, {"text": "ទានៅមានសុខភាពល្អទេ?"})
    await seller.post(path, {"text": "Yes, come and see"})
    await stranger.post(path, {"text": "hi"}, 404)
    await staff.post(path, {"text": "hi"}, 403)
    await staff.get("/offers", 403)
    assert (await stranger.get("/offers"))["items"] == []
    texts = [e["body"]["text"] for e in (await buyer.thread(offer["id"]))["events"] if e["kind"] == "message"]
    assert texts == ["ទានៅមានសុខភាពល្អទេ?", "Yes, come and see"]


async def test_at11_blocking_stops_messages(world):
    seller, buyer, lot, offer = await talk(world)
    path = f"/offers/{offer['id']}/message"
    await buyer.post(f"/block/{seller.id}")
    for user in (seller, buyer):
        await user.post(path, {"text": "hello"}, 403)
    assert (await buyer.thread(offer["id"]))["blocked"] is True
    await buyer.call("DELETE", f"/block/{seller.id}", 200)
    await seller.post(path, {"text": "hello"})


@pytest.fixture
async def server():
    """A real socket server: the in-process test transport does not speak WebSocket."""
    srv = uvicorn.Server(uvicorn.Config(app, port=0, lifespan="off", log_level="warning"))
    task = asyncio.create_task(srv.serve())
    while not srv.started:
        await asyncio.sleep(0.01)
    yield f"ws://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}/api/ws"
    srv.should_exit = True
    await task


async def test_at11_live_signal_and_socket_authentication(world, server):
    seller, buyer, lot, offer = await talk(world)
    async with websockets.connect(server, origin="http://test") as ws:
        await ws.send(json.dumps({"token": seller.token}))
        assert json.loads(await ws.recv()) == {"type": "ready"}
        await buyer.post(f"/offers/{offer['id']}/message", {"text": "secret words"})
        # The signal says only that something changed.
        assert json.loads(await asyncio.wait_for(ws.recv(), 3)) == {"type": "change"}
    async with websockets.connect(server) as ws:
        await ws.send(json.dumps({"token": "bad"}))
        with pytest.raises(websockets.ConnectionClosed) as closed:
            await ws.recv()
        assert closed.value.rcvd.code == 4401
    with pytest.raises(websockets.InvalidStatus):
        await websockets.connect(server, origin="https://evil.example")


async def test_at16_reports_are_for_staff_only(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    assert (await world.c.post(f"/api/report/{lot['id']}", json={"reason": "Bad"})).status_code == 401
    out = await buyer.post(f"/report/{lot['id']}", {"reason": "This looks like wildlife"}, 201)
    assert out["paused"] is False
    await buyer.get("/staff", 403)
    assert "wildlife" not in str((await world.c.get(f"/api/listings/{lot['id']}")).json())
    reports = (await (await world.user("moderator")).get("/staff"))["reports"]
    assert [r["reason"] for r in reports] == ["This looks like wildlife"]


async def test_at16_blocked_party_cannot_open_a_negotiation(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    await seller.post(f"/block/{buyer.id}")
    await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 403)
    await seller.post(f"/block/{seller.id}", None, 422)
    await seller.post("/block/nobody", None, 404)


async def link(user, chat="5550001"):
    async with SessionLocal() as db:
        await db.execute(update(Account).where(Account.id == user.id).values(telegram=chat))
        await db.commit()


async def test_at17_jobs_carry_no_private_data_and_need_a_linked_account(world):
    seller, buyer = await world.seller(), await world.user()
    await link(seller)
    lot = await world.lot(seller)  # approval
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 201)  # offer
    await buyer.post(f"/offers/{offer['id']}/message", {"text": "call +85512345678"})  # chat
    jobs = [j for j in await (await events.queue()).queued_jobs() if j.function == "send_telegram"]
    assert {j.args for j in jobs} == {(seller.id, "approval"), (seller.id, "offer"), (seller.id, "message")}


async def test_at17_delivery_failure_cannot_undo_a_trade(world, monkeypatch):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    await link(seller)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 201)

    async def down():
        raise RedisDown("queue is down")

    monkeypatch.setattr(events, "queue", down)
    assert (await seller.post(f"/offers/{offer['id']}/accept"))["status"] == "reserved"


async def test_at17_telegram_retries_then_leaves_the_trade_alone(world, monkeypatch):
    user = await world.user()
    assert await send_telegram({"job_try": 1}, user.id, "offer") == "disabled"
    await link(user)
    monkeypatch.setattr(get_settings(), "TELEGRAM_BOT_TOKEN", "1:x")
    sent = []

    class Reply:
        status_code, is_success = 503, False

    async def post(self, url, json):
        sent.append(json)
        return Reply()

    monkeypatch.setattr("app.worker.httpx.AsyncClient.post", post)
    with pytest.raises(Retry):
        await send_telegram({"job_try": 1}, user.id, "offer")
    assert sent[0]["chat_id"] == "5550001" and "+855" not in sent[0]["text"]


async def test_at18_every_transition_is_audited(world):
    seller, buyer, lot, offer = await world.reserved()
    staff = await world.staff()
    await buyer.post(f"/offers/{offer['id']}/message", {"text": "private words"})
    for user in (buyer, seller):
        await user.post(f"/offers/{offer['id']}/confirm")
    states = [(e.kind, e.body["state"], e.actor) for e in await world.events(lot["id"])]
    assert states == [
        ("submitted", "pending", seller.id),
        ("approved", "available", staff.id),
        ("reserved", "reserved", seller.id),
        ("sold", "sold", seller.id),
    ]
    assert all(e.created_at.utcoffset() == timezone.utc.utcoffset(None) for e in await world.events(lot["id"]))
    log = (await staff.get("/staff/events"))["items"]
    assert "private words" not in str(log)
    assert all(row["state"] for row in log if row["kind"] not in ("report", "report_resolved"))


async def test_at18_history_is_append_only(world):
    await world.user()
    for statement in ("UPDATE event SET kind = 'x'", "DELETE FROM event"):
        async with SessionLocal() as db:
            with pytest.raises(DBAPIError, match="cannot be changed"):
                await db.execute(text(statement))


async def test_at18_metrics_convert_before_adding(world):
    for changes in ({}, {"currency": "KHR", "price": "8200"}):
        seller, buyer, lot, offer = await world.reserved(**changes)
        for user in (buyer, seller):
            await user.post(f"/offers/{offer['id']}/confirm")
    counts = (await (await world.staff()).get("/staff"))["counts"]
    assert (counts["sold_lots"], counts["sold_usd"]) == (2, "80.00")
    assert counts["trend"][-1]["sold"] == 2 and len(counts["trend"]) == 30
    for path in ("/staff", "/staff/events", "/staff/accounts"):
        await buyer.get(path, 403)


async def test_only_admin_provisions_staff(world):
    admin, moderator, user = await world.staff(), await world.user("moderator"), await world.user()
    await moderator.post(f"/staff/account/{user.id}/promote", {}, 403)
    await moderator.get("/staff/accounts", 403)
    assert (await admin.post(f"/staff/account/{user.id}/promote", {}))["role"] == "moderator"
    await user.get("/staff")
    assert (await admin.post(f"/staff/account/{user.id}/demote", {}))["role"] == "buyer"
    await user.get("/staff", 403)
    await admin.post(f"/staff/account/{admin.id}/demote", {}, 403)


async def test_staff_cannot_decide_on_their_own_lot(world):
    seller = await world.seller()
    lot = await world.lot(seller, publish=False)
    await (await world.staff()).post(f"/staff/account/{seller.id}/promote", {})
    await seller.post(f"/staff/listing/{lot['id']}/approve", {}, 403)


async def test_health_is_separate_from_readiness(client):
    assert (await client.get("/health")).status_code == 200
    ready = await client.get("/ready")  # object storage is unreachable in tests
    assert ready.status_code == 503
    assert ready.json() == {"status": "not_ready", "database": "ok", "redis": "ok", "storage": "down"}


def test_models_match_the_migration():
    subprocess.run([sys.executable, "-m", "alembic", "check"], check=True, capture_output=True)
