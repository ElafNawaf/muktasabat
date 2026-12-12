#!/usr/bin/env bash
# Owner request: delete Ayub's account on the live system (he gets a demo-only account).
# Deletes only if exactly one active account matches by first name. Prints ids only.
set -u
docker exec -i muktasabat-api-1 python - <<'PY'
from sqlalchemy import select
from fastapi import HTTPException
from api.database import SessionLocal
from api.models import User, AuditLog
from api.routers.auth import _release_user_references
db = SessionLocal()
KEYS = {"ayub", "ayoub", "ayyub", "ayyoub", "aiyub", "أيوب", "ايوب", "أيّوب"}
def first(u):
    out = []
    for n in ((u.full_name or "").lower(), u.full_name_ar or "", (u.username or "").lower(), (u.email or "").lower().split("@")[0]):
        t = n.replace(".", " ").replace("_", " ").split()
        if t: out.append(t[0])
    return out
hits = [u for u in db.scalars(select(User)).all() if any(x in KEYS for x in first(u))]
print("matches:", [(u.id, u.role) for u in hits])
if len(hits) == 1:
    u = hits[0]
    try:
        with db.begin_nested():
            _release_user_references(db, u.id)
            db.delete(u)
        db.add(AuditLog(action="delete_user", entity_type="user", entity_id=str(u.id), details={"by": "ops (owner request)"}))
        db.commit()
        print(f"deleted user {u.id}")
    except HTTPException as e:
        db.rollback()
        print("not deleted:", e.detail)
else:
    print("no deletion: need exactly one match")
PY
