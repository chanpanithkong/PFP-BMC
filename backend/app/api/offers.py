"""Negotiation, chat, reservation, deposit evidence, handover and ratings (FR-10 to FR-15)."""
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, or_, select

from app.core.config import get_settings
from app.core.deps import DB, Trader
from app.core.redis import hit
from app.models import Account, Event, Listing, Offer
from app.services.blocks import blocked_by, disputed, either_blocks
from app.services.events import enqueue, notify, record
from app.services.lots import close_open_offers, is_public, lock_lot, lock_policy, lot_out, release
from app.services.media import receive
from app.services.pricing import both, check_amount

router = APIRouter(tags=["offers"])
THREADS = 30
EVENTS_PER_THREAD = 200


class AmountIn(BaseModel):
    amount: Decimal = Field(gt=0, lt=Decimal("1e16"), decimal_places=2, description="Whole lot, in the lot's currency")


class MessageIn(BaseModel):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class CancelIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


async def limited(me: Trader) -> Account:
    await hit("trade", me.id, 60, 60)
    return me


Actor = Annotated[Account, Depends(limited)]


@router.post("/listings/{lot_id}/offers", status_code=201)
async def open_offer(lot_id: str, body: AmountIn, me: Actor, db: DB):
    lot = await lock_lot(db, lot_id)
    if not lot or (lot.owner != me.id and lot.status in ("pending", "rejected")):
        raise HTTPException(404, "Lot not found")
    if lot.owner == me.id:
        raise HTTPException(403, "You cannot make an offer on your own lot")
    if not is_public(lot):
        raise HTTPException(409, "This lot is no longer available")
    if await either_blocks(db, me.id, lot.owner):
        raise HTTPException(403, "You cannot negotiate with this account")
    amount = check_amount(body.amount, lot.data["currency"])
    if not lot.data["negotiable"] and amount != lot.total:
        raise HTTPException(422, "This lot has a fixed price. Offer the full lot total.")
    if await db.scalar(select(Offer.id).where(Offer.lot == lot.id, Offer.buyer == me.id, Offer.status == "open")):
        raise HTTPException(409, "You already have an open offer on this lot")
    offer = Offer(lot=lot.id, buyer=me.id, turn=lot.owner, amount=amount, status="open")
    db.add(offer)
    await db.flush()
    record(db, me.id, offer.id, "offer", state="open", amount=str(amount))
    await db.commit()
    await notify(db, "offer", lot.owner)
    return await _one(db, offer.id, me)


@router.get("/offers")
async def threads(me: Trader, db: DB, offset: Annotated[int, Query(ge=0, le=100_000)] = 0):
    last = select(Event.target, func.max(Event.created_at).label("at")).group_by(Event.target).subquery()
    ids = (
        await db.scalars(
            select(Offer.id)
            .join(Listing, Listing.id == Offer.lot)
            .join(last, last.c.target == Offer.id)
            .where(or_(Offer.buyer == me.id, Listing.owner == me.id))
            .order_by(last.c.at.desc(), Offer.id)
            .offset(offset)
            .limit(THREADS + 1)
        )
    ).all()
    return {
        "items": await _threads(db, ids[:THREADS], me),
        "next_offset": offset + THREADS if len(ids) > THREADS else None,
    }


async def _one(db: DB, offer_id: str, me: Account) -> dict:
    return (await _threads(db, [offer_id], me))[0]


