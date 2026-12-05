"""Serve uploaded files at /uploads/<key> — from the local volume or, if not
there, from the (private) S3 bucket.

The bucket never needs public access: the website proxies /uploads/* here
(web/src/app/uploads/[...path]), and S3 objects are streamed through the API.
Set S3_PUBLIC_BASE_URL=https://<site>/uploads so new S3 uploads get URLs on
the site's own domain. `private/…` (job-application CVs) is never served here.
"""
from __future__ import annotations

import mimetypes
import re

import jwt
from fastapi import APIRouter, HTTPException, Request, status
from fastapi.responses import FileResponse, StreamingResponse

from api import storage
from api.config import get_settings

router = APIRouter(tags=["files"])

_SAFE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-./]{0,400}$")

# Files anyone may load: website media, property / unit photos (public listings),
# profile pictures and company logos. Everything else — lease, management-contract and
# payment attachments, receipts, property documents, maintenance and support files —
# needs a signed-in, approved account.
_PUBLIC = re.compile(r"^(site/|avatars/|units/|hr/companies/|buildings/\d+/(?!documents/)[^/]+$)")


def _signed_in(request: Request) -> bool:
    from api.database import SessionLocal
    from api.models import User
    from api.security import decode_token, token_matches_user

    auth = request.headers.get("authorization", "")
    if not auth.lower().startswith("bearer "):
        return False
    try:
        payload = decode_token(auth[7:].strip())
        if payload.get("type") != "access":
            return False
        uid = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return False
    with SessionLocal() as db:
        u = db.get(User, uid)
        return bool(u and u.is_active_user and u.role != "pending" and token_matches_user(payload, u))


@router.get("/uploads/{key:path}", include_in_schema=False)
def serve_upload(key: str, request: Request):
    if not _SAFE.match(key) or ".." in key.split("/") or key.startswith("private/"):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    public = bool(_PUBLIC.match(key))
    if not public and not _signed_in(request):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")  # 404, not 401: don't confirm it exists
    cache = "public, max-age=86400" if public else "private, no-store"
    root = storage.local_upload_root().resolve()
    local = (root / key).resolve()
    if root in local.parents and local.is_file():
        return FileResponse(local, headers={"Cache-Control": cache})
    s = get_settings()
    if not s.s3_bucket:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    try:
        obj = storage._client().get_object(Bucket=s.s3_bucket, Key=key)
    except Exception:  # noqa: BLE001 — missing key / denied → 404, never leak details
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    ctype = obj.get("ContentType") or mimetypes.guess_type(key)[0] or "application/octet-stream"
    return StreamingResponse(
        obj["Body"].iter_chunks(64 * 1024),
        media_type=ctype,
        headers={"Cache-Control": cache, "Content-Length": str(obj.get("ContentLength", ""))} if obj.get("ContentLength") else {"Cache-Control": cache},
    )
