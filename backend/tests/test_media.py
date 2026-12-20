"""AT-5 Media quarantine, derivatives and privacy."""
import io
import subprocess

import pytest
from PIL import Image

from app.worker import process_media


def photo(size=(2400, 1200), fmt="JPEG", gps=False) -> bytes:
    img, out = Image.new("RGB", size, (90, 140, 60)), io.BytesIO()
    exif = Image.Exif()
    if gps:
        exif.get_ifd(0x8825).update({1: "N", 2: (11.0, 33.0, 0.0)})
        exif[0x010F] = "PhoneMaker"
    img.save(out, fmt, exif=exif)
    return out.getvalue()


async def upload(user, body, kind="photo", mime="image/jpeg", expect=202):
    return await user.call("POST", "/upload", expect, files={"file": ("a.bin", body, mime)}, data={"kind": kind})


async def test_at5_spoofed_and_oversized_files_are_rejected(world, files):
    user = await world.user()
    await upload(user, b"<html>hello</html>", expect=422)
    await upload(user, photo(fmt="PNG"), mime="image/jpeg", expect=422)
    await upload(user, b"\xff\xd8\xff" + b"0" * (5 * 1024 * 1024), expect=422)
    await upload(user, photo(), kind="video", mime="image/jpeg", expect=422)
    await upload(user, photo(), kind="receipt", expect=422)  # receipts belong to an offer
    assert files == {}


async def test_at5_derivative_has_no_gps_and_fits(world, files):
    user = await world.user()
    raw = photo(gps=True)
    assert Image.open(io.BytesIO(raw)).getexif().get_ifd(0x8825)
    media = await upload(user, raw)
    # Nothing is released before inspection.
    assert (await user.get(f"/media/{media['id']}", 202))["status"] == "processing"
    assert await process_media({}, media["id"]) == "ready"
    assert f"raw/{media['id']}" not in files
    res = await world.c.get(f"/api/media/{media['id']}", headers=user.headers)
    img = Image.open(io.BytesIO(res.content))
    assert img.size == (1600, 800) and dict(img.getexif()) == {} and b"PhoneMaker" not in res.content
    part = await world.c.get(f"/api/media/{media['id']}", headers=user.headers | {"range": "bytes=0-9"})
    assert part.status_code == 206 and part.content == res.content[:10]


async def test_at5_undecodable_file_is_refused(world, files):
    seller, staff = await world.seller(), await world.staff()
    media = await upload(seller, b"\xff\xd8\xff\xe0 not really a jpeg")
    lot = await world.lot(seller, publish=False, photo=media["id"])
    await staff.post(f"/staff/listing/{lot['id']}/approve", {}, 409)
    assert await process_media({}, media["id"]) == "refused"
    await seller.get(f"/media/{media['id']}", 422)
    await staff.post(f"/staff/listing/{lot['id']}/approve", {}, 409)


async def test_at5_certificates_stay_private_and_badge_needs_review(world, files):
    seller, staff, buyer = await world.seller(), await world.staff(), await world.user()
    pic, cert = await upload(seller, photo()), await upload(seller, photo(), kind="certificate")
    lot = await world.lot(seller, publish=False, photo=pic["id"], certificate=cert["id"])
    for m in (pic, cert):
        await process_media({}, m["id"])
    path = f"/api/media/{pic['id']}"
    assert (await world.c.get(path)).status_code == 404  # the lot is not public yet
    await staff.post(f"/staff/listing/{lot['id']}/approve", {"certificate_reviewed": True})
    assert (await world.c.get(path)).status_code == 200
    public = (await world.c.get(f"/api/listings/{lot['id']}")).json()
    assert public["certified"] is True and "certificate" not in public
    assert [x["id"] for x in await world.search(certified=True)] == [lot["id"]]
    await buyer.get(f"/media/{cert['id']}", 404)
    assert (await world.c.get(f"/api/media/{cert['id']}", headers=staff.headers)).status_code == 200


async def test_files_cannot_be_borrowed_or_reused(world, files):
    seller, other = await world.seller(), await world.seller()
    mine = await upload(seller, photo())
    from tests.conftest import LOT

    await other.post("/listings", LOT | {"photo": mine["id"]}, 422)
    await seller.post("/listings", LOT | {"certificate": mine["id"]}, 422)
    await world.lot(seller, publish=False, photo=mine["id"])
    await seller.post("/listings", LOT | {"photo": mine["id"]}, 409)


async def test_at5_receipts_are_visible_to_participants_only(world, files):
    seller, buyer, lot, offer = await world.reserved()
    stranger, staff = await world.user(), await world.staff()
    thread = await buyer.call("POST", f"/offers/{offer['id']}/receipt", 202, files={"file": ("r.jpg", photo(), "image/jpeg")})
    media = thread["events"][-1]["body"]["media"]
    await process_media({}, media)
    for who, code in ((buyer, 200), (seller, 200), (stranger, 404), (staff, 404)):
        assert (await world.c.get(f"/api/media/{media}", headers=who.headers)).status_code == code


@pytest.mark.parametrize("seconds", [2])
async def test_at5_video_becomes_a_silent_clean_derivative(world, files, tmp_path, seconds):
    src = tmp_path / "in.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"testsrc=size=320x240:rate=10:duration={seconds}", "-f", "lavfi",
         "-i", f"sine=duration={seconds}", "-metadata", "title=secretplace", "-pix_fmt", "yuv420p", str(src)], check=True,
    )  # fmt: skip
    user = await world.user()
    media = await upload(user, src.read_bytes(), kind="video", mime="video/mp4")
    assert await process_media({}, media["id"]) == "ready"
    out = tmp_path / "out.mp4"
    out.write_bytes(files[media["id"]])
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type:format_tags=title", "-of", "csv=p=0", str(out)],
        check=True, capture_output=True, text=True,
    ).stdout  # fmt: skip
    assert probe.split() == ["video"]
