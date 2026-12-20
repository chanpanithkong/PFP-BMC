"""Server-side account commands that the web API deliberately does not offer.

python manage.py admin +85512345678            create or promote an administrator
python manage.py telegram +85512345678 987654  link a chat id that operations verified ("-" unlinks)
"""
import asyncio
import re
import sys

from sqlalchemy import select

from app.core.database import SessionLocal, engine
from app.models import Account
from app.services.events import record


async def run(command: str, phone: str, *args: str) -> None:
    if not re.fullmatch(r"\+855[1-9]\d{7,8}", phone):
        sys.exit("The phone must look like +85512345678")
    async with SessionLocal() as db:
        account = await db.scalar(select(Account).where(Account.phone == phone).with_for_update())
        if command == "admin":
            if not account:
                account = Account(phone=phone, name="Administrator", role="admin")
                db.add(account)
                await db.flush()
            account.role = "admin"
            record(db, None, account.id, "role", state="admin")
        elif command == "telegram" and len(args) == 1:
            if not account:
                sys.exit("No account uses this phone")
            account.telegram = None if args[0] == "-" else args[0]
        else:
            sys.exit(__doc__)
        await db.commit()
    await engine.dispose()
    print("Done")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    asyncio.run(run(*sys.argv[1:]))
