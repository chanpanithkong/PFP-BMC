"""Audit trail, live signals and Telegram jobs (FR-11, FR-17, FR-18)."""
import logging

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.redis import rds
from app.models import Account, Event

log = logging.getLogger("pfe.events")
_pool: ArqRedis | None = None


async def queue() -> ArqRedis:
    global _pool
    if _pool is None:
        _pool = await create_pool(RedisSettings.from_dsn(get_settings().REDIS_URL))
    return _pool


async def close_queue() -> None:
    global _pool
    if _pool is not None:
        await _pool.aclose()
        _pool = None


def record(db: AsyncSession, actor: str | None, target: str, kind: str, **body) -> Event:
    """Add one history row to the caller's transaction. Transitions pass the resulting `state`."""
    event = Event(actor=actor, target=target, kind=kind, body=body)
    db.add(event)
    return event


async def enqueue(job: str, *args) -> None:
    try:
        await (await queue()).enqueue_job(job, *args)
    except (RedisError, OSError) as exc:
        # Work is already committed. The worker sweep picks up media that was never queued.
        log.warning("Job %s not queued: %s", job, type(exc).__name__)


async def notify(db: AsyncSession, kind: str, *account_ids: str) -> None:
    """Call after commit. Failures are logged only: a notice can never undo a trade.

    Jobs carry an account id and a notice kind, never documents, phone numbers or message text.
    """
    ids = {a for a in account_ids if a}
    linked = (await db.scalars(select(Account.id).where(Account.id.in_(ids), Account.telegram.is_not(None)))).all()
    for account_id in linked:
        await enqueue("send_telegram", account_id, kind)
    try:
        for account_id in ids:
            await rds.publish(f"live:{account_id}", "change")
    except (RedisError, OSError) as exc:
        log.warning("Live signal not sent: %s", type(exc).__name__)
