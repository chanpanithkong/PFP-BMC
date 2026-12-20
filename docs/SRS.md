# 1. Pet & Farm Exchange
Cambodian Animal & Livestock Trading Marketplace • ICT BMC • ICTBMC-PFE-SRS-2026-001  
Version 1.0 • 20 December 2026 • Draft for review • Product, engineering and compliance approvals pending

## 2. Purpose and boundary
This ISO/IEC/IEEE 29148-style requirements baseline defines a Cambodian peer marketplace. Buyers arrange inspection, payment and collection directly. Transport, veterinary diagnosis, payment settlement and custody are outside the initial release. Requirements describe the target. See README for implementation gaps.

## 3. Actors and authority
Guest browses public lots. Buyer (user) negotiates and reports. Seller includes buyer permissions and owns listings. A farm is a seller profile. Moderator reviews sellers, certificates, reports and publication. Admin additionally controls restricted terms and staff provisioning. Deny all other access. Only participants read conversations.

## 4. WF-01 • Trading lifecycle
Verify phone → create farm profile → submit lot → screen species and evidence → approve → negotiate → reserve → coordinate deposit → inspect animal and documentation → confirm collection → review. Refuse suspected wildlife, cruelty, fighting or misrepresented health. Pause disputed trades for human review. Never auto-release a deposit. A certificate badge denotes document review only.

## 5. Identity
**FR-1** The system shall bind one phone to one account after OTP confirmation and issue a 15-minute access token.

**AT-1** A sixth invalid code fails. A rotated refresh cookie cannot be replayed.

## 6. Farm verification
**FR-2** The system shall separate phone ownership from staff verification of a farm or shop.

**AT-2** A registered seller can submit a profile. Only staff approval grants a public badge.

## 7. Catalog
**FR-3** The system shall classify cattle, buffalo, pigs, goats, chickens, ducks, quail, dogs, cats, domestic birds and fish.

**AT-3** An unknown species fails validation. Ornamental and fighting breed descriptions require review. Promotion of fighting is prohibited.

## 8. Listing wizard
**FR-4** The system shall collect breed, age in months, kg, sex, quantity, vaccination, lineage and contact preference.

**AT-4** A batch of 20 ducks persists with quantity 20. Zero quantity returns 422.

## 9. Media
**FR-5** The system shall quarantine uploads and release only inspected derivatives.

**AT-5** Reject spoofed MIME or oversized content. Images lose GPS and fit within 1600 px. Certificates and receipts remain private.

## 10. Location
**FR-6** The system shall index province, district and commune and offer 25 first-level choices.

**AT-6** Filtering Battambang excludes Siem Reap. District and commune further narrow the result.

## 11. Discovery
**FR-7** The system shall search both scripts and combine price, badge and reviewed health filters.

**AT-7** A Khmer substring matches its title. Pending or expired lots never appear in public results.

## 12. Pricing
**FR-8** The system shall calculate USD and KHR on the server using decimal arithmetic and configurable rates.

**AT-8** At 4100 KHR per USD a 20 bird lot at $2 each totals $40 or 164000 KHR. Display lot and unit basis.

## 13. Moderation
**FR-9** The system shall screen free text and queue high-value lots before publication.

**AT-9** At $1000 inclusive a listing stays pending. A restricted match prevents publication even by direct approval.

## 14. Negotiation
**FR-10** The system shall support fixed total, best offer and alternating counteroffers.

**AT-10** Only the recipient can accept. A fixed $40 lot rejects $39. Self offers fail.

## 15. Messaging
**FR-11** The system shall persist participant chat and deliver update signals to authenticated clients.

**AT-11** A third party cannot read a thread. Reconnection reloads history. Blocking stops further messages.

## 16. Reservation
**FR-12** The system shall serialize acceptance against the whole lot.

**AT-12** Two concurrent acceptances produce one winner. All competing proposals close. No partial sale.

## 17. Payment
**FR-13** The system shall create a KHQR intent and track deposit evidence independently of settlement.

**AT-13** A receipt records submitted evidence only. A disabled provider never returns paid. No custody or escrow release.

## 18. Handover
**FR-14** The system shall require buyer and seller confirmations after inspection.

**AT-14** One confirmation leaves the lot reserved. Two mark it sold exactly once.

## 19. Feedback
**FR-15** The system shall allow one rating per participant after completion.

**AT-15** A stranger, duplicate or rating outside 1–5 is rejected.

## 20. Trust
**FR-16** The system shall allow authenticated reporting and personal blocking.

**AT-16** Reports appear for staff only. A blocked counterparty cannot open another negotiation.

## 21. Notifications
**FR-17** The system shall queue Telegram notices for verified linked recipients.

**AT-17** Approval, offer and chat jobs omit documents and phone numbers. Delivery failure cannot undo a trade.

## 22. Operations
**FR-18** The system shall audit moderation and state changes and show staff trade metrics.

**AT-18** Each transition has UTC time, actor, object and resulting state. A buyer receives 403 for analytics.

## 23. Logical data and architecture
PostgreSQL is authoritative. UUID keys identify accounts, listings, offers, files and activity events. See [architecture](architecture.md). Redis holds OTP challenges, session rotation, counters, live signals and ARQ jobs. MinIO is private. Use UTC timestamps and Asia/Phnom_Penh display. Retain original amount and currency with the conversion snapshot. Never sum native currencies directly.

## 24. External interface contract
[HTTP and realtime contract](API.md) is normative. Browser clients share an origin behind Nginx. Public reads exclude phone credentials and private object keys. The API validates authorization independently of both UIs.

## 25. Quality and release criteria
- NFR-01 • At 100 concurrent readers over 10000 active lots, p95 search under 500 ms over five minutes. Record query plan and failures.
- NFR-02 • Verify EN and KM navigation at 360 and 1280 px with keyboard focus and Khmer glyph coverage. Preserve user-authored text.
- NFR-03 • TLS, Secure HttpOnly SameSite refresh, secret rotation, per-route Redis limits and private service ports required before launch. Reject refresh replay and cross-origin writes.
- NFR-04 • Restore daily backups to an isolated environment within four hours. Check row counts and sample private file access. Probe /health and /ready separately.
- NFR-05 • Before launch obtain local expert approval of species policy, documentation, movement restrictions, privacy retention, provider terms and dispute handling. Keyword filtering alone cannot clear a species.

## 26. Appendices and decisions
A–D • Terminology, scope, actors and lifecycle appear in §§2–4. Lot means one indivisible sale.  
E–H • Schema, interfaces, events and failure handling are linked in §§23–24.  
I–L • The duck example in AT-8 is the pricing fixture. Each FR maps to the same-number AT. Run all ATs plus NFR probes before release.  
M • Proposed defaults are 30-day listings, 4100 KHR/USD, $1000 review threshold and review of every listing during pilot. No tax or commission charged by this scaffold.  
N • Outstanding decisions include district master data, policy owner, dispute deadlines and approved OTP and payment providers.  
O • Revision 1.0 records the supplied brief. Changes require product review and regression of affected ATs.
