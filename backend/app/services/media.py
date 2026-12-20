"""Upload checks and derivative processing (FR-5)."""
import io
import subprocess
import tempfile
from pathlib import Path

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Account, Media
from app.services.storage import storage

IMAGE_BYTES = 5 * 1024 * 1024
VIDEO_BYTES = 25 * 1024 * 1024
VIDEO_SECONDS = 60
MAX_SIDE = 1600
Image.MAX_IMAGE_PIXELS = 20_000_000  # Pillow refuses to decode above twice this size


class Refused(Exception):
    """The file could not be inspected safely."""


def sniff(head: bytes) -> str | None:
    if head.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if head[4:8] == b"ftyp" and head[8:12] != b"qt  ":
        return "video/mp4"
    return None


async def receive(db: AsyncSession, owner: Account, file: UploadFile, kind: str, ref: str | None = None) -> Media:
    """Check size and signature, then quarantine the original. The caller commits and queues inspection."""
    cap = VIDEO_BYTES if kind == "video" else IMAGE_BYTES
    body = await file.read(cap + 1)
    if len(body) > cap:
        raise HTTPException(422, "The file is too large. Images may be 5 MB and videos 25 MB.")
    mime = sniff(body[:16])
    allowed = {"video/mp4"} if kind == "video" else {"image/jpeg", "image/png"}
    if mime not in allowed or (file.content_type or "").lower() != mime:
        raise HTTPException(422, "File content does not match an accepted type (JPEG, PNG or MP4)")
    media = Media(owner=owner.id, kind=kind, mime=mime, ref=ref)
    db.add(media)
    await db.flush()
    await storage.put(f"raw/{media.id}", body, mime)
    return media


def inspect_image(body: bytes) -> tuple[bytes, str]:
    try:
        with Image.open(io.BytesIO(body), formats=("JPEG", "PNG")) as src:
            img = ImageOps.exif_transpose(src).convert("RGB")
    except Exception as exc:  # Pillow raises many types for hostile input
        raise Refused("The image could not be decoded") from exc
    img.thumbnail((MAX_SIDE, MAX_SIDE))
    # A fresh canvas carries no EXIF, GPS or comments.
    clean = Image.new("RGB", img.size)
    clean.paste(img)
    out = io.BytesIO()
    clean.save(out, "JPEG", quality=85, optimize=True)
    return out.getvalue(), "image/jpeg"


def inspect_video(body: bytes) -> tuple[bytes, str]:
    with tempfile.TemporaryDirectory() as tmp:
        src, dst = Path(tmp, "in.mp4"), Path(tmp, "out.mp4")
        src.write_bytes(body)
        cmd = [
            "ffmpeg", "-nostdin", "-v", "error", "-protocol_whitelist", "file", "-f", "mp4", "-i", str(src),
            "-t", str(VIDEO_SECONDS), "-map", "0:v:0", "-an", "-sn", "-dn", "-map_metadata", "-1", "-map_chapters", "-1",
            "-vf", "scale=w='min(1280,iw)':h='min(1280,ih)':force_original_aspect_ratio=decrease:force_divisible_by=2",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "26", "-pix_fmt", "yuv420p", "-threads", "2",
            "-movflags", "+faststart", str(dst),
        ]  # fmt: skip
        try:
            subprocess.run(cmd, check=True, capture_output=True, timeout=240)
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
            raise Refused("The video could not be decoded") from exc
        return dst.read_bytes(), "video/mp4"
