"""Quarantined uploads and authorised reads (FR-5)."""
import re
from typing import Literal

from fastapi import APIRouter, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import select

from app.core.deps import DB, STAFF, Trader, Viewer
from app.core.redis import hit
from app.models import Account, Listing, Media, Offer
from app.services.events import enqueue
from app.services.lots import is_public
from app.services.media import receive
from app.services.storage import storage

router = APIRouter(tags=["media"])


@router.post("/upload", status_code=202)
async def upload(file: UploadFile, me: Trader, db: DB, kind: Literal["photo", "video", "certificate"] = Form()):
    await hit("upload", me.id, 40, 600)
    media = await receive(db, me, file, kind)
    await db.commit()
    await enqueue("process_media", media.id)
    return {"id": media.id, "status": "processing"}


async def _may_read(db: DB, media: Media, viewer: Account | None) -> bool:
    if viewer and viewer.id == media.owner:
        return True
    if media.kind == "receipt":  # only the two participants of that trade
        seller = await db.scalar(select(Listing.owner).join(Offer, Offer.lot == Listing.id).where(Offer.id == media.ref))
        return viewer is not None and viewer.id == seller
    if viewer and viewer.role in STAFF:
        return True
    if media.kind == "certificate" or not media.ref:
        return False
    lot = await db.get(Listing, media.ref)
    if lot and is_public(lot):
        return True
    return viewer is not None and (
        await db.scalar(select(Offer.id).where(Offer.lot == media.ref, Offer.buyer == viewer.id).limit(1)) is not None
    )


@router.get("/media/{media_id}")
async def read(media_id: str, request: Request, viewer: Viewer, db: DB):
    media = await db.get(Media, media_id)
    if not media or not await _may_read(db, media, viewer):
        raise HTTPException(404, "File not found")
    if media.error:
        raise HTTPException(422, media.error)
    if not media.ready:
        return JSONResponse({"id": media.id, "status": "processing"}, 202, headers={"Cache-Control": "no-store"})
    body = await storage.get(media.id)
    headers = {
        "Cache-Control": "private, max-age=300",
        "Vary": "Authorization",
        "X-Content-Type-Options": "nosniff",
        "Accept-Ranges": "bytes",
    }
    # Safari plays video only when the server honours byte ranges.
    match = re.fullmatch(r"bytes=(\d+)-(\d*)", request.headers.get("range", ""))
    if match:
        start = int(match[1])
        end = min(int(match[2]) if match[2] else len(body) - 1, len(body) - 1)
        if start > end:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{len(body)}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{len(body)}"
        return Response(body[start : end + 1], 206, headers, media.mime)
    return Response(body, 200, headers, media.mime)
