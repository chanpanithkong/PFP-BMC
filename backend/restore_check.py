"""NFR-04: compares a restored backup with the counts saved beside it and opens its private files."""
import asyncio
import sys
from pathlib import Path

from sqlalchemy import select, text

from app.core.database import SessionLocal, engine
from app.models import Media
from app.services.storage import storage


async def main() -> None:
    latest = sorted(p for p in Path("/backups").iterdir() if p.name.endswith("Z"))[-1]
    expected = dict(line.split() for line in (latest / "counts.txt").read_text().splitlines())
    failed = len(expected) != 5
    async with SessionLocal() as db:
        for table, count in expected.items():
            found = await db.scalar(text(f'select count(*) from "{table}"'))  # names come from our own backup script
            # Rows are never deleted, and the dump starts just after the count.
            ok = found >= int(count)
            failed |= not ok
            print(f"{table}: {found} restored, {count} when the backup began {'ok' if ok else 'MISSING ROWS'}")
        files = (await db.scalars(select(Media).where(Media.ready).order_by(Media.created_at.desc()).limit(20))).all()
    await engine.dispose()
    for media in files:
        body = await storage.get(media.id)
        if not body:
            failed = True
            print(f"EMPTY FILE {media.id}")
    print(f"private files opened: {len(files)}")
    if failed or not files:
        sys.exit("Restore check failed")
    print(f"Restore check passed for {latest.name}")


if __name__ == "__main__":
    asyncio.run(main())
