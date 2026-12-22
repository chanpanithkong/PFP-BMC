# Deployment gates

The local demo works. Do not launch until every open item below is closed.

| Gate | State on 22 December 2026 |
|---|---|
| NFR-01 search speed | Passed on a laptop, five minutes. [Evidence](evidence/load.md). Repeat on the real server |
| NFR-02 languages, widths, keyboard | Passed. [Evidence](evidence/keyboard.md). **Open:** review by a Khmer reader |
| NFR-03 security | Passed with a test certificate. [Evidence](evidence/security.md). **Open:** a real certificate |
| NFR-04 backup and restore | Passed on demo data. [Evidence](evidence/restore.md). **Open:** choose the folder for second copies |
| NFR-05 expert approval | **Open.** Species policy, documents, movement rules, privacy, provider terms, disputes |
| Text message provider | **Open.** Without one, only demo numbers can sign in |
| KHQR provider | **Open.** Deposits are notes between the two parties |
| Telegram | Set a bot token, then link each verified chat with `manage.py telegram` |

## Production settings

In `.env`: `DEMO=false`, `COOKIE_SECURE=true`, new random secrets, `HTTP_PORT=80`, `HTTPS_PORT=443`, `PUBLIC_ORIGINS` set
to the https address, and `TLS_DIR` set to the folder with `fullchain.pem` and `privkey.pem`. Do not run `seed.py`. Then:

```powershell
docker compose -f docker-compose.yml -f docker-compose.tls.yml up -d --build
```

`SMS_WEBHOOK_URL` receives a POST with the phone and the code, and `SMS_WEBHOOK_TOKEN` as a bearer token.

## Search speed (NFR-01)

The five-minute run passed with readers who pause about one second between searches: p95 185 ms, no failures. The SRS does
not say how fast a reader searches. **With no pause at all, this laptop misses the target** (p95 1,764 ms in a one-minute
run on 20 December). Processor time is the limit; the queries take 1 to 3 ms and use the indexes.

Repeat it on the production server size:

```powershell
$env:LOAD_SECONDS=300; docker compose -f docker-compose.test.yml run --rm load
```

Set `LOAD_PAUSE=0` for back-to-back searches. The API runs four processes; `WEB_CONCURRENCY` changes that. Each may
open 15 database connections and PostgreSQL allows 100 in total.

## Backup and restore (NFR-04)

The `backup` service copies the database and files once a day and keeps 14 days. A failure prints `BACKUP FAILED` in its log.

**Before launch, set `BACKUP_COPY_DIR` in `.env`** to a folder on another disk or a network share, then run
`docker compose up -d backup`. Each backup is then also copied there and compared. A failed copy prints
`SECOND COPY FAILED`. Nothing in that folder is ever deleted. The copies hold phone numbers, chats and private documents,
so limit who can open the folder.

This rebuilds the newest copy in a separate project, compares row counts and opens private files:

```powershell
docker compose -f docker-compose.restore.yml run --rm check
```

```powershell
docker compose -f docker-compose.restore.yml down
```

## Changing secrets

All three were rehearsed on 22 December 2026. With HTTPS, add both `-f` files to each command.

- `JWT_SECRET`: edit `.env`, then `docker compose up -d api worker`. **Everyone is signed out** and signs in again.
- `POSTGRES_PASSWORD`: run `ALTER USER pfe PASSWORD '...'` in the database first, then edit `.env` and run
  `docker compose up -d`.
- `MINIO_ROOT_PASSWORD`: edit `.env`, then `docker compose up -d`.
