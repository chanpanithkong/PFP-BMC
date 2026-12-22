"""Moderation, restricted terms, staff access, metrics and audit (FR-2, FR-9, FR-16, FR-18)."""
from datetime import timedelta
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, StringConstraints
from sqlalchemy import Date, case, cast, func, select
from sqlalchemy.orm import aliased

from app.core.config import get_settings
from app.core.deps import DB, STAFF, Admin, Staff
from app.core.redis import hit
from app.models import Account, Event, Listing, Media, Offer, now
from app.services.blocks import open_reports
from app.services.events import notify, record
from app.services.lots import close_open_offers, lock_lot, lock_policy, lot_out, release
from app.services.policy import RESTRICTED, active_rules, free_text, normalise, rule_terms, screen

router = APIRouter(tags=["staff"])

# Staff see state changes only. Messages, amounts and receipts stay with the participants.
AUDIT_KINDS = (
    "registered", "profile", "approved", "rejected", "role", "submitted", "requeued", "reserved", "sold", "expired",
    "withdrawn", "offer", "counter", "accepted", "confirm", "closed", "cancelled", "relisted", "report", "report_resolved", "rule", "rule_removed",
)  # fmt: skip


class DecisionIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""
    certificate_reviewed: bool = False


class RuleIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=80)]


@router.get("/staff")
async def console(me: Staff, db: DB):
    sellers = (await db.scalars(select(Account).where(Account.status == "pending").order_by(Account.created_at).limit(100))).all()
    lots = (
        await db.execute(
            select(Listing, Account)
            .join(Account, Account.id == Listing.owner)
            .where(Listing.status == "pending")
            # Flagged lots (high value, restricted or sensitive terms) come first, then the oldest.
            .order_by((func.jsonb_array_length(Listing.data["flags"]) > 0).desc(), Listing.created_at)
            .limit(100)
        )
    ).all()
    reports = (
        await db.execute(
            open_reports()
            .add_columns(Listing, Account)
            .join(Listing, Listing.id == Event.target)
            .join(Account, Account.id == Event.actor)
            .order_by(Event.created_at)
            .limit(100)
        )
    ).all()
    return {
        "queue": {
            "sellers": [
                {"id": a.id, "name": a.name, "contact": a.contact, "phone": a.phone, "created_at": a.created_at} for a in sellers
            ],
            "listings": [lot_out(lot, owner, private=True) | {"seller_status": owner.status} for lot, owner in lots],
        },
        "reports": [
            {
                "id": e.id,
                "reason": e.body["reason"],
                "dispute": "dispute" in e.body,
                "at": e.created_at,
                "reporter": {"id": who.id, "name": who.name},
                "listing": {"id": lot.id, "title": lot.data["title"], "status": lot.status},
            }
            for e, lot, who in reports
        ],
        "reservations": await _reservations(db),
        "rules": {
            "custom": [{"id": r.id, "text": r.body["text"], "at": r.created_at} for r in await active_rules(db)],
            "built_in": list(RESTRICTED),
        },
        "counts": await _metrics(db),
    }


async def _reservations(db: DB) -> list[dict]:
    """Reserved trades, longest waiting first, so that staff can look into stalled ones (SRS section 23).

    Staff get what they need to reach both people. The chat, the amount and receipts stay private.
    """
    buyer, seller = aliased(Account), aliased(Account)
    since = select(func.max(Event.created_at)).where(Event.target == Offer.id, Event.kind == "accepted").scalar_subquery()
    rows = (
        await db.execute(
            select(Offer, Listing, buyer, seller, since.label("since"))
            .join(Listing, Listing.id == Offer.lot)
            .join(buyer, buyer.id == Offer.buyer)
            .join(seller, seller.id == Listing.owner)
            .where(Offer.status == "reserved")
            .order_by(since, Offer.id)
            .limit(100)
        )
    ).all()
    ids = [offer.id for offer, *_ in rows]
    confirms = await db.execute(select(Event.target, Event.actor).where(Event.target.in_(ids), Event.kind == "confirm"))
    confirmed = {(target, actor) for target, actor in confirms}
    paused = {e.body.get("dispute") for e in await db.scalars(open_reports().where(Event.body["dispute"].astext.in_(ids)))}

    def person(offer: Offer, account: Account) -> dict:
        return {"id": account.id, "name": account.name, "phone": account.phone, "confirmed": (offer.id, account.id) in confirmed}

    return [
        {
            "id": offer.id,
            "since": at,
            "paused": offer.id in paused,
            "listing": {"id": lot.id, "title": lot.data["title"]},
            "buyer": person(offer, b),
            "seller": person(offer, s),
        }
        for offer, lot, b, s, at in rows
    ]


