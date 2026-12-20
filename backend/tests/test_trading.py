"""AT-10 Negotiation, AT-12 Reservation, AT-13 Payment, AT-14 Handover, AT-15 Feedback."""
import asyncio

import pytest

from app.core.config import get_settings


async def test_at10_fixed_price_and_self_offers(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    path = f"/listings/{lot['id']}/offers"
    await buyer.post(path, {"amount": "39"}, 422)
    await seller.post(path, {"amount": "40"}, 403)
    await (await world.staff()).post(path, {"amount": "40"}, 403)
    offer = await buyer.post(path, {"amount": "40.00"}, 201)
    assert offer["price"] == {"usd": "40.00", "khr": "164000"}
    await buyer.post(path, {"amount": "40.00"}, 409)
    await seller.post(f"/offers/{offer['id']}/counter", {"amount": "41"}, 422)


async def test_at10_alternating_counteroffers(world):
    seller, buyer, stranger = await world.seller(), await world.user(), await world.user()
    lot = await world.lot(seller, negotiable=True)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "30"}, 201)
    base = f"/offers/{offer['id']}"
    for action in ("accept", "decline"):
        await buyer.post(f"{base}/{action}", None, 403)
    await buyer.post(f"{base}/counter", {"amount": "31"}, 403)
    await stranger.post(f"{base}/accept", None, 404)

    assert (await seller.post(f"{base}/counter", {"amount": "38"}))["my_turn"] is False
    await seller.post(f"{base}/accept", None, 403)
    thread = await buyer.thread(offer["id"])
    assert thread["my_turn"] and thread["amount"] == "38.00"
    done = await buyer.post(f"{base}/accept")
    assert done["status"] == "reserved" and done["listing"]["status"] == "reserved"
    assert [e["kind"] for e in done["events"]] == ["offer", "counter", "accepted"]


async def test_decline_closes_and_allows_a_new_offer(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller, negotiable=True)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "10"}, 201)
    assert (await seller.post(f"/offers/{offer['id']}/decline"))["status"] == "closed"
    await seller.post(f"/offers/{offer['id']}/accept", None, 409)
    await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "20"}, 201)


async def test_at12_concurrent_acceptance_has_one_winner(world):
    seller = await world.seller()
    for _ in range(5):
        lot = await world.lot(seller)
        buyers = [await world.user() for _ in range(3)]
        offers = [await b.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 201) for b in buyers]
        results = await asyncio.gather(
            *(world.c.post(f"/api/offers/{o['id']}/accept", headers=seller.headers) for o in offers)
        )
        assert sorted(r.status_code for r in results) == [200, 409, 409]
        states = sorted([(await b.thread(o["id"]))["status"] for b, o in zip(buyers, offers)])
        assert states == ["closed", "closed", "reserved"]
        late = await world.user()
        await late.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 409)


async def test_at12_no_partial_sale(world):
    seller, buyer, lot, offer = await world.reserved()
    thread = await buyer.thread(offer["id"])
    assert thread["listing"]["quantity"] == 20 and thread["amount"] == "40.00"
    await seller.post(f"/listings/{lot['id']}/withdraw", None, 409)
    await (await world.staff()).post(f"/staff/listing/{lot['id']}/reject", {}, 409)


async def test_at13_intent_never_reports_a_payment(world, monkeypatch):
    seller, buyer, lot, offer = await world.reserved()
    base = f"/offers/{offer['id']}"
    await seller.post(f"{base}/intent", {"amount": "5"}, 403)
    await buyer.post(f"{base}/intent", {"amount": "41"}, 422)
    intent = await buyer.post(f"{base}/intent", {"amount": "5"})
    assert (intent["paid"], intent["qr"], intent["status"]) == (False, None, "unverified")
    monkeypatch.setattr(get_settings(), "KHQR_PROVIDER", "disabled")
    off = await buyer.post(f"{base}/intent", {"amount": "5"})
    assert (off["paid"], off["status"]) == (False, "unavailable")
    assert (await buyer.thread(offer["id"]))["status"] == "reserved"


async def test_at13_receipt_leaves_the_trade_unchanged(world, files):
    from tests.test_media import photo

    seller, buyer, lot, offer = await world.reserved()
    path, body = f"/offers/{offer['id']}/receipt", {"file": ("r.jpg", photo((50, 50)), "image/jpeg")}
    await seller.call("POST", path, 403, files=body)
    thread = await buyer.call("POST", path, 202, files=body)
    assert thread["status"] == "reserved" and thread["events"][-1]["kind"] == "receipt"


async def test_deposit_needs_a_reservation(world):
    seller, buyer = await world.seller(), await world.user()
    lot = await world.lot(seller)
    offer = await buyer.post(f"/listings/{lot['id']}/offers", {"amount": "40"}, 201)
    await buyer.post(f"/offers/{offer['id']}/intent", {"amount": "5"}, 409)
    await buyer.post(f"/offers/{offer['id']}/confirm", None, 409)


async def test_at14_two_confirmations_sell_exactly_once(world):
    seller, buyer, lot, offer = await world.reserved()
    path = f"/offers/{offer['id']}/confirm"
    assert (await buyer.post(path))["status"] == "reserved"
    await buyer.post(path, None, 409)
    assert (await seller.post(path))["status"] == "sold"
    await seller.post(path, None, 409)
    assert [e.kind for e in await world.events(lot["id"])].count("sold") == 1


async def test_at14_simultaneous_confirmations(world):
    seller, buyer, lot, offer = await world.reserved()
    path = f"/api/offers/{offer['id']}/confirm"
    results = await asyncio.gather(*(world.c.post(path, headers=u.headers) for u in (seller, buyer, seller, buyer)))
    assert sorted(r.status_code for r in results) == [200, 200, 409, 409]
    assert (await buyer.thread(offer["id"]))["status"] == "sold"
    assert [e.kind for e in await world.events(lot["id"])].count("sold") == 1


async def test_wf01_disputed_trade_waits_for_staff(world):
    seller, buyer, lot, offer = await world.reserved()
    path = f"/offers/{offer['id']}/confirm"
    out = await buyer.post(f"/report/{lot['id']}", {"reason": "The animals look ill"}, 201)
    assert out["paused"] is True and (await seller.thread(offer["id"]))["disputed"] is True
    await seller.post(path, None, 409)
    staff = await world.staff()
    report = (await staff.get("/staff"))["reports"][0]
    assert report["dispute"] is True
    await staff.post(f"/staff/report/{report['id']}/resolve", {"reason": "Vet visit agreed"})
    await staff.post(f"/staff/report/{report['id']}/resolve", {}, 409)
    await seller.post(path)


@pytest.mark.parametrize("rating", [0, 6])
async def test_at15_rating_range(world, rating):
    seller, buyer, lot, offer = await world.reserved()
    await buyer.post(f"/offers/{offer['id']}/review", {"rating": rating}, 422)


async def test_at15_one_rating_each_after_completion(world):
    seller, buyer, lot, offer = await world.reserved()
    stranger, path = await world.user(), f"/offers/{offer['id']}/review"
    await buyer.post(path, {"rating": 5}, 409)
    for user in (buyer, seller):
        await user.post(f"/offers/{offer['id']}/confirm")
    await stranger.post(path, {"rating": 5}, 404)
    await buyer.post(path, {"rating": 5, "text": "Good ducks"})
    await buyer.post(path, {"rating": 4}, 409)
    await seller.post(path, {"rating": 4})
