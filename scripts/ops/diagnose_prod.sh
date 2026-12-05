#!/usr/bin/env bash
# Owner-requested changes (ids verified in the previous read-only run):
#  - administrators: keep 4, 5, 6, 9 (Elaf, Nawaf, Husni, Mayaz); 8, 13, 14 become "employee"
#  - permanent remote work: users 4, 9, 12, 13, 14, 16
#  - HR request 10 (approved, then cancelled by mistake): reopen for approval
set -u
docker exec -i muktasabat-api-1 python - <<'PY'
from sqlalchemy import select
from api.database import SessionLocal
from api.models import User, AuditLog
from api.hr_models import HrProfile, HrRequest
from api.routers import hr as hr_r
from api.services import workflows as wf
db = SessionLocal()
KEEP, DEMOTE, REMOTE = {4, 5, 6, 9}, [8, 13, 14], [4, 9, 12, 13, 14, 16]
for uid in DEMOTE:
    u = db.get(User, uid)
    if u and u.role == "admin" and uid not in KEEP:
        u.role = "employee"; u.is_super_admin = False
        u.token_version = (u.token_version or 0) + 1  # admin sessions end now
        db.add(AuditLog(action="change_role", entity_type="user", entity_id=str(uid), details={"to": "employee", "by": "ops (owner request)"}))
        print(f"user {uid}: admin -> employee")
for uid in REMOTE:
    p = db.scalar(select(HrProfile).where(HrProfile.user_id == uid))
    if p is None:
        p = HrProfile(user_id=uid); db.add(p)
    p.work_mode, p.remote_days = "remote", None
    print(f"user {uid}: work_mode=remote")
db.commit()
r = db.get(HrRequest, 10)
if r is not None and r.status == "cancelled":
    r.status = "pending"; r.decided_by_id = r.decided_at = r.decision_note = None
    hr_r._log(db, r, "النظام (بطلب الإدارة)", "reopened")
    db.commit()
    tasks = wf.start(db, "hr_request", r.id, hr_r._wf_ctx(r)); db.commit()
    print("request 10 reopened, approval steps:", len(tasks))
print("admins now:", [u.id for u in db.scalars(select(User).where(User.role == "admin").order_by(User.id))])
print("remote now:", [p.user_id for p in db.scalars(select(HrProfile).where(HrProfile.work_mode == "remote").order_by(HrProfile.user_id))])
PY
