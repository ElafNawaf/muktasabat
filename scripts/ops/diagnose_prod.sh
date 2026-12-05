#!/usr/bin/env bash
# Read-only host-side security check (counts / port numbers only).
set -u
echo "== Listening sockets on the host (address:port)"
sudo ss -tlnH | awk '{print "  "$4}' | sort -u
echo "== Docker published ports"
docker ps --format '  {{.Names}} -> {{.Ports}}'
echo "== SSH daemon"
sudo sshd -T 2>/dev/null | grep -E "^(passwordauthentication|permitrootlogin|pubkeyauthentication|kbdinteractiveauthentication) " | sed "s/^/  /"
echo "== Firewall"
sudo ufw status 2>/dev/null | head -3 | sed 's/^/  /'
docker exec -i muktasabat-api-1 python - <<'PY'
from datetime import datetime, timedelta
from collections import Counter
from sqlalchemy import select, func, inspect
from api.database import SessionLocal, engine
from api.models import User
db = SessionLocal()
now = datetime.utcnow()
print("== Accounts")
print("  by role:", dict(Counter(db.scalars(select(User.role)).all())))
pend = db.scalars(select(User).where(User.role == "pending")).all()
print("  pending total:", len(pend), "| email confirmed:", sum(1 for u in pend if u.email_verified), "| never signed in:", sum(1 for u in pend if not u.last_login_at))
print("  pending created last 24h / 7d / 30d:", sum(1 for u in pend if u.created_at and u.created_at > now - timedelta(days=1)),
      sum(1 for u in pend if u.created_at and u.created_at > now - timedelta(days=7)), sum(1 for u in pend if u.created_at and u.created_at > now - timedelta(days=30)))
doms = Counter((u.email or "").rsplit("@", 1)[-1].lower() for u in pend)
print("  pending email domains (top):", doms.most_common(8))
print("  active admins:", db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active_user.is_(True))))
insp = inspect(engine)
print("== New tables present:", {t: insp.has_table(t) for t in ("security_events", "security_settings", "bank_accounts", "bank_account_buildings")})
if insp.has_table("security_settings"):
    from api.models import SecuritySettings, SecurityEvent
    s = db.get(SecuritySettings, 1)
    print("  self-registration open:", bool(s and s.allow_self_registration))
    print("  security events last 24h by kind:", dict(Counter(db.scalars(select(SecurityEvent.kind).where(SecurityEvent.created_at > now - timedelta(days=1))).all())))
PY
