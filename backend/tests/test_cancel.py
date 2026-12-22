"""Cancelling a reserved trade. The SRS leaves this open; the rules are in docs/TRACEABILITY.md."""
import asyncio
from datetime import timedelta

from sqlalchemy import update

from app.core.database import SessionLocal
from app.models import Listing, now

WHY = {"reason": "The buyer cannot travel"}


async def lot_status(seller, lot):
    return next(x for x in (await seller.get("/listings/mine"))["items"] if x["id"] == lot["id"])["status"]


async def test_either_party_cancels_and_the_lot_returns(world):
    seller, buyer, lot, offer = await world.reserved()
    for who in (buyer, seller):
        out = await who.post(f"/offers/{offer['id']}/cancel", WHY)
        assert out["status"] == "closed"
        assert out["events"][-1]["kind"] == "cancelled" and out["events"][-1]["body"]["note"] == WHY["reason"]
        assert [x["id"] for x in await world.search()] == [lot["id"]]
        # The same buyer can reserve it again, so the old win no longer blocks the lot.
        offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": lot["total"]}, 201)
        await seller.post(f"/offers/{offer['id']}/accept")
    events = await world.events(lot["id"])
    assert [e.kind for e in events].count("relisted") == 2 and events[-1].body["state"] == "reserved"


async def test_cancel_is_for_participants_of_a_reserved_trade(world):
    seller, buyer, lot, offer = await world.reserved()
    path = f"/offers/{offer['id']}/cancel"
    await (await world.user()).post(path, WHY, 404)
    await buyer.post(path, {"reason": " "}, 422)
    await buyer.post(path, WHY)
    await seller.post(path, WHY, 409)
    await seller.post(f"/offers/{offer['id']}/confirm", None, 409)
    await buyer.post(f"/offers/{offer['id']}/review", {"rating": 1}, 409)


async def test_open_and_sold_trades_cannot_be_cancelled(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": lot["total"]}, 201)
    await buyer.post(f"/offers/{offer['id']}/cancel", WHY, 409)
    await seller.post(f"/offers/{offer['id']}/accept")
    for who in (buyer, seller):
        await who.post(f"/offers/{offer['id']}/confirm")
    await buyer.post(f"/offers/{offer['id']}/cancel", WHY, 409)
    assert await lot_status(seller, lot) == "sold"


async def test_chat_stays_open_only_after_a_cancelled_trade(world):
    seller, buyer, lot, offer = await world.reserved()
    await buyer.post(f"/offers/{offer['id']}/cancel", WHY)
    await buyer.post(f"/offers/{offer['id']}/message", {"text": "Please return my deposit"})
    second = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": lot["total"]}, 201)
    await seller.post(f"/offers/{second['id']}/decline")
    await buyer.post(f"/offers/{second['id']}/message", {"text": "Why?"}, 409)


async def test_after_one_confirmation_only_staff_can_cancel(world):
    seller, buyer, lot, offer = await world.reserved()
    path, staff = f"/offers/{offer['id']}/cancel", await world.staff()
    await seller.post(f"/offers/{offer['id']}/confirm")
    await buyer.post(path, WHY, 409)
    await seller.post(path, WHY, 409)
    for who in (seller, buyer):
        await who.post(f"/report/{lot['id']}", {"reason": "The other side does not answer"}, 201)
    await buyer.post(path, WHY, 409)
    report = (await staff.get("/staff"))["reports"][0]["id"]
    await buyer.post(f"/staff/report/{report}/cancel", WHY, 403)
    await staff.post(f"/staff/report/{report}/cancel", {}, 422)
    await staff.post(f"/staff/report/{report}/cancel", WHY)
    await staff.post(f"/staff/report/{report}/cancel", WHY, 409)
    assert (await staff.get("/staff"))["reports"] == []  # both reports closed together
    last = (await buyer.thread(offer["id"]))["events"][-1]
    assert last["kind"] == "cancelled" and last["body"]["by"] == "staff"
    assert await lot_status(seller, lot) == "pending"
    await staff.post(f"/staff/listing/{lot['id']}/approve", {})


async def test_staff_cannot_cancel_through_a_plain_report(world):
    seller, staff = await world.seller(), await world.staff()
    lot = await world.lot(seller)
    await (await world.user()).post(f"/report/{lot['id']}", {"reason": "Wrong species"}, 201)
    report = (await staff.get("/staff"))["reports"][0]["id"]
    await staff.post(f"/staff/report/{report}/cancel", WHY, 409)


async def test_a_lot_past_its_period_does_not_return_to_sale(world):
    seller, buyer, lot, offer = await world.reserved()
    async with SessionLocal() as db:
        await db.execute(update(Listing).where(Listing.id == lot["id"]).values(expires_at=now() - timedelta(hours=1)))
        await db.commit()
    await seller.post(f"/offers/{offer['id']}/cancel", WHY)
    assert await lot_status(seller, lot) == "expired"


async def test_a_term_added_during_the_reservation_sends_the_lot_to_review(world):
    seller, buyer, lot, offer = await world.reserved()
    await (await world.staff()).post("/rules", {"text": "young ducks"}, 201)
    await seller.post(f"/offers/{offer['id']}/cancel", WHY)
    assert await lot_status(seller, lot) == "pending" and await world.search() == []


async def test_cancel_and_confirm_never_both_succeed(world):
    seller, buyer, lot, offer = await world.reserved()
    results = await asyncio.gather(
        world.c.post(f"/api/offers/{offer['id']}/confirm", headers=seller.headers),
        world.c.post(f"/api/offers/{offer['id']}/cancel", headers=buyer.headers, json=WHY),
    )
    assert sorted(r.status_code for r in results) == [200, 409]


async def test_the_audit_log_hides_the_private_note(world):
    seller, buyer, lot, offer = await world.reserved()
    await buyer.post(f"/offers/{offer['id']}/cancel", WHY)
    items = (await (await world.staff()).get(f"/staff/events?target={offer['id']}"))["items"]
    row = next(i for i in items if i["kind"] == "cancelled")
    assert row["state"] == "closed" and row["detail"] is None


async def test_staff_see_stalled_reservations_and_can_end_them(world):
    seller, buyer, lot, offer = await world.reserved()
    _, _, _, newer = await world.reserved()
    await seller.post(f"/offers/{offer['id']}/confirm")
    staff = await world.staff()
    await buyer.get("/staff", 403)
    rows = (await staff.get("/staff"))["reservations"]
    assert [r["id"] for r in rows] == [offer["id"], newer["id"]]  # longest waiting first
    row = rows[0]
    assert (row["seller"]["confirmed"], row["buyer"]["confirmed"], row["paused"]) == (True, False, False)
    assert row["buyer"]["phone"] == buyer.phone and "amount" not in str(row)

    path = f"/staff/trade/{offer['id']}/cancel"
    await buyer.post(path, WHY, 403)
    await staff.post("/staff/trade/none/cancel", WHY, 404)
    await staff.post(path, {}, 422)
    await staff.post(path, WHY)
    await staff.post(path, WHY, 409)
    assert await lot_status(seller, lot) == "pending"
    assert [r["id"] for r in (await staff.get("/staff"))["reservations"]] == [newer["id"]]


async def test_staff_list_marks_a_paused_trade(world):
    seller, buyer, lot, offer = await world.reserved()
    await buyer.post(f"/report/{lot['id']}", {"reason": "The animals look ill"}, 201)
    assert (await (await world.staff()).get("/staff"))["reservations"][0]["paused"] is True