async def _metrics(db: DB) -> dict:
    async def by(column) -> dict[str, int]:
        return {k: n for k, n in await db.execute(select(column, func.count()).group_by(column))}

    # Convert with each lot's own rate snapshot first. Native currencies are never added together.
    usd = case((Listing.data["currency"].astext == "USD", Offer.amount), else_=func.round(Offer.amount / Listing.rate, 2))
    sold = select(func.count(), func.coalesce(func.sum(usd), 0)).select_from(Offer).join(Listing, Listing.id == Offer.lot)
    count, value = (await db.execute(sold.where(Offer.status == "sold"))).one()

    today = func.timezone("Asia/Phnom_Penh", func.now())
    day = cast(func.timezone("Asia/Phnom_Penh", Event.created_at), Date)
    since = now() - timedelta(days=30)
    trend: dict[str, dict[str, int]] = {}
    rows = await db.execute(
        select(day, Event.kind, func.count())
        .where(Event.kind.in_(("submitted", "sold")), Event.created_at >= since)
        .group_by(day, Event.kind)
    )
    for d, kind, n in rows:
        trend.setdefault(d.isoformat(), {"submitted": 0, "sold": 0})[kind] = n
    end = (await db.execute(select(cast(today, Date)))).scalar_one()
    days = [(end - timedelta(days=i)).isoformat() for i in range(29, -1, -1)]
    return {
        "accounts": await by(Account.role),
        "sellers": await by(Account.status),
        "listings": await by(Listing.status),
        "offers": await by(Offer.status),
        "sold_lots": count,
        "sold_usd": str(Decimal(value).quantize(Decimal("0.01"))),
        "trend": [{"day": d, **trend.get(d, {"submitted": 0, "sold": 0})} for d in days],
    }


@router.get("/staff/events")
async def audit(me: Staff, db: DB, offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0, target: str = ""):
    actor = aliased(Account)
    query = select(Event, actor).outerjoin(actor, actor.id == Event.actor).where(Event.kind.in_(AUDIT_KINDS))
    if target:
        query = query.where(Event.target == target)
    rows = (await db.execute(query.order_by(Event.created_at.desc(), Event.id).offset(offset).limit(51))).all()
    return {
        "items": [
            {
                "id": e.id,
                "at": e.created_at,
                "actor": {"id": who.id, "name": who.name, "role": who.role} if who else None,
                "target": e.target,
                "kind": e.kind,
                "state": e.body.get("state"),
                "detail": e.body.get("text") or e.body.get("reason"),
            }
            for e, who in rows[:50]
        ],
        "next_offset": offset + 50 if len(rows) > 50 else None,
    }


@router.get("/staff/accounts")
async def accounts(me: Admin, db: DB, q: Annotated[str, Query(max_length=100)] = ""):
    query = select(Account).order_by(Account.role.in_(STAFF).desc(), Account.created_at.desc()).limit(50)
    if q.strip():
        query = query.where(Account.phone.contains(q.strip(), autoescape=True) | Account.name.icontains(q.strip(), autoescape=True))
    return {
        "items": [
            {"id": a.id, "phone": a.phone, "name": a.name, "role": a.role, "status": a.status, "created_at": a.created_at}
            for a in await db.scalars(query)
        ]
    }


@router.post("/staff/{kind}/{target_id}/{action}")
async def decide(kind: str, target_id: str, action: str, me: Staff, db: DB, body: DecisionIn | None = None):
    await hit("staff", me.id, 120, 60)
    handler = {
        ("seller", "approve"): _seller,
        ("seller", "reject"): _seller,
        ("listing", "approve"): _approve_lot,
        ("listing", "reject"): _reject_lot,
        ("report", "resolve"): _resolve_report,
        ("report", "cancel"): _cancel_reported,
        ("trade", "cancel"): _cancel_trade,
        ("account", "promote"): _set_role,
        ("account", "demote"): _set_role,
        ("rule", "remove"): _remove_rule,
    }.get((kind, action))
    if not handler:
        raise HTTPException(404, "Unknown decision")
    if kind in ("account", "rule") and me.role != "admin":
        raise HTTPException(403, "Administrators only")
    return await handler(db, me, target_id, action, body or DecisionIn())


