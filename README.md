# Pet & Farm Exchange

A Cambodian marketplace for livestock, poultry, pets and breeding stock, in English and Khmer. It implements
[SRS ICTBMC-PFE-SRS-2026-001](docs/SRS.md): a marketplace for buyers and sellers, and a separate staff console.

Read next: [traceability](docs/TRACEABILITY.md), [architecture](docs/architecture.md), [API contract](docs/API.md),
[deployment gates](docs/deployment.md).

## Run the local demo (Windows, Docker Desktop)

Create `.env` once. The command makes random secrets and refuses to overwrite an existing file.

```powershell
python -c "from pathlib import Path;import secrets;p=Path('.env.example').read_text();Path('.env').open('x').write(p.replace('replace-db',secrets.token_hex(20)).replace('replace-storage',secrets.token_hex(24)).replace('replace-with-64-random-hex',secrets.token_hex(32)).replace('DEMO=false','DEMO=true'))"
```

```powershell
docker compose up -d --build
```

```powershell
docker compose exec api python seed.py
```

| Page | Address |
|---|---|
| Marketplace | http://localhost:8084 |
| Staff console | http://localhost:8084/admin |
| API reference | http://localhost:8084/api/docs |

Port 8084 is the default because 8080 to 8083 were in use on the development computer. Change `HTTP_PORT` and
`PUBLIC_ORIGINS` together to move it.

| Demo role | Phone |
|---|---|
| Administrator | +85599000000 |
| Seller | +85599000001 |
| Buyer | +85599000002 |
| Moderator | +85599000003 |

With `DEMO=true` these numbers sign in with code `123456`. Never expose demo mode to the internet. Use two browser
profiles to be buyer and seller at once: they share one sign-in cookie. Each phone may ask for five codes in ten minutes.

`docker compose down` stops everything and keeps the data.

## Tests and checks

| Check | Command |
|---|---|
| Backend tests, in a throwaway database | `docker compose -f docker-compose.test.yml run --rm tests` |
| Live smoke test of the running demo | `docker compose exec api python smoke.py` |
| Search speed with 10,000 lots (NFR-01), one minute | `docker compose -f docker-compose.test.yml run --rm load` |
| Restore the newest backup (NFR-04) | `docker compose -f docker-compose.restore.yml run --rm check` |
| Khmer strings complete | `npm run check` in `frontend` |
| Types | `npx tsc --noEmit` in `frontend/web` and `frontend/admin` |

The backend image holds a copy of the code, so run `docker compose build` after a change to `requirements.txt` or before
the smoke test. The smoke test adds one sold lot to the demo data.

## Administrators

The website cannot create an administrator. Do it on the server:

```powershell
docker compose exec api python manage.py admin +85512345678
```
