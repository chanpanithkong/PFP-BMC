"""Personal blocks and unresolved reports, both derived from append-only events (FR-16)."""
from sqlalchemy import exists, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from app.models import Event


async def blocked_by(db: AsyncSession, account_id: str) -> set[str]:
    """Accounts that `account_id` currently blocks. The latest event for each target wins."""
    rows = await db.execute(
        select(Event.target, Event.kind)
        .where(Event.actor == account_id, Event.kind.in_(("block", "unblock")))
        .order_by(Event.created_at)
    )
    state = {target: kind for target, kind in rows}
    return {target for target, kind in state.items() if kind == "block"}


async def either_blocks(db: AsyncSession, a: str, b: str) -> bool:
    return b in await blocked_by(db, a) or a in await blocked_by(db, b)


def open_reports():
    """Report events that staff have not resolved yet."""
    done = aliased(Event)
    return select(Event).where(
        Event.kind == "report",
        ~exists().where(done.kind == "report_resolved", done.target == Event.target, done.body["report"].astext == Event.id),
    )


async def disputed(db: AsyncSession, offer_id: str, lot_id: str) -> bool:
    """A participant reported the reserved lot, so the trade waits for human review (WF-01)."""
    query = open_reports().where(Event.target == lot_id, Event.body["dispute"].astext == offer_id)
    return await db.scalar(query.limit(1)) is not None