async def _lock_account(db: DB, me: Account, account_id: str) -> Account:
    account = await db.scalar(select(Account).where(Account.id == account_id).with_for_update())
    if not account:
        raise HTTPException(404, "Account not found")
    if account.id == me.id:
        raise HTTPException(403, "You cannot decide on your own account or lots")
    return account


async def _seller(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    account = await _lock_account(db, me, target_id)
    if account.status != "pending":
        raise HTTPException(409, "This profile is not waiting for review")
    account.status = "approved" if action == "approve" else "rejected"
    record(db, me.id, account.id, account.status, state=account.status, **({"reason": body.reason} if body.reason else {}))
    await db.commit()
    await notify(db, "approval", account.id)
    return {"id": account.id, "status": account.status}


async def _approve_lot(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    await lock_policy(db, exclusive=False)
    lot = await _lock_lot(db, me, target_id)
    if lot.status != "pending":
        raise HTTPException(409, "This lot is not waiting for review")
    owner = await db.get(Account, lot.owner)
    if owner.status != "approved":
        raise HTTPException(409, "Approve the seller before publishing their lots")
    restricted, _ = screen(free_text(lot.data, lot.province, lot.district, lot.commune), await rule_terms(db))
    if restricted:
        raise HTTPException(409, "A restricted term prevents publication")
    files = [lot.data[k] for k in ("photo", "video", "certificate") if lot.data.get(k)]
    waiting = select(func.count()).select_from(Media).where(Media.id.in_(files), Media.ready.is_(False))
    if files and await db.scalar(waiting):
        raise HTTPException(409, "An attached file is still processing or was refused")
    if body.certificate_reviewed and not lot.data.get("certificate"):
        raise HTTPException(422, "This lot has no certificate to review")
    lot.status, lot.published_at = "available", now()
    lot.expires_at = lot.published_at + timedelta(days=get_settings().LISTING_DAYS)
    lot.certified = body.certificate_reviewed  # records document review only, never an animal's health
    record(db, me.id, lot.id, "approved", state="available", certified=lot.certified)
    await db.commit()
    await notify(db, "approval", lot.owner)
    return {"id": lot.id, "status": lot.status, "certified": lot.certified}


async def _reject_lot(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    lot = await _lock_lot(db, me, target_id)
    if lot.status not in ("pending", "available"):
        raise HTTPException(409, "Only a pending or available lot can be rejected")
    lot.status = "rejected"
    lot.data = lot.data | {"reason": body.reason or None}
    record(db, me.id, lot.id, "rejected", state="rejected", **({"reason": body.reason} if body.reason else {}))
    buyers = await close_open_offers(db, lot.id, None, "lot_unavailable")
    await db.commit()
    await notify(db, "approval", lot.owner)
    await notify(db, "offer", *buyers)
    return {"id": lot.id, "status": lot.status}


async def _lock_lot(db: DB, me: Account, lot_id: str) -> Listing:
    lot = await lock_lot(db, lot_id)
    if not lot:
        raise HTTPException(404, "Lot not found")
    if lot.owner == me.id:
        raise HTTPException(403, "You cannot decide on your own account or lots")
    return lot


async def _resolve_report(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    """Close a report. If it paused a reserved trade, the parties can confirm again."""
    report = await db.scalar(open_reports().where(Event.id == target_id).with_for_update())
    if not report:
        raise HTTPException(409, "This report is not open")
    lot = await lock_lot(db, report.target)
    record(db, me.id, report.target, "report_resolved", report=report.id, **({"reason": body.reason} if body.reason else {}))
    buyer = await db.scalar(select(Offer.buyer).where(Offer.id == report.body.get("dispute")))
    await db.commit()
    if buyer:
        await notify(db, "trade", buyer, lot.owner)
    return {"id": report.id, "status": "resolved"}


async def _cancel_reported(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    """End the reservation that this report pauses."""
    report = await db.scalar(open_reports().where(Event.id == target_id))
    if not report or not report.body.get("dispute"):
        raise HTTPException(409, "This report does not pause a trade")
    return await _cancel_trade(db, me, report.body["dispute"], action, body, report_id=target_id)


async def _cancel_trade(db: DB, me: Account, target_id: str, action: str, body: DecisionIn, report_id: str = "") -> dict:
    """End a reservation after staff looked into it, close its reports and send the lot back to review."""
    if len(body.reason) < 3:
        raise HTTPException(422, "Give a reason. Both parties see it.")
    lot_id = await db.scalar(select(Offer.lot).where(Offer.id == target_id))
    if not lot_id:
        raise HTTPException(404, "Trade not found")
    await lock_policy(db, exclusive=False)
    lot = await _lock_lot(db, me, lot_id)
    offer = await db.scalar(
        select(Offer).where(Offer.id == target_id).with_for_update().execution_options(populate_existing=True)
    )
    if offer.buyer == me.id:
        raise HTTPException(403, "You cannot decide on your own account or lots")
    if offer.status != "reserved":
        raise HTTPException(409, "This trade is not reserved")
    # Read under the listing lock: another moderator may have closed the report meanwhile.
    reports = (await db.scalars(open_reports().where(Event.target == lot.id, Event.body["dispute"].astext == offer.id))).all()
    if report_id and report_id not in {r.id for r in reports}:
        raise HTTPException(409, "This report is not open")
    await release(db, offer, lot, me.id, review=True, note=body.reason, by="staff")
    for r in reports:
        record(db, me.id, lot.id, "report_resolved", report=r.id, reason=body.reason)
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    return {"id": target_id, "status": "cancelled"}


async def _set_role(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    """Provision moderators. Administrators are created only from the server command line."""
    account = await _lock_account(db, me, target_id)
    if action == "promote" and account.role in ("buyer", "seller"):
        account.role = "moderator"
    elif action == "demote" and account.role == "moderator":
        account.role = "buyer" if account.status == "new" else "seller"
    else:
        raise HTTPException(409, "This role cannot be changed")
    record(db, me.id, account.id, "role", state=account.role)
    await db.commit()
    return {"id": account.id, "role": account.role}


@router.post("/rules", status_code=201)
async def add_rule(body: RuleIn, me: Admin, db: DB):
    """Add a restricted term and pull every published lot that matches it back to review."""
    term = normalise(body.text)
    if len(term) < 3:
        raise HTTPException(422, "Use at least three letters")
    await lock_policy(db, exclusive=True)
    if term in {normalise(t) for t in (*RESTRICTED, *await rule_terms(db))}:
        raise HTTPException(409, "This term is already restricted")
    rule = record(db, me.id, "policy", "rule", text=body.text, state="active")
    owners, buyers = [], []
    published = (await db.scalars(select(Listing).where(Listing.status == "available").order_by(Listing.id))).all()
    for candidate in published:
        if not screen(free_text(candidate.data, candidate.province, candidate.district, candidate.commune), [body.text])[0]:
            continue
        lot = await lock_lot(db, candidate.id)
        if lot.status != "available":  # reserved or removed while we scanned
            continue
        lot.status, lot.certified = "pending", False
        lot.data = lot.data | {"flags": [*lot.data.get("flags", []), f"restricted:{body.text}"]}
        record(db, None, lot.id, "requeued", state="pending", reason="new_rule")
        owners.append(lot.owner)
        buyers += await close_open_offers(db, lot.id, None, "lot_unavailable")
    await db.commit()
    await notify(db, "approval", *owners)
    await notify(db, "offer", *buyers)
    return {"id": rule.id, "text": body.text, "requeued": len(owners)}


async def _remove_rule(db: DB, me: Account, target_id: str, action: str, body: DecisionIn) -> dict:
    await lock_policy(db, exclusive=True)
    rule = next((r for r in await active_rules(db) if r.id == target_id), None)
    if not rule:
        raise HTTPException(404, "Rule not found")
    record(db, me.id, "policy", "rule_removed", rule=rule.id, text=rule.body["text"], state="removed")
    await db.commit()
    return {"id": rule.id, "status": "removed"}
