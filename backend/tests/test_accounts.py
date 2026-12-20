"""AT-1 Identity, AT-2 Farm verification, NFR-03 session controls."""
import asyncio
from datetime import datetime, timedelta, timezone

import jwt
import pytest

from app.core.config import Settings, get_settings

PHONE = "+85599000077"


async def sign_in(client, phone=PHONE):
    await client.post("/api/otp", json={"phone": phone})
    res = await client.post("/api/login", json={"phone": phone, "code": "123456"})
    assert res.status_code == 200
    return res


async def test_at1_one_phone_one_account_and_15_minute_token(client):
    first, second = await sign_in(client), await sign_in(client)
    assert first.json()["account"]["id"] == second.json()["account"]["id"]
    assert first.json()["expires_in"] == 900
    claims = jwt.decode(first.json()["access_token"], options={"verify_signature": False})
    assert claims["exp"] - claims["iat"] == 900


async def test_at1_sixth_invalid_code_fails_and_locks_even_the_right_code(client):
    await client.post("/api/otp", json={"phone": PHONE})
    codes = [(await client.post("/api/login", json={"phone": PHONE, "code": "000000"})).status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    assert (await client.post("/api/login", json={"phone": PHONE, "code": "123456"})).status_code == 429


async def test_at1_parallel_guesses_cannot_exceed_five_attempts(client):
    await client.post("/api/otp", json={"phone": PHONE})
    tries = [client.post("/api/login", json={"phone": PHONE, "code": f"00000{i}"}) for i in range(9)]
    codes = sorted(r.status_code for r in await asyncio.gather(*tries))
    assert codes == [401] * 5 + [429] * 4


async def test_at1_code_works_once(client):
    await sign_in(client)
    assert (await client.post("/api/login", json={"phone": PHONE, "code": "123456"})).status_code == 401


async def test_at1_rotated_refresh_cookie_cannot_be_replayed(client):
    old = (await sign_in(client)).cookies["pfe_refresh"]
    fresh = await client.post("/api/refresh")
    assert fresh.status_code == 200
    new = fresh.cookies["pfe_refresh"]
    assert new != old
    client.cookies.clear()
    assert (await client.post("/api/refresh", headers={"cookie": f"pfe_refresh={old}"})).status_code == 401
    # The replay ends the session, so a thief cannot keep the rotated cookie either.
    assert (await client.post("/api/refresh", headers={"cookie": f"pfe_refresh={new}"})).status_code == 401


async def test_refresh_cookie_flags_and_logout(client):
    res = await sign_in(client)
    cookie = res.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie and "path=/api" in cookie
    value = res.cookies["pfe_refresh"]
    assert (await client.post("/api/logout")).status_code == 200
    client.cookies.clear()
    assert (await client.post("/api/refresh", headers={"cookie": f"pfe_refresh={value}"})).status_code == 401


async def test_unsafe_settings_do_not_start(monkeypatch):
    monkeypatch.setenv("DEMO", "false")
    with pytest.raises(ValueError, match="COOKIE_SECURE"):
        Settings()
    monkeypatch.setenv("JWT_SECRET", "short")
    with pytest.raises(ValueError, match="JWT_SECRET"):
        Settings()


async def test_cross_origin_writes_are_rejected(client):
    body = {"phone": PHONE}
    assert (await client.post("/api/otp", json=body, headers={"origin": "https://evil.example"})).status_code == 403
    assert (await client.post("/api/otp", json=body, headers={"origin": "http://test"})).status_code == 200


async def test_invalid_expired_and_missing_tokens(client):
    assert (await client.get("/api/me")).status_code == 401
    assert (await client.get("/api/me", headers={"Authorization": "Bearer nonsense"})).status_code == 401
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    expired = jwt.encode({"sub": "x", "typ": "access", "exp": past}, get_settings().JWT_SECRET, algorithm="HS256")
    assert (await client.get("/api/me", headers={"Authorization": f"Bearer {expired}"})).status_code == 401


async def test_otp_is_throttled_and_real_numbers_need_a_gateway(client):
    codes = [(await client.post("/api/otp", json={"phone": PHONE})).status_code for _ in range(6)]
    assert codes == [200] * 5 + [429]
    assert (await client.post("/api/otp", json={"phone": "+85512345678"})).status_code == 503
    assert (await client.post("/api/otp", json={"phone": "012345678"})).status_code == 422


async def test_at2_profile_needs_staff_approval_for_the_badge(world):
    seller, staff = await world.user(), await world.user("moderator")
    out = await seller.post("/profile", {"name": "Sok Farm", "contact": "t.me/sok"})
    assert (out["role"], out["status"]) == ("seller", "pending")
    await seller.post(f"/staff/seller/{seller.id}/approve", {}, 403)
    queue = (await staff.get("/staff"))["queue"]["sellers"]
    assert [s["id"] for s in queue] == [seller.id]

    await staff.post(f"/staff/seller/{seller.id}/reject", {"reason": "Send the farm address"})
    me = await seller.get("/me")
    assert (me["status"], me["reason"]) == ("rejected", "Send the farm address")
    await seller.post("/profile", {"name": "Sok Farm", "contact": "t.me/sok"})
    await staff.post(f"/staff/seller/{seller.id}/approve", {})
    assert (await seller.get("/me"))["status"] == "approved"
    # Already decided, and an approved profile cannot be resubmitted.
    await staff.post(f"/staff/seller/{seller.id}/approve", {}, 409)
    await seller.post("/profile", {"name": "Other", "contact": "x"}, 409)


async def test_at2_public_badge_follows_staff_status(world):
    seller = await world.seller()
    lot = await world.lot(seller)
    public = (await world.c.get(f"/api/listings/{lot['id']}")).json()
    assert public["seller"]["verified"] is True
    assert "phone" not in str(public)
    assert public["seller"]["contact"] is None
