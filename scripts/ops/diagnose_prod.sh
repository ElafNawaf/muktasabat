#!/usr/bin/env bash
# Read-only: remote-work state of users 4, 9, 12, 13, 14, 16 (ids / statuses only).
set -u
docker exec -i muktasabat-api-1 python - <<'PY'
from datetime import date, timedelta
from collections import Counter
from sqlalchemy import select
from api.database import SessionLocal
from api.models import AuditLog
from api.hr_models import HrProfile, HrRequest, HrAlertLog, Attendance
db = SessionLocal()
IDS = [4, 9, 12, 13, 14, 16]
since = date.today() - timedelta(days=8)
for uid in IDS:
    p = db.scalar(select(HrProfile).where(HrProfile.user_id == uid))
    reqs = db.scalars(select(HrRequest).where(HrRequest.user_id == uid, HrRequest.kind == "work_location", HrRequest.created_at >= since).order_by(HrRequest.id)).all()
    alerts = Counter(a.kind for a in db.scalars(select(HrAlertLog).where(HrAlertLog.user_id == uid, HrAlertLog.day >= since)).all())
    att = [(str(a.day), a.mode) for a in db.scalars(select(Attendance).where(Attendance.user_id == uid, Attendance.day >= since).order_by(Attendance.day)).all()]
    print(f"user {uid}: work_mode={p.work_mode if p else None} remote_days={p.remote_days if p else None} | wl requests 8d: {[(r.id, str(r.start_date), r.status) for r in reqs]} | alerts 8d: {dict(alerts)} | attendance: {att}")
print("profile edits since 12-05:", [(a.id, a.entity_id, str(a.created_at)[:16]) for a in db.scalars(select(AuditLog).where(AuditLog.entity_type.in_(("hr_profile", "employee")), AuditLog.created_at >= "2026-12-05")).all()][:30])
print("all wl requests 8d:", Counter((r.user_id, r.status) for r in db.scalars(select(HrRequest).where(HrRequest.kind == "work_location", HrRequest.created_at >= since)).all()))
PY
