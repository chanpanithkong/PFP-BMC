# Traceability

SRS ICTBMC-PFE-SRS-2026-001, version 1.0. Every test with `at<N>` in its name in `backend/tests` covers the acceptance
test of the same number.

| FR | State | Tests | Notes |
|---|---|---|---|
| FR-1 Identity | Done | `test_accounts` | Real numbers need a text message provider |
| FR-2 Farm verification | Done | `test_accounts` | |
| FR-3 Catalog | Done | `test_catalog` | The term list is an example until experts approve it |
| FR-4 Listing wizard | Done | `test_catalog` | |
| FR-5 Media | Done | `test_media` | Videos are cut to 60 seconds and lose sound |
| FR-6 Location | Done | `test_catalog` | District and commune are free text: no master data yet |
| FR-7 Discovery | Done | `test_catalog` | |
| FR-8 Pricing | Done | `test_catalog` | The rate is a setting, not a live feed |
| FR-9 Moderation | Done | `test_catalog` | Every lot is reviewed during the pilot; $1000 raises its priority |
| FR-10 Negotiation | Done | `test_trading` | |
| FR-11 Messaging | Done | `test_trust` | |
| FR-12 Reservation | Done | `test_trading`, `test_cancel` | Cancelling is an addition, see choice 9 |
| FR-13 Payment | Partly deferred | `test_trading` | Deposit notes and receipts work. No KHQR code is produced without an approved provider |
| FR-14 Handover | Done | `test_trading` | |
| FR-15 Feedback | Done | `test_trading` | |
| FR-16 Trust | Done | `test_trust` | |
| FR-17 Notifications | Done, not tried live | `test_trust` | Needs a Telegram bot token |
| FR-18 Operations | Done | `test_trust` | |

The NFRs are in [deployment gates](deployment.md).

## Choices made where the SRS is open

1. A report from inside a reserved trade pauses both confirmations until staff close it (WF-01).
2. Open offers close when their lot is withdrawn, expires, is rejected or returns to review.
3. The documents badge appears only when staff tick that they read the certificate.
4. Only the two people in a trade can open its receipt. Staff cannot.
5. Staff cannot trade and cannot decide on their own lots.
6. Administrators are created only on the server with `manage.py`.
7. A new restricted term sends matching published lots back to review at once.
8. The five tables have a few extra columns, marked `+` in `backend/app/models/__init__.py`.
9. Either party can cancel a reserved trade, with a reason, until one of them confirms collection. After a confirmation
   or a report, only staff can, from the report. There is no automatic deadline.
10. After a cancellation by a party, the lot goes back on sale if its period still runs and no restricted term matches.
    After one by staff, it returns to review. The chat stays open so that the parties can settle a deposit.

## Additions to the API

Species filter; one lot; own lots; withdraw; decline; cancel a trade; unblock; close a report; moderator access; remove a term; audit
log; account search. They are marked + in [API.md](API.md).

## Decisions needed

| Question | Today |
|---|---|
| Is the cancelling rule right, and should a stalled trade end by itself? | Choice 9. Nothing ends by itself |
| Which text message and KHQR providers? | None |
| Who owns the species policy? | Nobody named |
| Which district and commune list? | Free text |
| How fast does an NFR-01 reader search? | Measured at both one-second pauses and no pause |

## Suggested next phase

The text message provider, district and commune lists, then KHQR.
