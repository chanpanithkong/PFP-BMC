"""ARQ worker: media inspection, Telegram notices and the 30-day listing timeout."""
import asyncio
import logging
from datetime import timedelta

import httpx
from arq import Retry, cron
from arq.connections import RedisSettings
from minio.error import S3Error
from sqlalchemy import select

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.models import Account, Listing, Media, now
from app.services.events import close_queue, notify, record
from app.services.lots import close_open_offers
from app.services.media import Refused, inspect_image, inspect_video
from app.services.storage import storage

log = logging.getLogger("pfe.worker")

NOTICES = {
    "approval": "A review decision was made on your profile or lot.\nមានការសម្រេចលើប្រវត្តិរូប ឬឡូត៍របស់អ្នក។",
    "offer": "There is an update to one of your offers.\nមានបច្ចុប្បន្នភាពលើសំណើតម្លៃរបស់អ្នក។",
    "message": "You have a new message.\nអ្នកមានសារថ្មី។",
    "trade": "There is an update to one of your trades.\nមានបច្ចុប្បន្នភាពលើការជួញដូររបស់អ្នក។",
}


async def process_media(ctx: dict, media_id: str) -> str:
    """Decode the quarantined original and release a clean derivative, or refuse it."""
    async with SessionLocal() as db:
        # The row lock stops the sweep and a queued job from working on the same file.
        media = await db.scalar(select(Media).where(Media.id == media_id).with_for_update(skip_locked=True))
        if not media or media.ready or media.error:
            return "skipped"
        try:
            raw = await storage.get(f"raw/{media.id}")
        except S3Error as exc:
            if exc.code != "NoSuchKey":
                raise
            media.error = "The upload did not complete"
            await db.commit()
            return "missing"
        try:
            body, mime = await asyncio.to_thread(inspect_video if media.kind == "video" else inspect_image, raw)
            await storage.put(media.id, body, mime)
            media.mime, media.ready = mime, True
        except Refused as exc:
            media.error = str(exc)
        await db.commit()
        await storage.delete(f"raw/{media.id}")
        return "ready" if media.ready else "refused"


async def sweep_media(ctx: dict) -> None:
    """Pick up uploads whose job was lost, for example while Redis restarted."""
    async with SessionLocal() as db:
        stale = select(Media.id).where(
            Media.ready.is_(False), Media.error.is_(None), Media.created_at < now() - timedelta(minutes=5)
        )
        ids = (await db.scalars(stale.limit(20))).all()
    for media_id in ids:
        await process_media(ctx, media_id)


async def send_telegram(ctx: dict, account_id: str, kind: str) -> str:
    token = get_settings().TELEGRAM_BOT_TOKEN
    async with SessionLocal() as db:
        account = await db.get(Account, account_id)
    if not token or not account or not account.telegram:
        return "disabled"
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            res = await client.post(
                f"https://api.telegram.org/bot{token}/sendMessage", json={"chat_id": account.telegram, "text": NOTICES[kind]}
            )
    except httpx.HTTPError as exc:
        # Log the type only: the request URL contains the bot token.
        log.warning("Telegram unreachable: %s", type(exc).__name__)
        raise Retry(defer=ctx["job_try"] * 30) from None
    if res.status_code == 429 or res.status_code >= 500:
        raise Retry(defer=ctx["job_try"] * 30)
    return "sent" if res.is_success else "refused"


async def expire_listings(ctx: dict) -> int:
    count = 0
    while True:
        async with SessionLocal() as db:
            lot = await db.scalar(
                select(Listing)
                .where(Listing.status == "available", Listing.expires_at <= now())
                .limit(1)
                .with_for_update(skip_locked=True)
            )
            if not lot:
                return count
            lot.status = "expired"
            record(db, None, lot.id, "expired", state="expired")
            buyers = await close_open_offers(db, lot.id, None, "lot_unavailable")
            await db.commit()
            await notify(db, "offer", *buyers)
            count += 1


async def startup(ctx: dict) -> None:
    # httpx logs full request URLs at INFO, which would expose the bot token.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    await storage.ensure()


async def shutdown(ctx: dict) -> None:
    await close_queue()
    await engine.dispose()


class WorkerSettings:
    functions = [process_media, send_telegram]
    cron_jobs = [
        cron(expire_listings, minute=set(range(0, 60, 5)), run_at_startup=True),
        cron(sweep_media, minute=set(range(2, 60, 5)), timeout=1200),
    ]
    redis_settings = RedisSettings.from_dsn(get_settings().REDIS_URL)
    on_startup = startup
    on_shutdown = shutdown
    max_jobs = 4
    max_tries = 5
    job_timeout = 300
    health_check_interval = 30
