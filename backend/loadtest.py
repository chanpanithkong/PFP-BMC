"""NFR-01: 100 readers search 10,000 available lots. Runs only in the throwaway stack of docker-compose.test.yml.

`prepare` builds an empty database called pfe_load and fills it. `run` sends the searches and prints the result.
LOAD_SECONDS=300 is the formal run in the SRS.
"""
import asyncio
import json
import os
import random
import sys
import time
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from urllib.parse import urlencode

READERS, LOTS = 100, 10_000
SECONDS = int(os.environ.get("LOAD_SECONDS", "60"))
# Seconds a reader looks at a page before the next search. 0 sends back-to-back searches and measures raw capacity.
PAUSE = float(os.environ.get("LOAD_PAUSE", "1"))
DISTRICTS = ["Banan", "Puok", "Bati", "Kang Meas", "Chhuk", "Tram Kak", "Sangkae", "Prey Nob"]


async def prepare() -> None:
    import asyncpg
    from sqlalchemy import insert, text

    from app.core.config import get_settings
    from app.core.database import SessionLocal, engine
    from app.models import Account, Listing, now
    from app.services.policy import PROVINCES, SPECIES, normalise
    from app.services.pricing import both

    url = get_settings().DATABASE_URL.replace("+asyncpg", "")
    if not url.endswith("/pfe_load"):
        sys.exit("Refusing to run: the load test needs its own database, pfe_load")
    conn = await asyncpg.connect(url.removesuffix("pfe_load") + "postgres")
    await conn.execute("DROP DATABASE IF EXISTS pfe_load WITH (FORCE)")
    await conn.execute("CREATE DATABASE pfe_load TEMPLATE template0")
    await conn.close()
    migrate = await asyncio.create_subprocess_exec(sys.executable, "-m", "alembic", "upgrade", "head")
    if await migrate.wait():
        sys.exit("Migration failed")

    rnd, rate, start = random.Random(1), Decimal(4100), now()
    async with SessionLocal() as db:
        sellers = [
            Account(phone=f"+8557{i:07d}", name=f"Farm {i}", role="seller", status="approved" if i % 3 else "pending")
            for i in range(500)
        ]
        db.add_all(sellers)
        await db.flush()
        rows = []
        for i in range(LOTS + 2000):
            species, province = rnd.choice(list(SPECIES)), rnd.choice(list(PROVINCES))
            district, quantity, price = rnd.choice(DISTRICTS), rnd.randint(1, 60), Decimal(rnd.randint(200, 90_000)) / 100
            title = f"{SPECIES[species][1]} {quantity}ក្បាល / {quantity} {SPECIES[species][0]} lot {i}"
            notes = " ".join(rnd.choice(["healthy", "raised", "rice", "field", "feed", "visit", "morning", "village"]) for _ in range(40))
            words = [title, "Local cross", *SPECIES[species], *PROVINCES[province], district, "Commune", notes]
            when = start - timedelta(minutes=i)
            rows.append(
                dict(
                    owner=rnd.choice(sellers).id, species=species, province=province, district=district, commune="Commune",
                    status="available" if i < LOTS else rnd.choice(["sold", "pending", "expired"]), certified=i % 5 == 0,
                    search=normalise(" ".join(words)), total=price * quantity, usd=price * quantity, rate=rate,
                    published_at=when, expires_at=start + timedelta(days=30),
                    data=dict(
                        title=title, breed="Local cross", age=8, kg="20.00", sex="mixed", quantity=quantity, vaccine="Recorded",
                        lineage="Local", notes=notes, price=str(price), currency="USD", negotiable=True, contact="private",
                        unit=both(price, "USD", rate), flags=[],
                    ),
                )
            )  # fmt: skip
        for i in range(0, len(rows), 1000):
            await db.execute(insert(Listing), rows[i : i + 1000])
        await db.commit()
    async with engine.connect() as raw:
        raw = await raw.execution_options(isolation_level="AUTOCOMMIT")
        await raw.execute(text("ANALYZE"))
        for label, where in {
            "newest first": "",
            "word + province": " AND search LIKE '%goats%' AND province = 'takeo'",
            "rare word": " AND search LIKE '%lot 4321%'",
        }.items():
            plan = await raw.execute(
                text(
                    "EXPLAIN (ANALYZE, COSTS OFF) SELECT l.*, a.* FROM listing l JOIN account a ON a.id = l.owner "
                    f"WHERE l.status = 'available' AND l.expires_at > now(){where} ORDER BY l.published_at DESC, l.id LIMIT 25"
                )
            )
            print(f"\nQuery plan, {label}:\n" + "\n".join(f"  {r[0]}" for r in plan))
    await engine.dispose()


