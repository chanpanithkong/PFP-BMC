# HTTP and realtime contract

Field details and live examples are at `/api/docs`. This page gives the rules.

- Send `Authorization: Bearer <access_token>`. Tokens last 15 minutes; `POST /api/refresh` renews them with the cookie.
- Money is a decimal string. `lot_price` and `unit_price` give both USD and KHR.
- Times are ISO 8601 in UTC.
- Errors are `{"detail": ...}`: 401 not signed in, 403 not allowed, 404 not found or not visible to you, 409 the state
  changed or forbids the action, 422 invalid input, 429 too many requests, 503 a dependency is down.

Routes marked + are additions to the SRS. See [traceability](TRACEABILITY.md).

## Account

| Route | Who | Purpose |
|---|---|---|
| `POST /api/otp` | Anyone | Send a code. Five per phone in ten minutes |
| `POST /api/login` | Anyone | Exchange the code for a token and cookie. Five wrong codes end the attempt |
| `POST /api/refresh` | Cookie | New token and new cookie |
| `POST /api/logout` | Cookie | End the session |
| `GET /api/me` | Signed in | Own account |
| `POST /api/profile` | Buyer, seller | Submit a farm profile for review |
| `POST /api/block/{account}` , `DELETE` + | Signed in | Block or unblock |

## Lots and files

| Route | Who | Purpose |
|---|---|---|
| `GET /api/places` | Anyone | 25 provinces, species, rate |
| `GET /api/places/{province}` | Anyone | Districts of a province with their communes, in English and Khmer |
| `GET /api/listings` | Anyone | Search: `q`, `species` +, `province`, `district`, `commune`, `low`, `high`, `verified`, `certified`, `offset` |
| `GET /api/listings/{id}` + | Anyone for public lots | One lot |
| `GET /api/listings/mine` + | Seller | Own lots in every state |
| `POST /api/listings` | Seller | Submit a lot. It always starts as `pending` |
| `POST /api/listings/{id}/withdraw` + | Owner | End a lot early |
| `POST /api/report/{lot}` | Signed in | Report a lot or a reserved trade |
| `POST /api/upload` | Buyer, seller | Photo, video or certificate. Returns 202 |
| `GET /api/media/{id}` | Depends on the file | 202 while processing, 422 if refused |

`low` and `high` compare the whole lot in USD. `district` and `commune` match the whole name.
With a `province`, Khmer names work too. A new lot needs a district and commune from the list.

## Trades

| Route | Who | Purpose |
|---|---|---|
| `POST /api/listings/{id}/offers` | Buyer | Open a negotiation |
| `GET /api/offers` | Participant | Own trades with their history |
| `POST /api/offers/{id}/counter`, `accept`, `decline` + | The person whose turn it is | Answer an offer |
| `POST /api/offers/{id}/message` | Participant | Chat |
| `POST /api/offers/{id}/intent` | Buyer | Note a planned deposit. Never reports a payment |
| `POST /api/offers/{id}/receipt` | Buyer | Attach a receipt image |
| `POST /api/offers/{id}/confirm` | Participant | Confirm collection. The second one sells the lot |
| `POST /api/offers/{id}/cancel` + | Participant | End a reserved trade before any confirmation. Needs `reason` |
| `POST /api/offers/{id}/review` | Participant | One rating, 1 to 5 |

## Staff

| Route | Who | Purpose |
|---|---|---|
| `GET /api/staff` | Staff | Queue, reports, reserved trades, rules and figures |
| `GET /api/staff/events` + | Staff | Audit log |
| `GET /api/staff/accounts` + | Administrator | Find accounts |
| `POST /api/staff/seller/{id}/approve`, `reject` | Staff | Decide on a farm profile |
| `POST /api/staff/listing/{id}/approve`, `reject` | Staff | Decide on a lot. `certificate_reviewed` adds the badge |
| `POST /api/staff/report/{id}/resolve` + | Staff | Close a report and resume a paused trade |
| `POST /api/staff/report/{id}/cancel` + | Staff | End the paused trade and close its reports. Needs `reason` |
| `POST /api/staff/trade/{offer}/cancel` + | Staff | End a reserved trade after looking into it. Needs `reason` |
| `POST /api/staff/account/{id}/promote`, `demote` + | Administrator | Moderator access |
| `POST /api/rules`, `POST /api/staff/rule/{id}/remove` + | Administrator | Restricted terms |

## Live channel

Connect to `/api/ws` and send `{"token": "<access_token>"}` as the first message within five seconds. The server answers
`{"type": "ready"}`, then sends `{"type": "change"}` when something changed. Reload `GET /api/offers` after every `ready`
and `change`. The socket closes with 4401 when the token expires; connect again with a new one.

## Operations

`GET /health` shows that the process runs. `GET /ready` checks the database, Redis and storage, and returns 503 if one
is down.
