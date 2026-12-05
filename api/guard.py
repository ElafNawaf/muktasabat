"""Abuse protection for the sign-in, sign-up and reset endpoints.

* Attempts are stored in ``security_events`` (Postgres), so limits hold across every API
  container — an in-process counter would reset per container and per deploy.
* Identifiers (username / email) are stored only as salted SHA-256 hashes.
* The client IP is the right-most X-Forwarded-For hop: the one our own proxy (Caddy / the
  load balancer) appended. The left-most value is whatever the client chose to send.
"""

from __future__ import annotations

import hashlib
import random
import re
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, Request
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from api.config import get_settings
from api.models import SecurityEvent, SecuritySettings
from api.security import utcnow

# ── sign-in lockout ─────────────────────────────────────────────────────────
LOGIN_WINDOW = timedelta(minutes=15)
LOGIN_MAX_PER_ACCOUNT = 5      # failed attempts on one username/email before a 15-min lock
LOGIN_MAX_PER_IP = 20          # failed attempts from one address (password spraying)

RESERVED_USERNAMES = {
    "admin", "administrator", "root", "system", "support", "superuser", "sysadmin", "owner",
    "manager", "staff", "security", "muktasabat", "mrc", "info", "help", "billing", "api", "test",
}

# Throwaway-mailbox providers commonly used by sign-up bots.
DISPOSABLE_DOMAINS = {
    "mailinator.com", "guerrillamail.com", "guerrillamail.net", "sharklasers.com", "10minutemail.com",
    "temp-mail.org", "tempmail.com", "tempmailo.com", "yopmail.com", "yopmail.net", "trashmail.com",
    "getnada.com", "dispostable.com", "maildrop.cc", "mintemail.com", "throwawaymail.com", "fakeinbox.com",
    "mohmal.com", "emailondeck.com", "moakt.com", "tempr.email", "discard.email", "mailnesia.com",
    "spamgourmet.com", "mytemp.email", "tempinbox.com", "burnermail.io", "inboxkitten.com", "1secmail.com",
    "mail.tm", "linshiyouxiang.net", "emailfake.com", "byom.de", "cock.li", "grr.la", "spam4.me",
}

COMMON_PASSWORDS = {
    "password", "password1", "password123", "passw0rd", "12345678", "123456789", "1234567890", "qwerty123",
    "qwertyuiop", "11111111", "00000000", "abc12345", "abcd1234", "iloveyou", "admin123", "admin1234",
    "welcome1", "welcome123", "letmein1", "11223344", "12341234", "1q2w3e4r", "1qaz2wsx", "zaq12wsx",
    "muktasabat", "muktasabat1", "muktasabat123", "p@ssw0rd", "p@ssword", "changeme", "changeme1",
}


COMMON_WORDS = {
    "password", "passwort", "pass", "qwerty", "qwertyuiop", "asdfgh", "admin", "administrator", "welcome", "letmein",
    "iloveyou", "abc", "abcd", "abcdef", "test", "user", "login", "muktasabat", "mrc", "riyadh", "saudi", "ksa",
    "football", "monkey", "dragon", "master", "sunshine", "princess", "changeme", "secret", "q", "qwe", "zaq", "aa", "a",
}


def client_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for", "")
    hops = [h.strip() for h in xff.split(",") if h.strip()]
    if hops:
        return hops[-1][:45]
    return (request.client.host if request.client else "unknown")[:45]


def _h(value: str) -> str:
    salt = get_settings().secret_key
    return hashlib.sha256(f"{salt}|{value.strip().lower()}".encode()).hexdigest()


def record(db: Session, kind: str, *, ip: Optional[str], key: Optional[str] = None, ok: bool = False) -> None:
    db.add(SecurityEvent(kind=kind, ip=ip, key=_h(key) if key else None, ok=ok, created_at=utcnow()))
    db.commit()
    if random.random() < 0.005:
        prune(db)


def _count(db: Session, kind: str, since, *, ip: Optional[str] = None, key: Optional[str] = None, ok: Optional[bool] = None) -> int:
    q = select(func.count()).select_from(SecurityEvent).where(SecurityEvent.kind == kind, SecurityEvent.created_at >= since)
    if ip is not None:
        q = q.where(SecurityEvent.ip == ip)
    if key is not None:
        q = q.where(SecurityEvent.key == _h(key))
    if ok is not None:
        q = q.where(SecurityEvent.ok.is_(ok))
    return int(db.scalar(q) or 0)