def query(rnd: random.Random) -> str:
    from app.services.policy import PROVINCES, SPECIES

    pick = rnd.random()
    if pick < 0.2:
        params = {}
    elif pick < 0.45:
        params = {"q": rnd.choice([rnd.choice(v) for v in SPECIES.values()])}
    elif pick < 0.65:
        params = {"species": rnd.choice(list(SPECIES)), "province": rnd.choice(list(PROVINCES))}
    elif pick < 0.8:
        params = {"province": rnd.choice(list(PROVINCES)), "district": rnd.choice(DISTRICTS), "high": 900, "verified": "true"}
    elif pick < 0.9:
        params = {"q": f"lot {rnd.randint(0, LOTS)}"}
    else:
        params = {"certified": "true", "offset": rnd.randint(1, 20) * 24}
    return "/api/listings?" + urlencode(params)


async def reader(n: int, stop: float, times: list[float], results: Counter, parts: dict) -> None:
    """Searches, pauses, and searches again. Each search uses a new connection, as nginx does in front of the API."""
    rnd = random.Random(n)
    while time.perf_counter() < stop:
        path, began = query(rnd), time.perf_counter()
        try:
            async with asyncio.timeout(10):
                source, sink = await asyncio.open_connection("load-api", 8000)
                try:
                    sink.write(f"GET {path} HTTP/1.1\r\nHost: load\r\nConnection: close\r\n\r\n".encode())
                    head = (await source.readuntil(b"\r\n\r\n")).decode("latin1").lower()
                    body = await source.readexactly(int(head.split("content-length:")[1].split("\r\n")[0]))
                finally:
                    sink.close()
            status = head.split()[1]
            if status == "200" and '"items"' not in body.decode():
                status = "bad body"
        except Exception as e:  # a refused, slow or broken answer is a failure, never a skipped sample
            status = type(e).__name__
        results[status] += 1
        times.append((time.perf_counter() - began) * 1000)
        parts.setdefault(int((began - stop + SECONDS) // 30), []).append(times[-1])
        await asyncio.sleep(PAUSE * rnd.uniform(0.5, 1.5))


async def run() -> None:
    times: list[float] = []
    results: Counter = Counter()
    await asyncio.gather(*(reader(-n, time.perf_counter() + 3, [], Counter(), {}) for n in range(READERS)))  # warm up
    parts: dict[int, list[float]] = {}
    stop = time.perf_counter() + SECONDS
    await asyncio.gather(*(reader(n, stop, times, results, parts) for n in range(READERS)))
    times.sort()
    at = lambda p: round(times[int(len(times) * p)], 1)  # noqa: E731
    print(json.dumps({
        "readers": READERS, "available_lots": LOTS, "seconds": SECONDS, "pause_s": PAUSE, "searches": len(times), "per_second": round(len(times) / SECONDS),
        "p50_ms": at(0.5), "p95_ms": at(0.95), "p99_ms": at(0.99), "max_ms": round(times[-1], 1),
        "p95_ms_every_30_s": [round(sorted(p)[int(len(p) * 0.95)]) for _, p in sorted(parts.items())], "answers": dict(results),
    }, indent=1))  # fmt: skip
    if at(0.95) >= 500 or set(results) != {"200"}:
        sys.exit("NFR-01 target missed")
    print("p95 is under 500 ms with no failures" + ("" if SECONDS >= 300 else " (short run; the SRS asks for 300 s)"))


if __name__ == "__main__":
    asyncio.run({"prepare": prepare, "run": run}[sys.argv[1]]())