async def _threads(db: DB, ids: list[str], me: Account) -> list[dict]:
    if not ids:
        return []
    rows = (await db.execute(select(Offer, Listing).join(Listing, Listing.id == Offer.lot).where(Offer.id.in_(ids)))).all()
    people = {a for offer, lot in rows for a in (offer.buyer, lot.owner)}
    accounts = {a.id: a for a in (await db.scalars(select(Account).where(Account.id.in_(people)))).all()}
    rank = func.row_number().over(partition_by=Event.target, order_by=Event.created_at.desc()).label("n")
    recent = select(Event.id, rank).where(Event.target.in_(ids)).subquery()
    events: dict[str, list[dict]] = {i: [] for i in ids}
    for e in await db.scalars(
        select(Event).join(recent, recent.c.id == Event.id).where(recent.c.n <= EVENTS_PER_THREAD).order_by(Event.created_at)
    ):
        events[e.target].append(
            {"id": e.id, "kind": e.kind, "at": e.created_at, "mine": e.actor == me.id, "system": e.actor is None, "body": e.body}
        )
    my_blocks = await blocked_by(db, me.id)
    out = {}
    for offer, lot in rows:
        other = accounts[lot.owner if offer.buyer == me.id else offer.buyer]
        out[offer.id] = {
            "id": offer.id,
            "status": offer.status,
            "amount": str(offer.amount),
            "price": both(offer.amount, lot.data["currency"], lot.rate),
            "my_turn": offer.status == "open" and offer.turn == me.id,
            "i_am": "buyer" if offer.buyer == me.id else "seller",
            "counterparty": {"id": other.id, "name": other.name, "verified": other.status == "approved"},
            "blocked": other.id in my_blocks,
            "disputed": offer.status == "reserved" and await disputed(db, offer.id, lot.id),
            "listing": lot_out(lot, accounts[lot.owner]),
            "events": events[offer.id],
        }
    return [out[i] for i in ids if i in out]


async def _lock(db: DB, offer_id: str, me: Account) -> tuple[Offer, Listing]:
    lot_id = await db.scalar(select(Offer.lot).where(Offer.id == offer_id))
    lot = await lock_lot(db, lot_id) if lot_id else None
    offer = await db.scalar(
        select(Offer).where(Offer.id == offer_id).with_for_update().execution_options(populate_existing=True)
    )
    if not lot or not offer or me.id not in (offer.buyer, lot.owner):
        raise HTTPException(404, "Conversation not found")
    return offer, lot


def _other(offer: Offer, lot: Listing, me: Account) -> str:
    return lot.owner if me.id == offer.buyer else offer.buyer


def _my_turn(offer: Offer, me: Account) -> None:
    if offer.status != "open":
        raise HTTPException(409, "This offer is closed")
    if offer.turn != me.id:
        raise HTTPException(403, "Wait for the other party to respond")


def _reserved(offer: Offer) -> None:
    if offer.status != "reserved":
        raise HTTPException(409, "This trade is not reserved")


@router.post("/offers/{offer_id}/counter")
async def counter(offer_id: str, body: AmountIn, me: Actor, db: DB):
    offer, lot = await _lock(db, offer_id, me)
    _my_turn(offer, me)
    if not is_public(lot):
        raise HTTPException(409, "This lot is no longer available")
    if not lot.data["negotiable"]:
        raise HTTPException(422, "This lot has a fixed price. Offer the full lot total.")
    offer.amount = check_amount(body.amount, lot.data["currency"])
    offer.turn = _other(offer, lot, me)
    record(db, me.id, offer.id, "counter", state="open", amount=str(offer.amount))
    await db.commit()
    await notify(db, "offer", offer.turn)
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/accept")
async def accept(offer_id: str, me: Actor, db: DB):
    """The listing lock makes acceptance serial, so one buyer wins the whole lot (FR-12)."""
    offer, lot = await _lock(db, offer_id, me)
    _my_turn(offer, me)
    if not is_public(lot):
        raise HTTPException(409, "This lot is no longer available")
    offer.status = lot.status = "reserved"
    record(db, me.id, offer.id, "accepted", state="reserved", amount=str(offer.amount))
    record(db, me.id, lot.id, "reserved", state="reserved")
    losers = await close_open_offers(db, lot.id, None, "lot_reserved", keep=offer.id)
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    await notify(db, "offer", *losers)
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/decline")
async def decline(offer_id: str, me: Actor, db: DB):
    offer, lot = await _lock(db, offer_id, me)
    _my_turn(offer, me)
    offer.status = "closed"
    record(db, me.id, offer.id, "closed", state="closed", reason="declined")
    await db.commit()
    await notify(db, "offer", _other(offer, lot, me))
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/message")
async def message(offer_id: str, body: MessageIn, me: Actor, db: DB):
    offer, lot = await _lock(db, offer_id, me)
    # A cancelled trade keeps its chat: the parties may still have to return a deposit.
    if offer.status == "closed" and not await _happened(db, offer, "cancelled"):
        raise HTTPException(409, "This offer is closed")
    if await either_blocks(db, offer.buyer, lot.owner):
        raise HTTPException(403, "Messages are blocked between these accounts")
    record(db, me.id, offer.id, "message", text=body.text)
    await db.commit()
    await notify(db, "message", offer.buyer, lot.owner)
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/intent")
async def intent(offer_id: str, body: AmountIn, me: Actor, db: DB):
    """Record a deposit intent. No provider is live, so this never reports a payment (FR-13)."""
    offer, lot = await _lock(db, offer_id, me)
    if me.id != offer.buyer:
        raise HTTPException(403, "Only the buyer can do this")
    _reserved(offer)
    amount = check_amount(body.amount, lot.data["currency"])
    if amount > offer.amount:
        raise HTTPException(422, "The deposit cannot exceed the agreed amount")
    provider = get_settings().KHQR_PROVIDER
    event = record(
        db, me.id, offer.id, "intent",
        amount=str(amount), currency=lot.data["currency"], provider=provider,
        status="unavailable" if provider == "disabled" else "unverified", paid=False,
    )  # fmt: skip
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    return {"id": event.id, "qr": None, **event.body}


