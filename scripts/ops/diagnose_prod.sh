#!/usr/bin/env bash
# 1) Permanently delete bot sign-ups (role pending, never signed in) — requested by the owner.
# 2) List administrator accounts by id with which of the four kept names they match (dry run).
# Output: ids / counts only.
set -u
docker exec -i muktasabat-api-1 python - <<'PY'
from sqlalchemy import select
from fastapi import HTTPException
from api.database import SessionLocal
from api.models import User, AuditLog
from api.routers.auth import _release_user_references
db = SessionLocal()
bots = db.scalars(select(User).where(User.role == "pending", User.last_login_at.is_(None))).all()
removed, kept = 0, []
for u in bots:
    try:
        with db.begin_nested():
            _release_user_references(db, u.id)
            db.delete(u)
        removed += 1
    except HTTPException:
        kept.append(u.id)
db.add(AuditLog(action="purge_unverified", entity_type="user", details={"removed": removed, "by": "ops"}))
db.commit()
print(f"bot sign-ups deleted: {removed}; could not delete (references): {kept}")
print("pending left:", len(db.scalars(select(User).where(User.role == "pending")).all()))
KEEP = {"elaf": ["elaf", "ilaf", "إلاف", "ايلاف", "إيلاف", "الاف"], "nawaf": ["nawaf", "نواف"],
        "husni": ["husni", "hosni", "husny", "hosny", "hussni", "حسني"], "mayas": ["mayas", "mayaz", "miyas", "mayyas", "مياس", "مياز", "ميّاس"]}
for u in db.scalars(select(User).where(User.role == "admin").order_by(User.id)).all():
    hay = " ".join(x.lower() for x in (u.username, u.full_name or "", u.full_name_ar or "", (u.email or "").split("@")[0]))
    hits = [k for k, words in KEEP.items() if any(w in hay for w in words)]
    print(f"admin id={u.id} active={u.is_active_user} super={bool(u.is_super_admin)} last_login={'yes' if u.last_login_at else 'never'} matches={hits or 'NONE'}")
PY
