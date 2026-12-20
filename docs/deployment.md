# Deployment gates

The local demo works. Do not launch until every open item below is closed.

| Gate | State on 20 December 2026 |
|---|---|
| NFR-01 search speed | Short run passed, formal five-minute run open. See below |
| NFR-02 both languages at 360 and 1280 px | Every page opened in Edge. A Khmer reader should still review the wording |
| NFR-03 TLS | **Open.** `nginx/nginx.tls.conf` is written but was never run, because there is no certificate |
| NFR-03 cookies, limits, private ports, replay, origins | Done and tested |
| NFR-03 secret rotation | Manual procedure below, not rehearsed |
| NFR-04 restore | Passed on demo data in under a minute. Repeat with production-size data |
| NFR-05 expert approval | **Open.** Species policy, documents, movement rules, privacy, provider terms, disputes |
| Text message provider | **Open.** Without one, only demo numbers can sign in |
| KHQR provider | **Open.** Deposits are notes between the two parties |
| Telegram | Set a bot token, then link each verified chat with `manage.py telegram` |

## Production settings

In `.env`: `DEMO=false`, `COOKIE_SECURE=true`, new random secrets, and `PUBLIC_ORIGINS` set to the https address. Mount
`nginx/nginx.tls.conf` in place of `nginx/nginx.conf`, mount the certificate at `/etc/nginx/tls`, and publish ports 80
and 443. Do not run `seed.py`.

`SMS_WEBHOOK_URL` receives a POST with the phone and the code, and `SMS_WEBHOOK_TOKEN` as a bearer token.

## Search speed (NFR-01)

Measured on 20 December 2026 on a 4-core i7-1165G7 laptop that also ran the database, the load client and other projects.
10,000 available lots, 100 readers, 60 seconds each, directly against the API (nginx not included):

| Reader behaviour | Searches per second | p50 | p95 | p99 | Failures |
|---|---|---|---|---|---|
| Pauses about 1 second between searches | 98 | 13 ms | 57 ms | 217 ms | 0 of 5,896 |
| Never pauses | 149 | 504 ms | 1,764 ms | 2,847 ms | 0 of 8,918 |

The SRS does not say how fast a reader searches. **If it means back-to-back searches, this laptop misses the target.**
Short trials without pauses varied from 149 to 255 searches per second. The limit is processor time: the queries
themselves take 1 to 3 ms and use the indexes. `loadtest.py prepare` prints the query plans.

The formal run, on the production server size:

```powershell
$env:LOAD_SECONDS=300; docker compose -f docker-compose.test.yml run --rm load
```

Set `LOAD_PAUSE=0` for back-to-back searches. The API runs four processes; `WEB_CONCURRENCY` changes that. Each may
open 15 database connections and PostgreSQL allows 100 in total.

## Backup and restore (NFR-04)

The `backup` service copies the database and files once a day and keeps 14 days. The copies stay on the same machine:
**send them to another one before launch.** A failure prints `BACKUP FAILED` in its log.

This rebuilds the newest copy in a separate project, compares row counts and opens private files:

```powershell
docker compose -f docker-compose.restore.yml run --rm check
```

```powershell
docker compose -f docker-compose.restore.yml down
```

## Changing secrets

- `JWT_SECRET`: edit `.env`, then `docker compose up -d api worker`. Open pages renew their token with the cookie.
- `POSTGRES_PASSWORD`: run `ALTER USER pfe PASSWORD '...'` in the database first, then edit `.env` and run
  `docker compose up -d`.
- `MINIO_ROOT_PASSWORD`: edit `.env`, then `docker compose up -d`.
