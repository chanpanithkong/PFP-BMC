# Architecture

## Services

```
browser ── nginx ─┬─ web     Next.js marketplace      /
                  ├─ admin   Next.js staff console    /admin
                  └─ api     FastAPI                  /api, /api/ws
                       ├─ PostgreSQL 16   source of truth
                       ├─ Redis 7         codes, sessions, limits, live signals, job queue
                       └─ MinIO           private files
             worker (ARQ)   file inspection, Telegram, expiry
             backup         daily copy of the database and files
```

Only nginx publishes a port.

| Folder | Content |
|---|---|
| `backend/app/api` | Routes: `auth`, `listings`, `media`, `offers`, `staff`, `live` |
| `backend/app/services` | Policy screening, pricing, events, lots, media, storage, blocks |
| `backend/app/worker.py` | Background jobs |
| `frontend/shared` | UI kit, API client, session, English and Khmer strings |
| `frontend/web`, `frontend/admin` | The two apps |
| `ops`, `nginx` | Backup, restore and proxy configuration |

## Data

Five tables: `account`, `listing`, `offer`, `media`, `event`. Keys are UUIDs and times are UTC. Pages show
Asia/Phnom_Penh time. A listing keeps the seller's amount and currency, the USD value and the rate used. Totals across
lots add USD values only.

`event` is the audit log, the chat and the trade history. A database trigger refuses updates and deletes.

| Object | States |
|---|---|
| Listing | pending → available → reserved → sold; also rejected, expired |
| Offer | open → reserved → sold; also closed |

Cancelling a reservation closes the offer and returns the listing to available, pending or expired.

## Rules that hold under load

- **One winner.** Acceptance locks the policy, then the listing, then its offers, always in that order. A partial unique
  index on `offer(lot)` also refuses a second reserved or sold offer.
- **Policy changes.** A new restricted term and an approval cannot overlap. Published lots that match go back to review.
- **Live updates** carry only a hint to reload. History always comes from PostgreSQL, so a lost signal loses nothing.
- **Jobs** are queued after the commit. A failed notice cannot undo a trade.

## Sign-in

A phone code gives a 15-minute access token, kept in memory, and a refresh cookie (HttpOnly, Secure, SameSite=Strict).
The cookie changes at every use, and using an old one ends the session. Writes from another origin are refused.

## Files

An upload waits in a private area until the worker opens it. Images are re-encoded within 1600 px without location data.
Videos become a silent clip of at most 60 seconds. Only those results are served. Certificates are visible to their owner
and staff; receipts to the two people in the trade.

## Languages

English text is the key and `km.json` holds the Khmer. `npm run check` fails when a string has no Khmer. Text written by
users is never translated or changed.
