"""Authenticated change signals (FR-11). Clients reload /api/offers when a signal arrives."""
import asyncio
import contextlib
import time

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

from app.core.config import get_settings
from app.core.redis import rds
from app.core.security import read_token

router = APIRouter()


@router.websocket("/ws")
async def live(ws: WebSocket):
    origin = ws.headers.get("origin")
    if origin and origin.rstrip("/") not in get_settings().origins:
        await ws.close(4403)
        return
    await ws.accept()
    try:
        # The token arrives in the first frame so that it never appears in a URL or access log.
        first = await asyncio.wait_for(ws.receive_json(), timeout=5)
        claims = read_token(str(first.get("token", "")) if isinstance(first, dict) else "")
    except (HTTPException, asyncio.TimeoutError, ValueError, KeyError):
        await ws.close(4401)
        return
    except WebSocketDisconnect:
        return

    async with rds.pubsub() as channel:
        await channel.subscribe(f"live:{claims['sub']}")
        await ws.send_json({"type": "ready"})

        async def forward() -> None:
            async for item in channel.listen():
                if item["type"] == "message":
                    await ws.send_json({"type": "change"})

        async def watch() -> None:
            while True:
                await ws.receive_text()

        tasks = [asyncio.create_task(forward()), asyncio.create_task(watch())]
        # The socket ends with its token; the client reconnects with a fresh one.
        await asyncio.wait(tasks, timeout=max(claims["exp"] - time.time(), 0), return_when=asyncio.FIRST_COMPLETED)
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    with contextlib.suppress(RuntimeError):  # already closed by the client
        await ws.close(4401)
