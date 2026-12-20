"""Accounts: OTP sign-in, rotating sessions, farm profile and personal blocks (FR-1, FR-2, FR-16)."""
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.core.config import get_settings
from app.core.deps import DB, STAFF, Me, Trader
from app.core.redis import hit, limit_ip
from app.core.security import access_token, close_session, open_session, rotate_session, start_otp, verify_otp
from app.models import Account, Event
from app.services.blocks import blocked_by
from app.services.events import record

router = APIRouter(tags=["accounts"])
COOKIE = "pfe_refresh"

Phone = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\+855[1-9]\d{7,8}$")]
Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class OtpIn(BaseModel):
    phone: Phone


class LoginIn(OtpIn):
    code: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^\d{6}$")]


class ProfileIn(BaseModel):
    name: Annotated[Line, Field(max_length=120)]
    contact: Annotated[Line, Field(max_length=200)]


def account_out(a: Account) -> dict:
    return {
        "id": a.id,
        "phone": a.phone,
        "name": a.name,
        "contact": a.contact,
        "role": a.role,
        "status": a.status,
        "telegram_linked": a.telegram is not None,
    }


def _set_cookie(response: Response, value: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE, value, max_age=s.REFRESH_DAYS * 86400, path="/api", httponly=True, secure=s.COOKIE_SECURE, samesite="strict"
    )


def _session_out(response: Response, account: Account, cookie: str) -> dict:
    _set_cookie(response, cookie)
    response.headers["Cache-Control"] = "no-store"
    return {
        "access_token": access_token(account.id),
        "token_type": "bearer",
        "expires_in": get_settings().ACCESS_MINUTES * 60,
        "account": account_out(account),
    }


@router.post("/otp", dependencies=[Depends(limit_ip("otp-ip", 30, 600))])
async def request_code(body: OtpIn):
    await start_otp(body.phone)
    return {"status": "sent", "expires_in": 300}


@router.post("/login", dependencies=[Depends(limit_ip("login", 60, 600))])
async def login(body: LoginIn, response: Response, db: DB):
    await verify_otp(body.phone, body.code)
    # Two first sign-ins may race; the unique phone decides and both read the same account.
    created = await db.scalar(
        insert(Account).values(phone=body.phone).on_conflict_do_nothing(index_elements=["phone"]).returning(Account.id)
    )
    if created:
        record(db, created, created, "registered", state="new")
    account = await db.scalar(select(Account).where(Account.phone == body.phone))
    cookie = await open_session(account.id)
    await db.commit()
    return _session_out(response, account, cookie)


@router.post("/refresh", dependencies=[Depends(limit_ip("refresh", 120, 600))])
async def refresh(request: Request, response: Response, db: DB):
    account_id, cookie = await rotate_session(request.cookies.get(COOKIE, ""))
    account = await db.get(Account, account_id)
    if not account:
        raise HTTPException(401, "Session expired. Sign in again.")
    return _session_out(response, account, cookie)


@router.post("/logout")
async def logout(request: Request, response: Response):
    await close_session(request.cookies.get(COOKIE, ""))
    response.delete_cookie(COOKIE, path="/api", httponly=True, secure=get_settings().COOKIE_SECURE, samesite="strict")
    return {"status": "signed_out"}


@router.get("/me")
async def me(account: Me, db: DB):
    out = account_out(account)
    if account.status == "rejected":
        last = await db.scalar(
            select(Event)
            .where(Event.target == account.id, Event.kind == "rejected")
            .order_by(Event.created_at.desc())
            .limit(1)
        )
        out["reason"] = last.body.get("reason") if last else None
    return out


@router.post("/profile")
async def submit_profile(body: ProfileIn, account: Trader, db: DB):
    account = await db.scalar(
        select(Account).where(Account.id == account.id).with_for_update().execution_options(populate_existing=True)
    )
    if account.status not in ("new", "rejected"):
        raise HTTPException(409, "This profile is already submitted")
    account.name, account.contact = body.name, body.contact
    account.role, account.status = "seller", "pending"
    record(db, account.id, account.id, "profile", state="pending")
    await db.commit()
    return account_out(account)


@router.post("/block/{account_id}")
async def block(account_id: str, me: Me, db: DB):
    await _set_block(db, me, account_id, True)
    return {"blocked": True}


@router.delete("/block/{account_id}")
async def unblock(account_id: str, me: Me, db: DB):
    await _set_block(db, me, account_id, False)
    return {"blocked": False}


async def _set_block(db: DB, me: Account, account_id: str, want: bool) -> None:
    await hit("block", me.id, 30, 3600)
    other = await db.get(Account, account_id)
    if not other:
        raise HTTPException(404, "Account not found")
    if other.id == me.id or other.role in STAFF:
        raise HTTPException(422, "This account cannot be blocked")
    if (other.id in await blocked_by(db, me.id)) != want:
        record(db, me.id, other.id, "block" if want else "unblock")
        await db.commit()
