#!/usr/bin/env bash
# Read-only. ids / statuses / first-name keys only.
set -u
echo "== web build has multi-IBAN editor: $(docker exec muktasabat-web-1 sh -c 'grep -rl "إضافة آيبان" /app/.next 2>/dev/null | wc -l')"
docker exec -i muktasabat-api-1 python - <<'PY'
from sqlalchemy import select
from api.database import SessionLocal
from api.models import User
from api.hr_models import HrRequest, HrRequestEvent, HrProfile
from api.workflow_models import ApprovalTask
db = SessionLocal()
def first(u):
    names = [(u.full_name or "").strip().lower(), (u.full_name_ar or "").strip(), (u.username or "").lower()]
    return [n.split()[0] if n.split() else "" for n in names]
KEYS = {"elaf": {"elaf", "ilaf", "إلاف", "ايلاف", "إيلاف", "الاف"}, "nawaf": {"nawaf", "نواف"},
        "husni": {"husni", "hosni", "husny", "hosny", "حسني"}, "mayaz": {"mayas", "mayaz", "miyas", "مياس", "مياز"},
        "reem": {"reem", "rim", "ريم"}, "jouri": {"jouri", "jory", "joury", "jori", "juri", "جوري"}, "fatima": {"fatima", "fatimah", "fatma", "فاطمة", "فاطمه"},
        "bassam": {"bassam", "basam", "بسام"}, "ibtisam": {"ibtisam", "ebtisam", "ابتسام", "إبتسام"}}
def key(u):
    f = first(u)
    return sorted({k for k, s in KEYS.items() for x in f for w in s if x == w or x.startswith(w + ".") or x.startswith(w + "_")})
print("== admins (first-name key)")
for u in db.scalars(select(User).where(User.role == "admin").order_by(User.id)).all():
    print(f"  id={u.id} first={key(u) or 'OTHER'} last_login={'yes' if u.last_login_at else 'never'} super={bool(u.is_super_admin)}")
print("== remote candidates (first-name key, role, current work_mode)")
for u in db.scalars(select(User).where(User.is_active_user.is_(True)).order_by(User.id)).all():
    k = [x for x in key(u) if x in ("reem", "jouri", "mayaz", "fatima", "bassam", "ibtisam", "elaf")]
    if k:
        p = db.scalar(select(HrProfile).where(HrProfile.user_id == u.id))
        full = " ".join([(u.full_name or "").lower(), u.full_name_ar or "", u.username.lower()])
        tags = [t for t, ws in (("musa", ("musa", "moussa", "موسى")), ("harbi", ("harbi", "الحربي")), ("nawaf", ("nawaf", "نواف"))) if any(w in full for w in ws)]
        print(f"  id={u.id} key={k} also={tags} role={u.role} hr_profile={'yes' if p else 'no'} work_mode={p.work_mode if p else None}")
print("== work_location requests, last 30")
for r in db.scalars(select(HrRequest).where(HrRequest.kind == "work_location").order_by(HrRequest.id.desc()).limit(30)).all():
    tasks = db.scalars(select(ApprovalTask).where(ApprovalTask.workflow == "hr_request", ApprovalTask.entity_id == r.id).order_by(ApprovalTask.round, ApprovalTask.step_index)).all()
    ev = [e.action for e in db.scalars(select(HrRequestEvent).where(HrRequestEvent.request_id == r.id).order_by(HrRequestEvent.id)).all()]
    print(f"  req id={r.id} user={r.user_id} status={r.status} start={r.start_date} type={r.location_type} decided_by={r.decided_by_id} events={ev} tasks={[(t.round, t.step_index, t.status, (t.approver or {}).get('type'), t.decided_by_id) for t in tasks]}")
PY
