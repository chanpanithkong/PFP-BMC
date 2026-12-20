# Pet & Farm Exchange

Cambodian animal marketplace scaffold. Begin with [SRS](docs/SRS.md), [architecture](docs/architecture.md), [API contract](docs/API.md) and [deployment gates](docs/deployment.md).

## Local demo on Windows

Start Docker Desktop in Linux container mode. From the repository root run the following once in PowerShell with Python 3 installed. This creates a new private .env and refuses to overwrite an existing one. If .env already exists, use it and set DEMO=true for an isolated demo only.

```powershell
python -c "from pathlib import Path;import secrets;p=Path('.env.example').read_text();Path('.env').open('x').write(p.replace('replace-db',secrets.token_hex(20)).replace('replace-storage',secrets.token_hex(24)).replace('replace-with-64-random-hex',secrets.token_hex(32)).replace('DEMO=false','DEMO=true'))"
docker compose config -q
docker compose up -d --build
docker compose ps
docker compose exec api alembic current
docker compose exec api python seed.py
Invoke-RestMethod http://localhost:8080/ready
```

Compose runs alembic upgrade head before API startup. For an explicit upgrade use `docker compose run --rm migrate alembic upgrade head`. If images are unavailable, check registry connectivity. Use `docker compose logs api worker migrate` for startup errors. Stop with `docker compose down` to preserve named volumes.

Open [marketplace](http://localhost:8080), [staff](http://localhost:8080/admin) or [OpenAPI](http://localhost:8080/api/docs). Use separate browser profiles for buyer and seller because refresh cookies share the same origin.

|Demo role|Phone|
|---|---|
|Admin|+85599000000|
|Seller|+85599000001|
|Buyer|+85599000002|
|Moderator|+85599000003|

In DEMO=true only, numbers starting with +855990000 use code 123456. Never expose demo mode. The seed inserts four example lots, including a high-value heifer pending review. All 25 first-level areas are served by /api/places. Districts and communes are indexed free text.

## Tests

```powershell
docker compose exec api python -m pytest -q
docker compose exec api python smoke.py
docker compose exec web npx tsc --noEmit
docker compose exec admin npx tsc --noEmit
```

Run smoke.py only after seeding on an isolated demo instance. It creates a listing, races two buyers, checks handover and prevents duplicate reviews. OTP requests are throttled. Wait a minute between repeated smoke runs.

## Scope and limitations

- Every submitted lot is queued. Only approved sellers can publish, so the verified filter currently matches every public lot. The review threshold flags priority. A batch is priced per head and sold as a single lot. No quantity tiers or partial sales.
- The initial species and keyword lists are examples. Staff must inspect all documents and species before approval. Certificates and receipts accept JPEG/PNG. Videos are silent MP4 derivatives up to 60 seconds. Public contact links expose seller-selected details.
- The manual KHQR adapter records a deposit intent and optional receipt only. There is no live QR, settlement, escrow, refund or dispute engine. Telegram requires a verified chat ID provisioned by operations. Real SMS requires a gateway.
- EN/KM navigation uses next-intl locale context and Noto Sans Khmer. Some server errors, event payloads and stored values remain untranslated. Ratings are stored in trade threads. Public reputation summaries and automated verification remain future work.
- Review the deployment checklist before any production use. No production readiness or regulatory approval is asserted.
