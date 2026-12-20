"""OTP challenges, access tokens and rotating refresh sessions (FR-1)."""
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
import jwt
from fastapi import HTTPException

from app.core.config import get_settings
from app.core.redis import hit, rds

log = logging.getLogger("pfe.security")
OTP_SECONDS = 300
OTP_ATTEMPTS = 5
DEMO_PREFIX = "+855990000"
DEMO_CODE = "123456"


def _digest(value: str) -> str:
    return hmac.new(get_settings().JWT_SECRET.encode(), value.encode(), hashlib.sha256).hexdigest()


async def _send_code(phone: str, code: str) -> None:
    s = get_settings()
    if not s.SMS_WEBHOOK_URL:
        raise HTTPException(503, "SMS gateway is not configured")
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(
                s.SMS_WEBHOOK_URL,
                json={"to": phone, "text": f"Pet & Farm Exchange code: {code}"},
                headers={"Authorization": f"Bearer {s.SMS_WEBHOOK_TOKEN}"},
            )
            res.raise_for_status()
    except httpx.HTTPError as exc:
        log.warning("SMS gateway failed: %s", type(exc).__name__)
        raise HTTPException(503, "SMS gateway is unavailable") from exc


async def start_otp(phone: str) -> None:
    await hit("otp-phone", phone, 5, 600)
    demo = get_settings().DEMO and phone.startswith(DEMO_PREFIX)
    code = DEMO_CODE if demo else f"{secrets.randbelow(10**6):06d}"
    if not demo:
        await _send_code(phone, code)
    async with rds.pipeline(transaction=True) as pipe:
        pipe.delete(f"otp:{phone}")
        pipe.hset(f"otp:{phone}", mapping={"digest": _digest(phone + code), "attempts": 0})
        pipe.expire(f"otp:{phone}", OTP_SECONDS)
        await pipe.execute()


# Counting and consuming must be one step, or parallel guesses could share an attempt.
_VERIFY = """
local digest = redis.call('HGET', KEYS[1], 'digest')
if not digest then return 'missing' end
if redis.call('HINCRBY', KEYS[1], 'attempts', 1) > tonumber(ARGV[2]) then return 'locked' end
if digest ~= ARGV[1] then return 'wrong' end
redis.call('DEL', KEYS[1])
return 'ok'
"""


async def verify_otp(phone: str, code: str) -> None:
    result = await rds.eval(_VERIFY, 1, f"otp:{phone}", _digest(phone + code), OTP_ATTEMPTS)
    if result == "locked":
        raise HTTPException(429, "Too many wrong codes. Request a new code later.")
    if result != "ok":
        raise HTTPException(401, "Invalid or expired code")


def access_token(account_id: str) -> str:
    now = datetime.now(timezone.utc)
    claims = {"sub": account_id, "typ": "access", "iat": now, "exp": now + timedelta(minutes=get_settings().ACCESS_MINUTES)}
    return jwt.encode(claims, get_settings().JWT_SECRET, algorithm="HS256")


def read_token(token: str) -> dict:
    try:
        claims = jwt.decode(token, get_settings().JWT_SECRET, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError as exc:
        raise HTTPException(401, "Invalid or expired session") from exc
    if claims.get("typ") != "access":
        raise HTTPException(401, "Invalid or expired session")
    return claims


async def open_session(account_id: str) -> str:
    sid, secret = uuid.uuid4().hex, secrets.token_urlsafe(32)
    key = f"session:{sid}"
    async with rds.pipeline(transaction=True) as pipe:
        pipe.hset(key, mapping={"account": account_id, "digest": _digest(secret)})
        pipe.expire(key, get_settings().REFRESH_DAYS * 86400)
        await pipe.execute()
    return f"{sid}.{secret}"


# A cookie that was already rotated is a replay: end the whole session, not just this request.
_ROTATE = """
local digest = redis.call('HGET', KEYS[1], 'digest')
if not digest then return false end
if digest ~= ARGV[1] then redis.call('DEL', KEYS[1]) return false end
redis.call('HSET', KEYS[1], 'digest', ARGV[2])
redis.call('EXPIRE', KEYS[1], ARGV[3])
return redis.call('HGET', KEYS[1], 'account')
"""


async def rotate_session(cookie: str) -> tuple[str, str]:
    sid, _, secret = cookie.partition(".")
    fresh = secrets.token_urlsafe(32)
    account = await rds.eval(
        _ROTATE, 1, f"session:{sid}", _digest(secret), _digest(fresh), get_settings().REFRESH_DAYS * 86400
    )
    if not account:
        raise HTTPException(401, "Session expired. Sign in again.")
    return account, f"{sid}.{fresh}"


async def close_session(cookie: str) -> None:
    """Ends the session only for the holder of its current cookie."""
    sid, _, secret = cookie.partition(".")
    if await rds.hget(f"session:{sid}", "digest") == _digest(secret):
        await rds.delete(f"session:{sid}")