def too_many(detail_en: str = "Too many attempts. Please wait a few minutes and try again.") -> HTTPException:
    return HTTPException(429, detail_en, headers={"Retry-After": "900"})


# ── sign-in ─────────────────────────────────────────────────────────────────

def login_allowed(db: Session, ident: str, ip: str) -> None:
    """Raise 429 when this account or this address has too many recent failures."""
    since = utcnow() - LOGIN_WINDOW
    if ident:
        last_ok = db.scalar(select(func.max(SecurityEvent.created_at)).where(
            SecurityEvent.kind == "login", SecurityEvent.key == _h(ident), SecurityEvent.ok.is_(True)))
        if _count(db, "login", max(since, last_ok) if last_ok else since, key=ident, ok=False) >= LOGIN_MAX_PER_ACCOUNT:
            raise too_many("Too many failed sign-in attempts for this account. Try again in 15 minutes, or reset your password.")
    if _count(db, "login", since, ip=ip, ok=False) >= LOGIN_MAX_PER_IP:
        raise too_many("Too many failed sign-in attempts from your network. Try again in 15 minutes.")


# ── generic per-IP / per-identifier quotas ──────────────────────────────────

def quota(db: Session, kind: str, *, ip: str, per_ip_hour: int, per_ip_day: Optional[int] = None,
          key: Optional[str] = None, per_key_hour: Optional[int] = None) -> bool:
    """Raise 429 when the IP is over quota. Returns False (silently skip) when only the
    identifier is over quota, so callers can avoid revealing whether an account exists."""
    now = utcnow()
    if _count(db, kind, now - timedelta(hours=1), ip=ip) >= per_ip_hour:
        raise too_many()
    if per_ip_day and _count(db, kind, now - timedelta(days=1), ip=ip) >= per_ip_day:
        raise too_many()
    if key and per_key_hour and _count(db, kind, now - timedelta(hours=1), key=key) >= per_key_hour:
        return False
    return True


# ── sign-up policy ──────────────────────────────────────────────────────────

def settings_row(db: Session) -> SecuritySettings:
    row = db.get(SecuritySettings, 1)
    if row is None:
        row = SecuritySettings(id=1, allow_self_registration=False, updated_at=utcnow())
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


def email_domain_problem(email: str, allowed: Optional[str]) -> Optional[str]:
    domain = email.rsplit("@", 1)[-1].strip().lower()
    if domain in DISPOSABLE_DOMAINS or any(domain.endswith("." + d) for d in DISPOSABLE_DOMAINS):
        return "Temporary email addresses can't be used. Use your work email."
    allow = {d.strip().lower().lstrip("@") for d in (allowed or "").split(",") if d.strip()}
    if allow and domain not in allow:
        return "Sign-up is limited to company email addresses."
    return None


def username_problem(username: str) -> Optional[str]:
    u = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{2,39}", u):
        return "Username: 3–40 letters, digits, dot, dash or underscore."
    if u.lower() in RESERVED_USERNAMES or u.lower().startswith(("admin", "root", "support")):
        return "This username is reserved. Choose another one."
    return None


def password_problem(pw: str, username: str = "", email: str = "") -> Optional[str]:
    """Shared password policy for sign-up, reset, change and admin-set."""
    if len(pw) < 10:
        return "Password must be at least 10 characters."
    if len(pw) > 128:
        return "Password is too long."
    if not re.search(r"[A-Za-z؀-ۿ]", pw) or not re.search(r"\d", pw):
        return "Password must contain letters and numbers."
    low = pw.lower()
    core = re.sub(r"[\d\W_]+", "", low)  # "Password2024!" → "password"
    if low in COMMON_PASSWORDS or core in COMMON_WORDS or len(set(pw)) < 4:
        return "This password is too common. Choose a stronger one."
    for part in (username, (email or "").split("@")[0]):
        if part and len(part) >= 3 and part.lower() in low:
            return "Password must not contain your username or email."
    return None


def prune(db: Session) -> None:
    db.execute(delete(SecurityEvent).where(SecurityEvent.created_at < utcnow() - timedelta(days=30)))
    db.commit()
