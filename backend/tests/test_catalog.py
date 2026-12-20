"""AT-3 Catalog, AT-4 Wizard, AT-6 Location, AT-7 Discovery, AT-8 Pricing, AT-9 Moderation."""
import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import update

from app.core.database import SessionLocal
from app.models import Listing, now
from app.services.policy import SPECIES, screen
from app.worker import expire_listings


async def test_at3_species_and_breed_screening(world):
    places = (await world.c.get("/api/places")).json()
    assert {s["code"] for s in places["species"]} == set(SPECIES) and len(SPECIES) == 11
    seller = await world.seller()
    await world.lot(seller, publish=False, species="duck")
    await seller.post("/listings", {**_lot(), "species": "tiger"}, 422)

    koi = await world.lot(seller, publish=False, species="fish", title="Ornamental koi", breed="Koi")
    assert {"review:koi", "review:ornamental"} <= set(koi["flags"]) and koi["status"] == "pending"
    fighter = await world.lot(seller, publish=False, species="chicken", title="Rooster", notes="Trained to fight")
    assert "restricted:trained to fight" in fighter["flags"]


def _lot():
    from tests.conftest import LOT

    return dict(LOT)


@pytest.mark.parametrize(
    "text,hit",
    [
        ("Champion for COCK-FIGHTING", True),
        ("wild\u200blife rescue", True),
        ("មាន់សម្រាប់ជល់មាន់", True),
        ("Pangolins for sale", True),
        ("ខ្លាញ់ជ្រូក pork fat", False),  # contains the letters of "tiger" in Khmer, but means fat
        ("Cottered nest boxes", False),
        ("Healthy layer hens", False),
    ],
)
def test_screening_terms(text, hit):
    assert bool(screen([text])[0]) is hit


async def test_at4_wizard_fields_persist_and_zero_quantity_fails(world):
    seller = await world.seller()
    lot = await world.lot(seller)
    saved = (await world.c.get(f"/api/listings/{lot['id']}")).json()
    assert saved["quantity"] == 20
    for field in ("breed", "age", "kg", "sex", "vaccine", "lineage"):
        assert saved[field] == _lot()[field]
    for bad in ({"quantity": 0}, {"kg": "0"}, {"sex": "other"}, {"price": "0"}, {"price": "2.005"}, {"province": "bangkok"}):
        await seller.post("/listings", _lot() | bad, 422)
    await seller.post("/listings", _lot() | {"currency": "KHR", "price": "8200.50"}, 422)


async def test_at4_contact_preference(world):
    seller = await world.seller()
    lot = await world.lot(seller, contact="public")
    assert (await world.c.get(f"/api/listings/{lot['id']}")).json()["seller"]["contact"] == "t.me/sokfarm"


async def test_only_sellers_with_a_profile_can_list(world):
    buyer, staff = await world.user(), await world.staff()
    await buyer.post("/listings", _lot(), 403)
    await staff.post("/listings", _lot(), 403)
    assert (await world.c.post("/api/listings", json=_lot())).status_code == 401


async def test_at6_location_filters_narrow(world):
    assert len((await world.c.get("/api/places")).json()["provinces"]) == 25
    seller = await world.seller()
    a = await world.lot(seller, district="Banan", commune="Kantueu Pir")
    b = await world.lot(seller, district="Banan", commune="Phnum Sampov")
    c = await world.lot(seller, district="Thma Koul", commune="Ta Pung")
    d = await world.lot(seller, province="siem-reap", district="Puok", commune="Puok")

    async def ids(**kw):
        return {x["id"] for x in await world.search(**kw)}

    assert await ids(province="battambang") == {a["id"], b["id"], c["id"]}
    assert await ids(province="siem-reap") == {d["id"]}
    assert await ids(province="battambang", district="banan") == {a["id"], b["id"]}
    assert await ids(province="battambang", district="Banan", commune="phnum") == {b["id"]}
    assert await ids(district="%") == set()


async def test_at7_both_scripts_and_combined_filters(world):
    seller = await world.seller()
    khmer = await world.lot(seller, title="លក់ទាពូជខ្មែរ ២០ក្បាល", price="3.00")
    cheap = await world.lot(seller, title="Cheap ducks")
    assert [x["id"] for x in await world.search(q="ពូជខ្មែរ")] == [khmer["id"]]
    assert [x["id"] for x in await world.search(q="CHEAP")] == [cheap["id"]]
    assert len(await world.search(q="ទា")) == 2  # the Khmer species name finds English lots too
    assert [x["id"] for x in await world.search(low=50, high=70, verified=True)] == [khmer["id"]]
    assert await world.search(low=50, high=70, certified=True) == []
    assert await world.search(species="goat") == []


