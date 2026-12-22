"""Catalog, listing wizard, discovery and reporting (FR-3, FR-4, FR-6, FR-7, FR-8, FR-9, FR-16)."""
import json
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Bundle

from app.core.config import get_settings
from app.core.deps import DB, STAFF, Me, Trader, Viewer
from app.core.redis import hit, limit_ip
from app.models import Account, Listing, Media, Offer, now
from app.services.blocks import blocked_by
from app.services.events import notify, record
from app.services.lots import close_open_offers, is_public, lock_lot, lot_out
from app.services.places import districts, resolve
from app.services.policy import PROVINCES, SPECIES, free_text, normalise, rule_terms, screen
from app.services.pricing import both, check_amount, to_usd

router = APIRouter(tags=["listings"])
PAGE = 24
# Only what a result card shows. Plain rows cost far less than tracked objects on the busiest route (NFR-01).
CARD = Bundle(
    "lot", Listing.id, Listing.status, Listing.species, Listing.province, Listing.district, Listing.commune, Listing.data,
    Listing.total, Listing.rate, Listing.certified, Listing.created_at, Listing.expires_at,
)  # fmt: skip
SELLER = Bundle("seller", Account.id, Account.name, Account.status, Account.contact)

Short = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]


class ListingIn(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=120)]
    species: str
    breed: Short
    age: int = Field(ge=0, le=600, description="Age in months")
    kg: Decimal = Field(gt=0, le=5000, decimal_places=2, description="Average weight of one animal")
    sex: Literal["male", "female", "mixed", "unknown"]
    quantity: int = Field(ge=1, le=100_000)
    vaccine: Note = ""
    lineage: Note = ""
    notes: Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)] = ""
    contact: Literal["chat", "public"] = "chat"
    price: Decimal = Field(gt=0, le=1_000_000_000, decimal_places=2, description="Price of one animal")
    currency: Literal["USD", "KHR"]
    negotiable: bool = False
    province: str
    district: Short
    commune: Short
    photo: str | None = None
    video: str | None = None
    certificate: str | None = None

    @field_validator("species")
    @classmethod
    def known_species(cls, v: str) -> str:
        if v not in SPECIES:
            raise ValueError("Unknown species")
        return v

    @field_validator("province")
    @classmethod
    def known_province(cls, v: str) -> str:
        if v not in PROVINCES:
            raise ValueError("Unknown province")
        return v

    @model_validator(mode="after")
    def known_place(self):
        district, commune = resolve(self.province, self.district, self.commune)
        if not district:
            raise ValueError("Choose a district of this province")
        if not commune:
            raise ValueError("Choose a commune of this district")
        self.district, self.commune = district[0], commune[0]
        return self


class ReportIn(BaseModel):
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=1000)]


@router.get("/places")
async def places():
    def rows(source: dict[str, tuple[str, str]]) -> list[dict]:
        return [{"code": code, "en": en, "km": km} for code, (en, km) in source.items()]

    s = get_settings()
    return {"provinces": rows(PROVINCES), "species": rows(SPECIES), "khr_per_usd": str(s.KHR_PER_USD), "demo": s.DEMO}


@router.get("/places/{province}")
async def places_in(province: str, response: Response):
    """Districts of one province with their communes."""
    rows = districts(province)
    if rows is None:
        raise HTTPException(404, "Unknown province")
    response.headers["Cache-Control"] = "public, max-age=86400"
    return {"districts": rows}


@router.get("/listings", dependencies=[Depends(limit_ip("search", 240, 60))])
async def search(
    db: DB,
    q: Annotated[str, Query(max_length=100)] = "",
    species: Annotated[str, Query(max_length=16)] = "",
    province: Annotated[str, Query(max_length=32)] = "",
    district: Annotated[str, Query(max_length=80)] = "",
    commune: Annotated[str, Query(max_length=80)] = "",
    low: Annotated[Decimal | None, Query(ge=0, description="Lowest price of the whole lot in USD")] = None,
    high: Annotated[Decimal | None, Query(ge=0, description="Highest price of the whole lot in USD")] = None,
    verified: bool = False,
    certified: bool = False,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
):
    query = (
        select(CARD, SELLER)
        .select_from(Listing)
        .join(Account, Account.id == Listing.owner)
        .where(Listing.status == "available", Listing.expires_at > now())
    )
    for word in normalise(q).split():
        query = query.where(Listing.search.contains(word, autoescape=True))
    if species:
        query = query.where(Listing.species == species)
    if province:
        query = query.where(Listing.province == province)
    d, c = resolve(province, district, commune)  # accepts Khmer names when the province is given
    if district.strip():
        query = query.where(func.lower(Listing.district) == (d[0] if d else district.strip()).lower())
    if commune.strip():
        query = query.where(func.lower(Listing.commune) == (c[0] if c else commune.strip()).lower())
    if low is not None:
        query = query.where(Listing.usd >= low)
    if high is not None:
        query = query.where(Listing.usd <= high)
    if verified:
        query = query.where(Account.status == "approved")
    if certified:
        query = query.where(Listing.certified)
    rows = (await db.execute(query.order_by(Listing.published_at.desc(), Listing.id).offset(offset).limit(PAGE + 1))).all()
    page = {
        "items": [lot_out(lot, owner) for lot, owner in rows[:PAGE]],
        "next_offset": offset + PAGE if len(rows) > PAGE else None,
    }
    # Written directly: FastAPI's generic encoder took a third of the time of this busiest route (NFR-01).
    return Response(json.dumps(page, default=datetime.isoformat, ensure_ascii=False), media_type="application/json")