@router.post("/offers/{offer_id}/receipt", status_code=202)
async def receipt(offer_id: str, file: UploadFile, me: Actor, db: DB):
    """Store deposit evidence. The trade state does not change (FR-13)."""
    await hit("upload", me.id, 40, 600)
    offer, lot = await _lock(db, offer_id, me)
    if me.id != offer.buyer:
        raise HTTPException(403, "Only the buyer can do this")
    _reserved(offer)
    media = await receive(db, me, file, "receipt", ref=offer.id)
    record(db, me.id, offer.id, "receipt", media=media.id)
    await db.commit()
    await enqueue("process_media", media.id)
    await notify(db, "trade", offer.buyer, lot.owner)
    return await _one(db, offer.id, me)


async def _happened(db: DB, offer: Offer, kind: str) -> bool:
    return await db.scalar(select(Event.id).where(Event.target == offer.id, Event.kind == kind).limit(1)) is not None


async def _already(db: DB, offer: Offer, me: Account, kind: str) -> bool:
    query = select(Event.id).where(Event.target == offer.id, Event.kind == kind, Event.actor == me.id)
    return await db.scalar(query.limit(1)) is not None


@router.post("/offers/{offer_id}/confirm")
async def confirm(offer_id: str, me: Actor, db: DB):
    """Each party confirms collection after inspection. The second confirmation completes the sale (FR-14)."""
    offer, lot = await _lock(db, offer_id, me)
    _reserved(offer)
    if await disputed(db, offer.id, lot.id):
        raise HTTPException(409, "This trade is paused while staff review a report")
    if await _already(db, offer, me, "confirm"):
        raise HTTPException(409, "You already confirmed this trade")
    second = await _happened(db, offer, "confirm")
    if second:
        offer.status = lot.status = "sold"
    record(db, me.id, offer.id, "confirm", state=offer.status)
    if second:
        record(db, me.id, lot.id, "sold", state="sold")
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/cancel")
async def cancel(offer_id: str, body: CancelIn, me: Actor, db: DB):
    """Either party may end a reservation until someone confirms collection. After that only staff can."""
    await lock_policy(db, exclusive=False)
    offer, lot = await _lock(db, offer_id, me)
    _reserved(offer)
    if await disputed(db, offer.id, lot.id):
        raise HTTPException(409, "This trade is paused while staff review a report")
    if await _happened(db, offer, "confirm"):
        raise HTTPException(409, "Collection is already confirmed by one side. Report a problem so that staff can decide.")
    # `note` is for the two participants. The audit log shows `reason` only.
    await release(db, offer, lot, me.id, note=body.reason)
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    return await _one(db, offer.id, me)


@router.post("/offers/{offer_id}/review")
async def review(offer_id: str, body: ReviewIn, me: Actor, db: DB):
    offer, lot = await _lock(db, offer_id, me)
    if offer.status != "sold":
        raise HTTPException(409, "Rate the trade after both parties confirm it")
    if await _already(db, offer, me, "review"):
        raise HTTPException(409, "You already rated this trade")
    record(db, me.id, offer.id, "review", rating=body.rating, **({"text": body.text} if body.text else {}))
    await db.commit()
    await notify(db, "trade", offer.buyer, lot.owner)
    return await _one(db, offer.id, me)