async def test_at7_pending_and_expired_never_appear(world):
    seller = await world.seller()
    pending = await world.lot(seller, publish=False)
    live = await world.lot(seller)
    assert [x["id"] for x in await world.search()] == [live["id"]]
    assert (await world.c.get(f"/api/listings/{pending['id']}")).status_code == 404

    async with SessionLocal() as db:
        await db.execute(update(Listing).where(Listing.id == live["id"]).values(expires_at=now() - timedelta(seconds=1)))
        await db.commit()
    # Hidden at once, even before the worker records the timeout.
    assert await world.search() == []
    assert (await world.c.get(f"/api/listings/{live['id']}")).status_code == 404
    buyer = await world.user()
    await buyer.post(f"/listings/{live['id']}/offers", {"amount": "40"}, 409)
    assert await expire_listings({}) == 1
    assert (await world.events(live["id"]))[-1].body["state"] == "expired"


async def test_listings_last_thirty_days(world):
    lot = await world.lot(await world.seller())
    async with SessionLocal() as db:
        row = await db.get(Listing, lot["id"])
    assert row.expires_at - row.published_at == timedelta(days=30)


async def test_search_pages(world):
    seller = await world.seller()
    from app.core.redis import rds

    for i in range(26):
        await rds.flushdb()
        await world.lot(seller, title=f"Ducks number {i}")
    first = (await world.c.get("/api/listings")).json()
    second = (await world.c.get("/api/listings", params={"offset": first["next_offset"]})).json()
    assert (len(first["items"]), len(second["items"]), second["next_offset"]) == (24, 2, None)
    assert not {x["id"] for x in first["items"]} & {x["id"] for x in second["items"]}


async def test_at8_server_side_prices(world):
    seller = await world.seller()
    usd = await world.lot(seller, publish=False)
    assert usd["lot_price"] == {"usd": "40.00", "khr": "164000"}
    assert usd["unit_price"] == {"usd": "2.00", "khr": "8200"}
    assert usd["rate"].startswith("4100")
    khr = await world.lot(seller, publish=False, currency="KHR", price="8200")
    assert khr["total"] == "164000.00" and khr["lot_price"] == {"usd": "40.00", "khr": "164000"}


async def test_at9_high_value_stays_pending_and_is_prioritised(world):
    seller, staff = await world.seller(), await world.staff()
    below = await world.lot(seller, publish=False, price="49.99")
    at = await world.lot(seller, publish=False, price="50.00")
    assert "high_value" not in below["flags"] and "high_value" in at["flags"]
    assert at["status"] == "pending" and await world.search() == []
    assert [x["id"] for x in (await staff.get("/staff"))["queue"]["listings"]] == [at["id"], below["id"]]


async def test_at9_restricted_match_blocks_direct_approval(world):
    seller, staff = await world.seller(), await world.staff()
    lot = await world.lot(seller, publish=False, notes="Includes one pangolin")
    await staff.post(f"/staff/listing/{lot['id']}/approve", {}, 409)
    assert await world.search() == []


async def test_lot_needs_a_verified_seller(world):
    seller, staff = await world.user(), await world.staff()
    await seller.post("/profile", {"name": "New farm", "contact": "x"})
    lot = await world.lot(seller, publish=False)
    await staff.post(f"/staff/listing/{lot['id']}/approve", {}, 409)


async def test_new_rule_requeues_published_lots_and_closes_offers(world):
    seller, staff, buyer, moderator = await world.seller(), await world.staff(), await world.user(), await world.user("moderator")
    lot = await world.lot(seller, notes="Sold with growth hormone")
    other = await world.lot(seller)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 201)
    await moderator.post("/rules", {"text": "growth hormone"}, 403)
    rule = await staff.post("/rules", {"text": "Growth Hormone"}, 201)
    assert rule["requeued"] == 1
    assert [x["id"] for x in await world.search()] == [other["id"]]
    assert (await buyer.thread(offer["id"]))["status"] == "closed"
    await staff.post(f"/staff/listing/{lot['id']}/approve", {}, 409)
    await staff.post("/rules", {"text": "growth  hormone"}, 409)
    await staff.post(f"/staff/rule/{rule['id']}/remove", {})
    await staff.post(f"/staff/listing/{lot['id']}/approve", {})


async def test_rule_and_approval_never_overlap(world):
    """Whichever commits first, a lot that matches the new rule must not end up public."""
    seller, staff = await world.seller(), await world.staff()
    for i in range(5):
        lot = await world.lot(seller, publish=False, notes=f"contains banned{i}x")
        await asyncio.gather(
            world.c.post(f"/api/staff/listing/{lot['id']}/approve", headers=staff.headers),
            world.c.post("/api/rules", json={"text": f"banned{i}x"}, headers=staff.headers),
        )
    assert await world.search() == []


async def test_seller_withdraws_a_lot(world):
    seller, other = await world.seller(), await world.seller()
    lot = await world.lot(seller)
    await other.post(f"/listings/{lot['id']}/withdraw", None, 404)
    assert (await seller.post(f"/listings/{lot['id']}/withdraw"))["status"] == "expired"
    assert await world.search() == []
    await seller.post(f"/listings/{lot['id']}/withdraw", None, 409)
