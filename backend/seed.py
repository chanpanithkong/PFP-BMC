"""Demo accounts and lots. Runs only when DEMO=true and is safe to run again.

Lots are created and approved through the HTTP API, so the demo data obeys the same rules as real data.
"""
import asyncio
import io
import os
import sys

import httpx
from PIL import Image, ImageDraw
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.models import Account
from app.services.events import record

API = os.environ.get("API_URL", "http://api:8000")
STAFF = {"+85599000000": ("Demo administrator", "admin"), "+85599000003": ("Demo moderator", "moderator")}
SELLER, BUYER = "+85599000001", "+85599000002"

LOTS = [
    {
        "title": "ទាពូជខ្មែរ ២០ក្បាល / Twenty Khmer ducks", "species": "duck", "breed": "Khmer local duck", "age": 3, "kg": "1.80",
        "sex": "mixed", "quantity": 20, "vaccine": "Duck plague, June 2026", "lineage": "Own flock, second generation",
        "notes": "Raised on rice fields near the farm. Buyers can visit any morning.", "price": "2.00", "currency": "USD",
        "province": "battambang", "district": "Banan", "commune": "Kantueu Pir", "contact": "public",
    },
    {
        "title": "កូនជ្រូក ១០ក្បាល / Ten weaned piglets", "species": "pig", "breed": "Landrace cross", "age": 2, "kg": "12.00",
        "sex": "mixed", "quantity": 10, "vaccine": "Swine fever, first dose", "lineage": "Landrace boar, local sow",
        "notes": "Eating solid feed for two weeks.", "price": "180000", "currency": "KHR", "negotiable": True,
        "province": "kampong-cham", "district": "Kang Meas", "commune": "Peam Chi Kang",
    },
    {
        "title": "ពពែញី ៤ក្បាល / Four breeding goats", "species": "goat", "breed": "Boer cross", "age": 14, "kg": "32.50",
        "sex": "female", "quantity": 4, "vaccine": "Foot and mouth, May 2026", "lineage": "Boer sire",
        "notes": "Two have kidded once.", "price": "145.00", "currency": "USD", "negotiable": True,
        "province": "siem-reap", "district": "Puok", "commune": "Puok",
    },
    {
        "title": "គោក្រមុំ ១ក្បាល / One Brahman heifer", "species": "cattle", "breed": "Brahman cross", "age": 20, "kg": "285.00",
        "sex": "female", "quantity": 1, "vaccine": "Foot and mouth, April 2026", "lineage": "Brahman sire, Haryana dam",
        "notes": "High-value lot that waits for staff review.", "price": "1250.00", "currency": "USD",
        "province": "takeo", "district": "Bati", "commune": "Chambak",
    },
]  # fmt: skip


def certificate() -> bytes:
    img = Image.new("RGB", (900, 600), "white")
    draw = ImageDraw.Draw(img)
    draw.rectangle((20, 20, 880, 580), outline="black", width=3)
    draw.text((60, 60), "DEMO DOCUMENT - NOT A REAL CERTIFICATE", fill="black")
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


async def sign_in(client: httpx.AsyncClient, phone: str) -> dict:
    (await client.post("/api/otp", json={"phone": phone})).raise_for_status()
    res = await client.post("/api/login", json={"phone": phone, "code": "123456"})
    res.raise_for_status()
    client.cookies.clear()
    return {"headers": {"Authorization": f"Bearer {res.json()['access_token']}"}, "account": res.json()["account"]}


async def main() -> None:
    if not get_settings().DEMO:
        sys.exit("Refusing to seed: DEMO is not true")
    async with SessionLocal() as db:
        for phone, (name, role) in STAFF.items():
            if not await db.scalar(select(Account).where(Account.phone == phone)):
                account = Account(phone=phone, name=name, role=role)
                db.add(account)
                await db.flush()
                record(db, None, account.id, "role", state=role)
        await db.commit()
    await engine.dispose()

    async with httpx.AsyncClient(base_url=API, timeout=30) as client:
        admin = (await sign_in(client, "+85599000000"))["headers"]
        seller = await sign_in(client, SELLER)
        await sign_in(client, BUYER)
        if seller["account"]["status"] == "new":
            body = {"name": "កសិដ្ឋាន សុខ / Sok Family Farm", "contact": "Telegram: @sokfarm_demo"}
            (await client.post("/api/profile", json=body, headers=seller["headers"])).raise_for_status()
            path = f"/api/staff/seller/{seller['account']['id']}/approve"
            (await client.post(path, json={}, headers=admin)).raise_for_status()
        mine = (await client.get("/api/listings/mine", headers=seller["headers"])).json()["items"]
        have = {lot["title"] for lot in mine}
        for i, lot in enumerate(LOTS):
            if lot["title"] in have:
                continue
            # The goats carry a certificate, so one demo lot shows the documents badge.
            if lot["species"] == "goat":
                res = await client.post(
                    "/api/upload", data={"kind": "certificate"}, files={"file": ("c.png", certificate(), "image/png")}, headers=seller["headers"]
                )
                res.raise_for_status()
                lot["certificate"] = res.json()["id"]
                for _ in range(60):
                    if (await client.get(f"/api/media/{lot['certificate']}", headers=seller["headers"])).status_code != 202:
                        break
                    await asyncio.sleep(0.5)
            res = await client.post("/api/listings", json=lot, headers=seller["headers"])
            res.raise_for_status()
            if i < 3:
                decision = {"certificate_reviewed": "certificate" in lot}
                path = f"/api/staff/listing/{res.json()['id']}/approve"
                (await client.post(path, json=decision, headers=admin)).raise_for_status()
    print("Demo data is ready")


if __name__ == "__main__":
    asyncio.run(main())
