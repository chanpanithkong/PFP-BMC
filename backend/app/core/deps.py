from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.core.security import read_token
from app.models import Account

DB = Annotated[AsyncSession, Depends(get_db)]
STAFF = {"moderator", "admin"}


async def optional_account(request: Request, db: DB) -> Account | None:
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not token:
        return None
    account = await db.get(Account, read_token(token)["sub"])
    if not account:
        raise HTTPException(401, "Invalid or expired session")
    return account


Viewer = Annotated[Account | None, Depends(optional_account)]


async def current_account(viewer: Viewer) -> Account:
    if not viewer:
        raise HTTPException(401, "Sign in to continue")
    return viewer


Me = Annotated[Account, Depends(current_account)]


async def trader(me: Me) -> Account:
    if me.role in STAFF:
        raise HTTPException(403, "Staff accounts cannot trade")
    return me


async def staff(me: Me) -> Account:
    if me.role not in STAFF:
        raise HTTPException(403, "Staff only")
    return me


async def admin(me: Me) -> Account:
    if me.role != "admin":
        raise HTTPException(403, "Administrators only")
    return me


Trader = Annotated[Account, Depends(trader)]
Staff = Annotated[Account, Depends(staff)]
Admin = Annotated[Account, Depends(admin)]