@router.get("/listings/mine")
async def my_lots(me: Trader, db: DB):
    lots = (await db.scalars(select(Listing).where(Listing.owner == me.id).order_by(Listing.created_at.desc()).limit(200))).all()
    return {"items": [lot_out(lot, me, private=True) for lot in lots]}


@router.get("/listings/{lot_id}")
async def detail(lot_id: str, viewer: Viewer, db: DB):
    row = (
        await db.execute(select(Listing, Account).join(Account, Account.id == Listing.owner).where(Listing.id == lot_id))
    ).first()
    if not row:
        raise HTTPException(404, "Lot not found")
    lot, owner = row
    private = viewer is not None and (viewer.id == lot.owner or viewer.role in STAFF)
    if not private and not is_public(lot) and not (viewer and await _takes_part(db, viewer.id, lot_id)):
        raise HTTPException(404, "Lot not found")
    out = lot_out(lot, owner, private)
    if viewer:
        out["blocked"] = lot.owner in await blocked_by(db, viewer.id)
    return out


async def _takes_part(db: DB, account_id: str, lot_id: str) -> bool:
    return await db.scalar(select(Offer.id).where(Offer.lot == lot_id, Offer.buyer == account_id).limit(1)) is not None


async def _attach(db: DB, me: Account, media_id: str | None, kind: str, lot_id: str) -> None:
    if not media_id:
        return
    media = await db.scalar(select(Media).where(Media.id == media_id).with_for_update())
    if not media or media.owner != me.id or media.kind != kind:
        raise HTTPException(422, "Attached file not found")
    if media.ref:
        raise HTTPException(409, "This file is already used by another lot")
    if media.error:
        raise HTTPException(422, "An attached file was refused. Upload it again.")
    media.ref = lot_id


@router.post("/listings", status_code=201)
async def create(body: ListingIn, me: Trader, db: DB):
    if me.role != "seller" or me.status not in ("pending", "approved"):
        raise HTTPException(403, "Submit a farm profile before listing animals")
    await hit("listing", me.id, 20, 3600)
    s = get_settings()
    price = check_amount(body.price, body.currency)
    total = price * body.quantity
    usd = to_usd(total, body.currency, s.KHR_PER_USD)

    restricted, review = screen(free_text(body.model_dump(), body.province, body.district, body.commune), await rule_terms(db))
    flags = [f"restricted:{t}" for t in restricted] + [f"review:{t}" for t in review]
    if usd >= s.REVIEW_THRESHOLD_USD:
        flags.append("high_value")

    district, commune = resolve(body.province, body.district, body.commune)
    data = body.model_dump(exclude={"species", "province", "district", "commune"}) | {
        "price": str(price),
        "kg": str(body.kg),
        "unit": both(price, body.currency, s.KHR_PER_USD),
        "flags": flags,
    }
    lot = Listing(
        owner=me.id,
        species=body.species,
        province=body.province,
        district=body.district,
        commune=body.commune,
        status="pending",
        search=normalise(
            " ".join(
                [body.title, body.breed, *SPECIES[body.species], *PROVINCES[body.province], *district[:2], *commune, body.notes]
            )
        ),
        data=data,
        total=total,
        usd=usd,
        rate=s.KHR_PER_USD,
    )
    db.add(lot)
    await db.flush()
    for kind in ("photo", "video", "certificate"):
        await _attach(db, me, getattr(body, kind), kind, lot.id)
    record(db, me.id, lot.id, "submitted", state="pending")
    await db.commit()
    return lot_out(lot, me, private=True)


@router.post("/listings/{lot_id}/withdraw")
async def withdraw(lot_id: str, me: Trader, db: DB):
    """The seller ends an available or pending lot early. It becomes `expired`."""
    lot = await lock_lot(db, lot_id)
    if not lot or lot.owner != me.id:
        raise HTTPException(404, "Lot not found")
    if lot.status not in ("pending", "available"):
        raise HTTPException(409, "Only a pending or available lot can be withdrawn")
    lot.status = "expired"
    record(db, me.id, lot.id, "withdrawn", state="expired")
    buyers = await close_open_offers(db, lot.id, me.id, "lot_unavailable")
    await db.commit()
    await notify(db, "offer", *buyers)
    return lot_out(lot, me, private=True)


@router.post("/report/{lot_id}", status_code=201)
async def report(lot_id: str, body: ReportIn, me: Me, db: DB):
    await hit("report", me.id, 10, 3600)
    lot = await lock_lot(db, lot_id)
    offer = await db.scalar(
        select(Offer)
        .where(Offer.lot == lot_id, or_(Offer.buyer == me.id, (lot.owner if lot else "") == me.id))
        .order_by(Offer.status.in_(("reserved", "sold")).desc())
        .limit(1)
    )
    if not lot or not (is_public(lot) or offer or lot.owner == me.id):
        raise HTTPException(404, "Lot not found")
    # A report from inside a reserved trade is a dispute: confirmations wait for staff.
    dispute = offer.id if offer and offer.status == "reserved" else None
    event = record(db, me.id, lot.id, "report", reason=body.reason, **({"dispute": dispute} if dispute else {}))
    await db.commit()
    if dispute:
        await notify(db, "trade", offer.buyer, lot.owner)
    return {"id": event.id, "paused": dispute is not None}
