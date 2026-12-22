"""Lot rules shared by the seller, staff and worker paths."""
from datetime import datetime

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Listing, Offer, now
from app.services.events import record
from app.services.places import resolve
from app.services.policy import free_text, rule_terms, screen
from app.services.pricing import both

# Publishing and adding a restricted term must not overlap, or a lot could slip past a new rule.
POLICY_LOCK = 7301


async def lock_policy(db: AsyncSession, exclusive: bool) -> None:
    fn = "pg_advisory_xact_lock" if exclusive else "pg_advisory_xact_lock_shared"
    await db.execute(text(f"select {fn}(:k)"), {"k": POLICY_LOCK})


async def lock_lot(db: AsyncSession, lot_id: str) -> Listing | None:
    """Every trade change locks the listing first and its offers second."""
    return await db.scalar(
        select(Listing).where(Listing.id == lot_id).with_for_update().execution_options(populate_existing=True)
    )


async def close_open_offers(
    db: AsyncSession, lot_id: str, actor: str | None, reason: str, keep: str = ""
) -> list[str]:
    """Close the remaining proposals in the caller's transaction and return the buyers to notify."""
    rows = (
        await db.scalars(
            select(Offer)
            .where(Offer.lot == lot_id, Offer.status == "open", Offer.id != keep)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).all()
    for offer in rows:
        offer.status = "closed"
        record(db, actor, offer.id, "closed", state="closed", reason=reason)
    return [o.buyer for o in rows]


async def release(db: AsyncSession, offer: Offer, lot: Listing, actor: str, review: bool = False, **body) -> None:
    """Cancel a reservation. The caller holds the policy lock, then the listing, then the offer.

    The lot goes back on sale only while its period lasts and its text still passes the current terms.
    """
    offer.status = "closed"
    record(db, actor, offer.id, "cancelled", state="closed", **body)
    restricted, _ = screen(free_text(lot.data, lot.province, lot.district, lot.commune), await rule_terms(db))
    if restricted or review:
        lot.status, lot.certified = "pending", False
        lot.data = lot.data | {"flags": [*lot.data.get("flags", []), *(f"restricted:{t}" for t in restricted)]}
        record(db, actor, lot.id, "requeued", state="pending", reason="trade_cancelled")
    elif lot.expires_at <= now():
        lot.status = "expired"
        record(db, None, lot.id, "expired", state="expired")
    else:
        lot.status = "available"
        record(db, actor, lot.id, "relisted", state="available", reason="trade_cancelled")


def is_public(lot: Listing, at: datetime | None = None) -> bool:
    return lot.status == "available" and lot.expires_at is not None and lot.expires_at > (at or now())


def lot_out(lot: Listing, owner: Account, private: bool = False) -> dict:
    d = lot.data
    district, commune = resolve(lot.province, lot.district, lot.commune)
    fields = ("title", "breed", "age", "kg", "sex", "quantity", "vaccine", "lineage", "notes", "price", "currency", "negotiable")
    out = {
        "id": lot.id,
        "status": lot.status,
        "species": lot.species,
        **{k: d.get(k) for k in fields},
        "total": f"{lot.total:.2f}",
        "rate": f"{lot.rate:.4f}",
        "unit_price": d["unit"],
        "lot_price": both(lot.total, d["currency"], lot.rate),
        "province": lot.province,
        "district": lot.district,
        "commune": lot.commune,
        "district_km": district[1] if district else lot.district,
        "commune_km": commune[1] if commune else lot.commune,
        "photo": d.get("photo"),
        "video": d.get("video"),
        "certified": lot.certified,
        "seller": {
            "id": owner.id,
            "name": owner.name,
            "verified": owner.status == "approved",
            # Shown only when the seller chose to publish a contact for this lot.
            "contact": owner.contact if d["contact"] == "public" else None,
        },
        "created_at": lot.created_at,
        "expires_at": lot.expires_at,
    }
    if private:
        out |= {"certificate": d.get("certificate"), "flags": d.get("flags", []), "reason": d.get("reason"), "contact": d["contact"]}
    return out
