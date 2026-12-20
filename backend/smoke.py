"""End-to-end check through the proxy of a running, seeded demo stack: real worker, MinIO, Redis and WebSocket.

It creates lots and accounts, so use it on an isolated demo only.
"""
import asyncio
import io
import json
import os

import httpx
import websockets
from PIL import Image

BASE = os.environ.get("BASE_URL", "http://proxy")
ORIGIN = os.environ.get("PUBLIC_ORIGINS", "http://localhost:8084").split(",")[0]


def check(name: str, ok: bool, detail: object = "") -> None:
    print(("PASS " if ok else "FAIL ") + name, "" if ok else detail)
    if not ok:
        raise SystemExit(1)


def photo() -> bytes:
    exif = Image.Exif()
    exif.get_ifd(0x8825).update({1: "N", 2: (11.0, 33.0, 0.0)})
    out = io.BytesIO()
    Image.new("RGB", (2400, 1800), (120, 150, 90)).save(out, "JPEG", exif=exif)
    return out.getvalue()


async def main() -> None:
    async with httpx.AsyncClient(base_url=BASE, timeout=30, headers={"Origin": ORIGIN}) as c:

        async def sign_in(phone: str) -> dict:
            res = await c.post("/api/otp", json={"phone": phone})
            check(f"code for {phone}", res.status_code == 200, res.text)
            res = await c.post("/api/login", json={"phone": phone, "code": "123456"})
            c.cookies.clear()
            return {"Authorization": f"Bearer {res.json()['access_token']}"}

        async def call(method: str, path: str, who: dict | None = None, **kw) -> httpx.Response:
            return await c.request(method, f"/api{path}", headers=who, **kw)

        async def released(media: str, who: dict) -> httpx.Response:
            for _ in range(60):
                res = await call("GET", f"/media/{media}", who)
                if res.status_code != 202:
                    return res
                await asyncio.sleep(0.5)
            raise SystemExit("FAIL the worker did not inspect the file")

        health, ready = await c.get("/health"), await c.get("/ready")
        check("health and readiness", (health.status_code, ready.status_code) == (200, 200), ready.text)
        for path in ("/", "/sell", "/trades", "/admin", "/admin/login", "/admin/queue"):
            check(f"page {path}", (await c.get(path)).status_code == 200)

        admin, seller = await sign_in("+85599000000"), await sign_in("+85599000001")
        buyers = [await sign_in("+85599000002"), await sign_in("+85599000004")]

        up = await call("POST", "/upload", seller, data={"kind": "photo"}, files={"file": ("a.jpg", photo(), "image/jpeg")})
        media = up.json()["id"]
        clean = Image.open(io.BytesIO((await released(media, seller)).content))
        check("photo derivative", max(clean.size) == 1600 and not dict(clean.getexif()), clean.size)
        bad = await call("POST", "/upload", seller, data={"kind": "photo"}, files={"file": ("a.jpg", b"<html>", "image/jpeg")})
        check("spoofed file refused", bad.status_code == 422)

        lot = {
            "title": "Smoke test ducks", "species": "duck", "breed": "Local", "age": 2, "kg": "1.5", "sex": "mixed", "quantity": 20,
            "price": "2.00", "currency": "USD", "province": "battambang", "district": "Banan", "commune": "Kantueu Pir", "photo": media,
        }  # fmt: skip
        lot_id = (await call("POST", "/listings", seller, json=lot)).json()["id"]
        check("hidden before review", (await call("GET", f"/listings/{lot_id}")).status_code == 404)
        check("approved", (await call("POST", f"/staff/listing/{lot_id}/approve", admin, json={})).status_code == 200)
        check("public photo", (await call("GET", f"/media/{media}")).status_code == 200)

        async with websockets.connect(BASE.replace("http", "ws") + "/api/ws", origin=ORIGIN) as ws:
            await ws.send(json.dumps({"token": seller["Authorization"].split()[1]}))
            check("live channel", json.loads(await asyncio.wait_for(ws.recv(), 5)) == {"type": "ready"})
            offers = [(await call("POST", f"/listings/{lot_id}/offers", b, json={"amount": "40.00"})).json()["id"] for b in buyers]
            check("live signal", json.loads(await asyncio.wait_for(ws.recv(), 5)) == {"type": "change"})

        race = await asyncio.gather(*(call("POST", f"/offers/{o}/accept", seller) for o in offers))
        check("one winner in the race", sorted(r.status_code for r in race) == [200, 409], [r.text for r in race])
        win = 0 if race[0].status_code == 200 else 1
        offer, buyer = offers[win], buyers[win]
        receipt = await call("POST", f"/offers/{offer}/receipt", buyer, files={"file": ("r.jpg", photo(), "image/jpeg")})
        rid = receipt.json()["events"][-1]["body"]["media"]
        check("receipt shared with the seller", (await released(rid, seller)).status_code == 200)
        check("receipt private", (await call("GET", f"/media/{rid}", buyers[1 - win])).status_code == 404)
        states = [(await call("POST", f"/offers/{offer}/confirm", who)).json()["status"] for who in (buyer, seller)]
        check("two confirmations", states == ["reserved", "sold"], states)
        ratings = [(await call("POST", f"/offers/{offer}/review", buyer, json={"rating": 5})).status_code for _ in range(2)]
        check("one rating each", ratings == [200, 409], ratings)
        cross = await c.post("/api/otp", json={"phone": "+85599000002"}, headers={"Origin": "https://evil.example"})
        check("cross-origin write refused", cross.status_code == 403)
    print("All smoke checks passed")


if __name__ == "__main__":
    asyncio.run(main())
