"""Dummy data for the demo site (new.muktasabat.com) — never run against production.

    python -m api.demo_seed            # refuses unless DEMO_SEED_OK=1

Everything goes through the real API (in-process TestClient) so leases get their
payment schedules, work orders their workflow, payroll its lines, etc. Dummy people
use ``@example.com`` addresses, which the mailer never sends to. Record numbers
start with ``DM-`` so dummy data is easy to recognise. Idempotent: a second run
skips when the demo owners already exist.
"""

from __future__ import annotations

import io
import os
import random
import sys
from datetime import date, datetime, time, timedelta

from dateutil.relativedelta import relativedelta

R = random.Random(2026)
TODAY = date.today()
DOMAIN = "example.com"  # reserved: the mailer never sends to it
LOG: dict[str, int] = {}


def bump(k: str, n: int = 1) -> None:
    LOG[k] = LOG.get(k, 0) + n


# ── generators ───────────────────────────────────────────────────────────────

def iban(bank: str) -> str:
    acct = "".join(R.choice("0123456789") for _ in range(18))
    bban = bank + acct
    num = int("".join(str(int(ch, 36)) for ch in bban + "SA00"))
    return f"SA{98 - num % 97:02d}{bban}"


def nid(prefix: str = "1") -> str:
    return prefix + "".join(R.choice("0123456789") for _ in range(9))


def phone() -> str:
    return "05" + R.choice("03456789") + "".join(R.choice("0123456789") for _ in range(7))


MALE = ["محمد", "عبدالله", "فهد", "سعود", "خالد", "عبدالرحمن", "تركي", "ناصر", "فيصل", "سلطان", "ماجد", "يوسف", "عمر", "بندر", "سامي", "راكان", "مشعل", "وليد"]
FEMALE = ["نورة", "سارة", "هيا", "ريما", "لمى", "منيرة", "العنود", "دانة", "شهد", "أمل", "جواهر", "رهف"]
FAMILY = ["العتيبي", "القحطاني", "الشهري", "الدوسري", "الغامدي", "الزهراني", "المطيري", "السبيعي", "العنزي", "الشمري", "القرني", "البقمي", "السهلي", "الرشيد", "الفيصل"]
LATIN = {"محمد": "Mohammed", "عبدالله": "Abdullah", "فهد": "Fahad", "سعود": "Saud", "خالد": "Khalid", "عبدالرحمن": "Abdulrahman", "تركي": "Turki",
         "ناصر": "Nasser", "فيصل": "Faisal", "سلطان": "Sultan", "ماجد": "Majed", "يوسف": "Yousef", "عمر": "Omar", "بندر": "Bandar", "سامي": "Sami",
         "راكان": "Rakan", "مشعل": "Mishal", "وليد": "Waleed", "نورة": "Noura", "سارة": "Sara", "هيا": "Haya", "ريما": "Rima", "لمى": "Lama",
         "منيرة": "Munira", "العنود": "Alanoud", "دانة": "Dana", "شهد": "Shahad", "أمل": "Amal", "جواهر": "Jawaher", "رهف": "Rahaf",
         "العتيبي": "Alotaibi", "القحطاني": "Alqahtani", "الشهري": "Alshehri", "الدوسري": "Aldosari", "الغامدي": "Alghamdi", "الزهراني": "Alzahrani",
         "المطيري": "Almutairi", "السبيعي": "Alsubaie", "العنزي": "Alanazi", "الشمري": "Alshammari", "القرني": "Alqarni",
         "البقمي": "Albogami", "السهلي": "Alsahli", "الرشيد": "Alrashid", "الفيصل": "Alfaisal"}


def person(female: bool | None = None) -> tuple[str, str]:
    f = R.choice(FEMALE if (female if female is not None else R.random() < 0.3) else MALE)
    fam = R.choice(FAMILY)
    return f"{f} {fam}", f"{LATIN[f]} {LATIN[fam]}"


def email(en: str, n: int) -> str:
    import re

    local = re.sub(r"[^a-z0-9]+", ".", en.lower()).strip(".")
    return f"{local}.{n}@{DOMAIN}"


PALETTES = [((233, 196, 140), (196, 120, 68)), ((214, 222, 230), (120, 140, 160)), ((240, 228, 210), (150, 110, 80)),
            ((205, 215, 200), (90, 120, 95)), ((236, 220, 200), (170, 90, 60))]


def photo(seed: int, kind: str = "building") -> bytes:
    """A simple generated illustration (no real photos)."""
    from PIL import Image, ImageDraw

    rr = random.Random(seed)
    W, H = 1200, 800
    img = Image.new("RGB", (W, H))
    d = ImageDraw.Draw(img)
    top, bottom = (rr.randint(110, 150), rr.randint(170, 200), rr.randint(220, 245)), (rr.randint(235, 250), rr.randint(225, 240), rr.randint(205, 225))
    for y in range(H):
        t = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3)))
    wall, trim = rr.choice(PALETTES)
    if kind == "building":
        d.rectangle([0, H - 90, W, H], fill=(205, 190, 165))
        x = 60
        while x < W - 120:
            w, h = rr.randint(220, 380), rr.randint(330, 600)
            shade = tuple(max(0, c - rr.randint(0, 25)) for c in wall)
            d.rectangle([x, H - 90 - h, x + w, H - 90], fill=shade)
            d.rectangle([x - 8, H - 90 - h - 14, x + w + 8, H - 90 - h], fill=trim)
            for wy in range(H - 90 - h + 30, H - 150, 62):
                for wx in range(x + 22, x + w - 40, 56):
                    lit = rr.random() < 0.25
                    d.rectangle([wx, wy, wx + 30, wy + 38], fill=(250, 220, 140) if lit else (70, 90, 110))
            x += w + rr.randint(20, 60)
        for px in range(40, W, 160):
            d.rectangle([px + 10, H - 170, px + 16, H - 90], fill=(110, 85, 60))
            d.ellipse([px - 25, H - 230, px + 50, H - 150], fill=(70, 125, 75))
    else:  # interior
        d.rectangle([0, 0, W, H], fill=wall)
        d.rectangle([0, H - 220, W, H], fill=(190, 160, 125))
        d.rectangle([180, 140, 560, 470], fill=(180, 210, 235), outline=trim, width=14)
        d.line([370, 140, 370, 470], fill=trim, width=8)
        d.rounded_rectangle([640, 420, 1080, 600], radius=26, fill=tuple(max(0, c - 70) for c in wall))
        d.rounded_rectangle([660, 360, 1060, 450], radius=24, fill=tuple(max(0, c - 50) for c in wall))
        d.ellipse([760, 610, 980, 660], fill=(150, 120, 90))
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=82)
    return buf.getvalue()


def _scrub(v):
    """Replace phone numbers, e-mail addresses and long registration numbers with dummy ones."""
    import re

    if isinstance(v, str):
        v = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "info@example.com", v)
        v = re.sub(r"\+?966[\s-]?\d[\d\s-]{7,12}\d", "+966 11 000 0000", v)
        v = re.sub(r"(?<![\w/.#-])(?:05\d{8}|9200\d{5}|800\d{7})(?![\w/.-])", "0500000000", v)
        v = re.sub(r"(?<![\w/.#=-])\d{7,12}(?![\w/.-])", lambda m: "0" * len(m.group()), v)
        return v
    if isinstance(v, list):
        return [_scrub(x) for x in v]
    if isinstance(v, dict):
        return {k: _scrub(x) for k, x in v.items()}
    return v


def scrub_website(db) -> int:
    """The website content seeded at startup carries the company's real contact details;
    the demo shows dummy ones."""
    from sqlalchemy import select
    from sqlalchemy.orm.attributes import flag_modified

    from api import cms_models

    n = 0
    for mapper in cms_models.Base.registry.mappers:
        cls = mapper.class_
        if cls.__module__ != "api.cms_models":
            continue
        for row in db.scalars(select(cls)).all():
            for col in mapper.columns:
                val = getattr(row, col.key, None)
                new = _scrub(val)
                if new != val:
                    setattr(row, col.key, new)
                    if isinstance(val, (dict, list)):
                        flag_modified(row, col.key)
                    n += 1
    db.commit()
    return n


# ── data ────────────────────────────────────────────────────────────────────

CITIES = {
    "الرياض": ("Riyadh", 24.7136, 46.6753, ["الملقا", "النرجس", "الياسمين", "حطين", "العليا", "الصحافة", "الربيع", "قرطبة"]),
    "جدة": ("Jeddah", 21.5433, 39.1728, ["الشاطئ", "الروضة", "الزهراء", "أبحر الشمالية", "السلامة"]),
    "الدمام": ("Dammam", 26.4207, 50.0888, ["الشاطئ الغربي", "الفيصلية", "النور"]),
}
DIST_EN = {"الملقا": "Al Malqa", "النرجس": "An Narjis", "الياسمين": "Al Yasmin", "حطين": "Hittin", "العليا": "Al Olaya", "الصحافة": "As Sahafah",
           "الربيع": "Ar Rabi", "قرطبة": "Qurtubah", "الشاطئ": "Ash Shati", "الروضة": "Ar Rawdah", "الزهراء": "Az Zahra", "أبحر الشمالية": "Obhur North",
           "السلامة": "As Salamah", "الشاطئ الغربي": "Ash Shati Al Gharbi", "الفيصلية": "Al Faisaliyah", "النور": "An Nur"}
BUILDINGS = [
    ("برج الياسمين السكني", "Al Yasmin Residence Tower", "الرياض", "residential", 12, 0, 0),
    ("مجمع النرجس للفلل", "An Narjis Villas Compound", "الرياض", "residential", 8, 0, 0),
    ("عمارة الملقا التجارية", "Al Malqa Commercial Building", "الرياض", "commercial", 4, 6, 4),
    ("أبراج العليا للمكاتب", "Olaya Office Towers", "الرياض", "commercial", 0, 4, 10),
    ("عمارة حطين ١٢", "Hittin Building 12", "الرياض", "residential", 9, 2, 0),
    ("سكن الصحافة", "As Sahafah Residence", "الرياض", "residential", 10, 0, 0),
    ("برج الشاطئ", "Ash Shati Tower", "جدة", "residential", 11, 2, 0),
    ("مركز الروضة التجاري", "Ar Rawdah Plaza", "جدة", "commercial", 0, 8, 3),
    ("عمارة أبحر", "Obhur Building", "جدة", "residential", 7, 0, 0),
    ("مجمع الفيصلية", "Al Faisaliyah Complex", "الدمام", "residential", 8, 3, 2),
]
OWNERS = [
    ("individual", None), ("individual", None), ("company", ("شركة دار الأمان العقارية", "Dar Al Aman Real Estate Co.")),
    ("individual", None), ("company", ("مؤسسة الواحة للاستثمار", "Al Waha Investment Est.")), ("individual", None),
]
BANKS = ["80", "10", "20", "05", "45", "55", "60"]


def main() -> int:
    if os.environ.get("DEMO_SEED_OK") != "1":
        print("Refusing: set DEMO_SEED_OK=1 (demo environment only).")
        return 2
    os.environ.setdefault("BACKGROUND_JOBS", "0")

    from fastapi.testclient import TestClient
    from sqlalchemy import select

    from api.database import SessionLocal
    from api.hr_models import HrProfile
    from api.hr_people_models import HrContract
    from api.main import app
    from api.models import Agent, Owner, Payment, User
    from api.security import create_token

    with TestClient(app, raise_server_exceptions=False) as c:
        db = SessionLocal()
        if db.scalar(select(Owner).where(Owner.email.like(f"%@{DOMAIN}"))):
            print("Demo data already present — nothing to do.")
            return 0
        bump("website_fields_scrubbed", scrub_website(db))
        # Sign-in accounts for the demo. Passwords come from DEMO_LOGINS (JSON
        # {"username": "password"}), injected by ECS from AWS Secrets Manager — never in git.
        import json

        from werkzeug.security import generate_password_hash

        logins = json.loads(os.environ.get("DEMO_LOGINS") or "{}")
        accounts = [("demo.admin", "Demo Administrator", "مدير النسخة التجريبية", True), ("ayub", "Ayub", "أيوب", False),
                    ("demo.hr", "Demo HR Approver", "معتمد الموارد البشرية", False)]
        for username, en_name, ar_name, sup in accounts:
            if db.scalar(select(User).where(User.username == username)):
                continue
            pw = logins.get(username) or os.urandom(18).hex()
            db.add(User(username=username, email=f"{username}@{DOMAIN}", full_name=en_name, full_name_ar=ar_name, role="admin",
                        is_super_admin=sup, email_verified=True, password_hash=generate_password_hash(pw)))
            bump("sign_in_accounts")
        # dummy staff (their HR files are added further down)
        titles = [("محاسب", "Accountant", "المالية"), ("موظفة تحصيل", "Collections officer", "التحصيل"), ("مشرف صيانة", "Maintenance supervisor", "الصيانة"),
                  ("مسوق عقاري", "Leasing agent", "التأجير"), ("أخصائية موارد بشرية", "HR specialist", "الموارد البشرية"), ("مدير عقارات", "Property manager", "إدارة الأملاك"),
                  ("موظف استقبال", "Receptionist", "الخدمات المساندة"), ("مندوب حكومي", "Government relations", "الخدمات المساندة")]
        emp_ids = []
        for k, (jt, jt_en, dept) in enumerate(titles):
            female = jt.startswith(("موظفة", "أخصائية"))
            ar, en = person(female)
            u = User(username=f"dm.{en.split()[0].lower()}{k}", email=email(en, 300 + k), full_name=ar, full_name_ar=ar, role="employee",
                     email_verified=True, password_hash=generate_password_hash(os.urandom(16).hex()))
            db.add(u); db.flush()
            emp_ids.append(u.id)
        db.commit()
        admin = db.scalar(select(User).where(User.role == "admin", User.is_active_user.is_(True)).order_by(User.is_super_admin.desc(), User.id))
        H = {"Authorization": "Bearer " + create_token(admin.id, "access", version=admin.token_version or 0)}
        other = db.scalar(select(User).where(User.role == "admin", User.is_active_user.is_(True), User.id != admin.id).order_by(User.id))
        H2 = {"Authorization": "Bearer " + create_token(other.id, "access", version=other.token_version or 0)} if other else H
        staff = db.scalars(select(User).where(User.id.in_(emp_ids))).all()
        db.close()

        def call(method: str, path: str, ok=(200, 201), as_=None, **kw):
            r = c.request(method, path, headers=as_ or H, **kw)
            if r.status_code not in ok:
                print(f"  ! {method} {path} -> {r.status_code} {r.text[:240]}")
                return None
            return r.json() if r.content and r.headers.get("content-type", "").startswith("application/json") else {}

        # ── agents
        agents = []
        for i in range(3):
            ar, en = person(False)
            a = call("POST", "/api/v1/agents", json={"name": f"مكتب {ar} للعقار", "name_ar": f"مكتب {ar} للعقار", "name_en": f"{en} Realty", "phone": phone(),
                                                       "email": email(en, i), "bank_accounts": [{"iban": iban(R.choice(BANKS)), "is_default": True}]})
            if a:
                agents.append(a); bump("agents")

        # ── owners (1–2 IBANs each)
        owners = []
        for i, (kind, comp) in enumerate(OWNERS):
            ar, en = comp if comp else person()
            accs = [{"iban": iban(R.choice(BANKS)), "is_default": True, "label": "الحساب الرئيسي"}]
            if i % 2 == 0:
                accs.append({"iban": iban(R.choice(BANKS)), "label": "حساب العقارات الجديدة"})
            body = {"owner_type": kind, "name": ar, "name_ar": ar, "name_en": en, "phone": phone(), "email": email(en, 100 + i),
                    "id_type": "cr" if kind == "company" else "national_id", "national_id": ("70" + nid()[2:]) if kind == "company" else nid(),
                    "nationality": "السعودية", "agent_id": agents[i % len(agents)]["id"] if agents and i % 3 else None, "bank_accounts": accs}
            if kind == "company":
                body.update(cr_number="10" + nid()[2:], representative_name=person(False)[0], representative_phone=phone())
            o = call("POST", "/api/v1/owners", json=body)
            if o:
                owners.append(o); bump("owners")

        # ── buildings, photos, units
        units_all: list[dict] = []
        buildings = []
        for i, (ar, en, city, ptype, apts, shops, offices) in enumerate(BUILDINGS):
            owner = owners[i % len(owners)]
            city_en, lat, lng, districts = CITIES[city]
            dist = R.choice(districts)
            assignee = R.choice(staff).id if staff else None
            b = call("POST", "/api/v1/buildings", json={
                "owner_id": owner["id"], "assignee_id": assignee, "name": ar, "name_ar": ar, "name_en": en,
                "building_code": f"DM-B{i + 1:02d}", "city": city, "city_ar": city, "city_en": city_en, "district": dist, "district_ar": dist,
                "district_en": DIST_EN[dist], "address": f"{city}، حي {dist}", "address_en": f"{DIST_EN[dist]}, {city_en}",
                "latitude": round(lat + R.uniform(-0.06, 0.06), 6), "longitude": round(lng + R.uniform(-0.06, 0.06), 6),
                "postal_code": str(R.randint(11000, 34999)), "building_number": str(R.randint(1000, 9999)), "additional_number": str(R.randint(1000, 9999)),
                "deed_number": str(R.randint(310000000000, 999999999999)), "property_type": ("villa" if "فلل" in ar else "apartment_building") if ptype == "residential" else ("office" if offices > shops else "commercial"),
                "residence_type": "families" if ptype == "residential" else None, "apartments_count": apts, "commercial_shops_count": shops,
                "offices_count": offices, "water_meter_number": str(R.randint(10**7, 10**8)), "electricity_meter_number": str(R.randint(10**9, 10**10)),
            })
            if not b:
                continue
            buildings.append(b); bump("buildings")
            for k in range(2):
                call("POST", f"/api/v1/buildings/{b['id']}/images", files={"file": (f"b{i}{k}.jpg", photo(i * 10 + k), "image/jpeg")}) and bump("photos")
            plan = [("apartment", "residential", n) for n in range(apts)] + [("shop", "commercial", n) for n in range(shops)] + [("office", "office", n) for n in range(offices)]
            for j, (utype, usage, n) in enumerate(plan):
                floor = 1 + n // 4
                num = f"{floor}{n % 4 + 1:02d}" if utype != "shop" else f"S{n + 1}"
                rooms = R.choice([2, 3, 3, 4, 5]) if utype == "apartment" else None
                area = (rooms or 2) * R.randint(28, 40) if utype == "apartment" else R.randint(45, 180)
                monthly = {"apartment": R.choice([2500, 3000, 3500, 4000, 4500, 5500, 6500]), "shop": R.choice([4000, 6000, 8000, 12000]),
                           "office": R.choice([5000, 7500, 9000, 14000])}[utype]
                label = {"apartment": "شقة", "shop": "محل", "office": "مكتب"}[utype]
                label_en = {"apartment": "Apartment", "shop": "Shop", "office": "Office"}[utype]
                u = call("POST", "/api/v1/units", json={
                    "building_id": b["id"], "name": f"{label} {num}", "name_ar": f"{label} {num}", "name_en": f"{label_en} {num}", "number": num,
                    "unit_type": utype, "usage_type": usage, "area_sqm": area, "rent_amount": monthly, "rooms_count": rooms,
                    "bathrooms_count": (rooms or 1) - 1 or 1, "is_furnished": R.random() < 0.15, "management_percentage": 5,
                })
                if u:
                    u["_monthly"], u["_usage"], u["_building"], u["_owner"] = monthly, usage, b, owner
                    units_all.append(u); bump("units")
                    if j < 2:
                        call("POST", f"/api/v1/units/{u['id']}/images", files={"file": (f"u{u['id']}.jpg", photo(5000 + u["id"], "interior"), "image/jpeg")})

        # ── link second IBAN of owners to their newest building
        for o in owners:
            full = call("GET", f"/api/v1/owners/{o['id']}")
            if not full or len(full.get("bank_accounts", [])) < 2:
                continue
            bids = [b["id"] for b in buildings if b["owner_id"] == o["id"]]
            if not bids:
                continue
            accs = full["bank_accounts"]
            payload = {k: v for k, v in full.items() if k not in ("id", "created_at", "bank_accounts")}
            payload["bank_accounts"] = [{"id": a["id"], "iban": a["iban"], "bank_name": a["bank_name"], "label": a["label"], "is_default": a["is_default"],
                                         "building_ids": [bids[-1]] if n == 1 else []} for n, a in enumerate(accs)]
            call("PUT", f"/api/v1/owners/{o['id']}", json=payload)

        # ── management contracts
        mcs = {}
        for i, o in enumerate(owners):
            props = [{"building_id": b["id"]} for b in buildings if b["owner_id"] == o["id"]]
            if not props:
                continue
            start = TODAY - relativedelta(months=R.randint(6, 20))
            m = call("POST", "/api/v1/management/contracts", json={
                "owner_id": o["id"], "contract_number": f"DM-MC-{i + 1:03d}", "contract_date": str(start), "start_date": str(start),
                "end_date": str(start + relativedelta(years=2) - timedelta(days=1)), "duration_months": 24, "auto_renew": True,
                "fee_type": "percentage", "fee_percentage": R.choice([5, 7.5, 10]), "fee_collection_method": "deduct_from_rent", "vat_rate": 15,
                "payout_cycle_months": R.choice([1, 3]), "can_market_units": True, "can_sign_leases": True, "can_collect_rent": True,
                "can_maintain": True, "maintenance_limit_amount": 2000, "properties": props})
            if m:
                mcs[o["id"]] = m; bump("management_contracts")

        # ── tenants
        tenants = []
        for i in range(86):
            company = i % 9 == 0
            if company:
                names = [("مؤسسة النخبة التجارية", "Al Nukhba Trading"), ("شركة سما للمقاولات", "Sama Contracting"), ("مكتب الركن للمحاماة", "Al Rukn Law Office"),
                         ("شركة مسار للتقنية", "Masar Tech"), ("صيدلية الشفاء", "Al Shifa Pharmacy"), ("مقهى نقطة", "Nuqta Café")]
                ar, en = names[(i // 9) % len(names)]
            else:
                ar, en = person()
            expat = not company and R.random() < 0.3
            t = call("POST", "/api/v1/tenants", json={
                "tenant_type": "company" if company else "individual", "name": ar, "name_ar": ar, "name_en": en, "phone": phone(),
                "national_id": ("70" + nid()[2:]) if company else nid("2" if expat else "1"), "email": email(en, 200 + i),
                "id_type": "cr" if company else ("iqama" if expat else "national_id"),
                "nationality": R.choice(["مصر", "الأردن", "الهند", "باكستان", "السودان"]) if expat else "السعودية",
                **({"cr_number": "10" + nid()[2:], "representative_name": person(False)[0], "tax_number": "3" + "".join(R.choice("0123456789") for _ in range(14))} if company else {}),
                "date_of_birth": None if company else str(date(R.randint(1965, 2000), R.randint(1, 12), R.randint(1, 28))),
            })
            if t:
                t["_company"] = company
                tenants.append(t); bump("tenants")

        # ── leases: ~80% occupancy, a spread of start dates, a few ending soon / ended
        R.shuffle(units_all)
        leases = []
        ti = 0
        for n, u in enumerate(units_all):
            if R.random() > 0.8 or ti >= len(tenants):
                continue
            want_company = u["_usage"] != "residential"
            pool = [t for t in tenants if t["_company"] == want_company and not t.get("_used")] or [t for t in tenants if not t.get("_used")]
            if not pool:
                break
            t = pool[0]; t["_used"] = True; ti += 1
            months_ago = R.choice([1, 2, 3, 4, 6, 8, 9, 10, 10, 11, 11, 12, 14, 18])
            start = (TODAY - relativedelta(months=months_ago)).replace(day=1)
            end = start + relativedelta(years=1) - timedelta(days=1)
            if end < TODAY:  # renewed-looking: give it a second year
                end = start + relativedelta(years=2) - timedelta(days=1)
            cycle = R.choice([1, 3, 3, 6, 6, 12]) if u["_usage"] == "residential" else R.choice([3, 6, 12])
            monthly = u["_monthly"]
            lease = call("POST", "/api/v1/contracts", json={
                "unit_id": u["id"], "tenant_id": t["id"], "contract_number": f"DM-L-{TODAY.year % 100}{n + 1:04d}",
                "contract_type": "residential" if u["_usage"] == "residential" else "commercial", "start_date": str(start), "end_date": str(end),
                "duration_years": round(((end - start).days + 1) / 365), "rent_amount": monthly,
                "total_rent_amount": monthly * round(((end - start).days + 1) / 30.4), "payment_cycle": cycle,
                "vat_rate": 0 if u["_usage"] == "residential" else 15, "insurance_amount": R.choice([0, 1000, 2000]),
                "electricity_on_tenant": True, "water_on_tenant": R.random() < 0.6,
                "management_contract_id": (mcs.get(u["_owner"]["id"]) or {}).get("id"),
                **({"agent_id": u["_owner"]["agent_id"], "agent_percentage": 2.5} if u["_owner"].get("agent_id") else {}),
                "ejar_contract_number": str(R.randint(10**10, 10**11)) if R.random() < 0.7 else None,
            })
            if lease:
                leases.append(lease); bump("leases")

        # ── payments: most past instalments paid; a handful overdue (collections)
        db = SessionLocal()
        lease_ids = [l["id"] for l in leases]
        pays = db.scalars(select(Payment).where(Payment.contract_id.in_(lease_ids)).order_by(Payment.due_date)).all() if lease_ids else []
        pay_rows = [(p.id, p.due_date, p.contract_id) for p in pays]
        db.close()
        late_contracts = set(R.sample(lease_ids, k=min(7, len(lease_ids))))
        overdue = []
        for pid, due, cid in pay_rows:
            if due > TODAY:
                continue
            if cid in late_contracts and due > TODAY - timedelta(days=95):
                overdue.append(pid)
                continue
            paid_on = due + timedelta(days=R.choice([0, 0, 1, 2, 3, 5, 9]))
            if paid_on > TODAY:
                paid_on = TODAY
            if call("POST", f"/api/v1/payments/{pid}/pay", json={"payment_method": R.choice(["bank_transfer", "bank_transfer", "cash", "cheque"]),
                                                                  "receipt_number": f"DM-R{pid:05d}", "paid_date": str(paid_on)}):
                bump("payments_paid")
                if due < TODAY - timedelta(days=40) and R.random() < 0.75:
                    call("POST", f"/api/v1/payments/{pid}/owner-transfer", json={"transferred_date": str(paid_on + timedelta(days=R.randint(3, 12))),
                                                                                 "reference": f"TRF{R.randint(100000, 999999)}"}) and bump("owner_transfers")
        notes = [("call", "تم الاتصال، وعد بالسداد نهاية الأسبوع"), ("no_answer", "لم يرد على الاتصال"), ("whatsapp", "أُرسل تذكير عبر واتساب"),
                 ("promise", "وعد بسداد الدفعة"), ("visit", "زيارة ميدانية للوحدة"), ("escalate", "تصعيد للإدارة القانونية")]
        for pid in overdue:
            bump("payments_overdue")
            for kind, note in R.sample(notes, k=R.randint(1, 3)):
                body = {"kind": kind, "note": note}
                if kind == "promise":
                    body.update(promise_date=str(TODAY + timedelta(days=R.randint(2, 10))))
                call("POST", f"/api/v1/collections/{pid}/actions", json=body) and bump("collection_actions")

        # ── expenses
        cats = [("maintenance", "صيانة مضخة المياه", 1850), ("utilities", "فاتورة كهرباء المرافق العامة", 940), ("cleaning", "عقد نظافة شهري", 1200),
                ("security", "حراسة المبنى", 2500), ("insurance", "تأمين المبنى السنوي", 6400), ("government_fees", "رسوم بلدية", 800),
                ("marketing", "إعلان وحدات شاغرة", 650), ("legal", "أتعاب محامٍ — قضية إخلاء", 3500), ("maintenance", "صيانة المصعد الدورية", 1500)]
        for k in range(28):
            cat, desc, amt = R.choice(cats)
            b = R.choice(buildings)
            e = call("POST", "/api/v1/expenses", json={"owner_id": b["owner_id"], "building_id": b["id"], "category": cat, "description": desc, "description_ar": desc,
                                                         "amount": round(amt * R.uniform(0.7, 1.4)), "expense_date": str(TODAY - timedelta(days=R.randint(0, 200))),
                                                         "paid_by": R.choice(["company", "company", "owner"]), "vendor_name": R.choice(["مؤسسة الإتقان", "شركة الصيانة المتحدة", "مكتب النظافة الحديث", None]),
                                                         "receipt_number": f"DM-E{k + 1:04d}"})
            if e:
                bump("expenses")
                if e.get("status") == "pending" and k % 3:
                    call("POST", f"/api/v1/expenses/{e['id']}/decision", json={"approve": True})

        # ── maintenance work orders through their workflow
        issues = [("plumbing", "تسرب مياه في الحمام", "high"), ("ac", "المكيف لا يبرد", "high"), ("electrical", "انقطاع الكهرباء في المطبخ", "emergency"),
                  ("carpentry", "باب الغرفة لا يُغلق", "normal"), ("painting", "إعادة دهان بعد الإخلاء", "low"), ("elevator", "توقف المصعد", "emergency"),
                  ("pest", "مكافحة حشرات", "normal"), ("appliances", "عطل سخان الماء", "normal"), ("fire_safety", "فحص طفايات الحريق", "low")]
        leased_units = {l["unit_id"] for l in leases}
        for k in range(18):
            u = R.choice([x for x in units_all if x["id"] in leased_units] or units_all)
            cat, title, pri = R.choice(issues)
            wo = call("POST", "/api/v1/maintenance/work-orders", json={
                "building_id": u["_building"]["id"], "unit_id": u["id"], "title": title, "description": f"{title} — {u['name_ar']}",
                "category": cat, "priority": pri, "reported_by": R.choice(["tenant", "tenant", "staff", "inspection"]),
                "reporter_name": person()[0], "reporter_phone": phone()})
            if not wo:
                continue
            bump("work_orders")
            stage = k % 6  # 0 new · 1 assigned · 2 estimate · 3 in progress · 4 completed · 5 closed
            wid = wo["id"]
            if stage >= 1:
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/assign", json={"assignee_id": R.choice(staff).id if staff else None,
                                                                                     "vendor_name": R.choice(["مؤسسة الفني الأول", "شركة التبريد الذهبي", "ورشة النجار"]), "vendor_phone": phone()})
            if stage >= 2:
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/estimate", json={"amount": R.choice([250, 450, 800, 1400, 2600]), "charge_to": R.choice(["owner", "owner", "tenant"]),
                                                                                       "note": "عرض سعر الفني"})
            if stage >= 3:
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/decision", ok=(200, 201, 409), json={"approve": True})  # small ones auto-approve
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/start")
            if stage >= 4:
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/complete", json={"actual_cost": R.choice([240, 430, 780, 1350]), "resolution": "تم الإصلاح والتأكد من سلامة العمل", "post_expense": True})
            if stage >= 5:
                call("POST", f"/api/v1/maintenance/work-orders/{wid}/close")

        # ── renewals pipeline (leases ending within the window)
        call("GET", "/api/v1/renewals")
        rlist = call("GET", "/api/v1/renewals") or []
        items = rlist if isinstance(rlist, list) else rlist.get("items", [])
        for n, r in enumerate(items[:12]):
            rid = r["id"]
            bump("renewals")
            if n % 4 >= 1:
                call("POST", f"/api/v1/renewals/{rid}/contact", json={"tenant_intent": R.choice(["renew", "renew", "undecided", "leave"]), "note": "تواصل هاتفي مع المستأجر",
                                                                      "next_follow_up": str(TODAY + timedelta(days=R.randint(3, 14)))})
            if n % 4 >= 2:
                call("POST", f"/api/v1/renewals/{rid}/offer", json={"proposed_rent": round(float(r.get("current_rent") or 30000) * R.choice([1.0, 1.05, 1.08])), "note": "عرض تجديد"})

        # ── support tickets
        tickets = [("لا أستطيع رفع صورة العقد", "عند رفع ملف PDF للعقد تظهر رسالة خطأ.", "technical"), ("طلب إضافة تقرير شهري للملاك", "نحتاج تقريراً شهرياً مختصراً يُرسل للملاك.", "feature"),
                   ("استفسار عن صلاحيات موظف التحصيل", "ما الصلاحيات المناسبة لموظف التحصيل؟", "other")]
        for subj, body, cat in tickets:
            call("POST", "/api/v1/support/tickets", data={"subject": subj, "body": body, "category": cat, "priority": "normal"}) and bump("support_tickets")

        # ── HR: dummy employees with profiles, contracts, attendance, requests, loans, assets, payroll
        # a separate demo establishment, so its payroll only holds the dummy staff
        from api.hr_people_models import HrPersonal

        cj = call("POST", "/api/v1/hr/companies", json={"name_ar": "مؤسسة تجريبية — بيانات عرض", "name_en": "Demo establishment (dummy data)", "short_code": "DEMO",
                                                         "cr_number": "1010" + nid()[4:], "color": "#7a5c3e", "active": True})
        comp_id = cj["id"] if cj else None
        db = SessionLocal()
        for k, ((jt, jt_en, dept), uid) in enumerate(zip(titles, emp_ids)):
            u = db.get(User, uid)
            db.add(HrProfile(user_id=u.id, company_id=comp_id, employee_no=f"DM{100 + k}", department=dept, job_title=jt,
                             hire_date=TODAY - relativedelta(months=R.randint(4, 40)), nationality="السعودية" if R.random() < 0.7 else "مصر",
                             work_mode="hybrid" if k == 4 else "office", remote_days="0" if k == 4 else None, annual_leave_days=21 if k % 3 else 30))
            db.add(HrPersonal(user_id=u.id, bank_name="مصرف الراجحي", iban=iban("80")))
        db.commit(); db.close()
        bump("employees", len(emp_ids))

        for k, uid in enumerate(emp_ids):
            basic = R.choice([5000, 6500, 8000, 9500, 12000, 15000])
            hc = call("POST", "/api/v1/hr/contracts", json={"user_id": uid, "company_id": comp_id, "contract_type": "unlimited",
                                                           "job_title": titles[k][0], "start_date": str(TODAY - relativedelta(months=R.randint(4, 30))),
                                                           "basic_salary": basic, "housing_allowance": round(basic * 0.25), "transport_allowance": round(basic * 0.1),
                                                           "annual_leave_days": 21})
            if hc:
                db = SessionLocal(); x = db.get(HrContract, hc["id"]); x.status = "accepted"; db.commit(); db.close(); bump("hr_contracts")

        # attendance: last 30 days for the dummy staff (Fri/Sat weekend)
        day = TODAY - timedelta(days=30)
        while day <= TODAY:
            if day.weekday() not in (4, 5):
                for uid in emp_ids:
                    if R.random() < 0.06:
                        continue  # absent
                    cin = time(8, 0) if R.random() < 0.7 else time(8, R.randint(5, 50))
                    cout = time(16 + R.randint(0, 1), R.randint(0, 59))
                    call("PUT", "/api/v1/hr/attendance", json={"user_id": uid, "day": str(day), "check_in": cin.strftime("%H:%M"),
                                                               "check_out": cout.strftime("%H:%M") if day < TODAY else None}) and bump("attendance_days")
            day += timedelta(days=1)

        # requests: leave / permission / ticket / field work — some approved, some pending
        for k, uid in enumerate(emp_ids):
            s = TODAY + timedelta(days=R.randint(5, 40))
            while s.weekday() in (4, 5):
                s += timedelta(days=1)
            reqs = [{"kind": "leave", "user_id": uid, "leave_type": R.choice(["annual", "annual", "sick", "emergency"]), "start_date": str(s), "end_date": str(s + timedelta(days=R.randint(1, 6))), "reason": "إجازة"},
                    {"kind": "permission", "user_id": uid, "permission_type": "early_leave", "start_date": str(next(d for d in (TODAY + timedelta(days=x) for x in range(R.randint(1, 4), 12)) if d.weekday() not in (4, 5))), "from_time": "14:00", "to_time": "16:00", "reason": "موعد طبي"}]
            if k % 3 == 0:
                reqs.append({"kind": "work_location", "user_id": uid, "location_type": "field", "start_date": str(next(d for d in (TODAY + timedelta(days=x) for x in range(2, 12)) if d.weekday() not in (4, 5))), "from_time": "09:00", "to_time": "13:00",
                             "location_note": "معاينة عقار جديد", "reason": "مهمة ميدانية"})
            if k == 2:
                reqs.append({"kind": "ticket", "user_id": uid, "ticket_purpose": "annual_leave", "start_date": str(TODAY + timedelta(days=45)), "return_date": str(TODAY + timedelta(days=60)),
                             "from_city": "الرياض", "to_city": "القاهرة", "round_trip": True, "travellers": 1, "travel_class": "economy", "estimated_cost": 2400})
            for n, body in enumerate(reqs):
                r = call("POST", "/api/v1/hr/requests", json=body)
                if r:
                    bump("hr_requests")
                    if (k + n) % 2 == 0 and r.get("status") == "pending":
                        call("POST", f"/api/v1/hr/requests/{r['id']}/decision", json={"approve": True, "note": "موافق"})

        # loans
        for k, uid in enumerate(emp_ids[:3]):
            ln = call("POST", "/api/v1/hr/payroll/loans", json={"user_id": uid, "kind": "advance" if k else "loan", "amount": [6000, 1500, 2000][k],
                                                                  "installments": [6, 1, 2][k], "start_month": (TODAY.replace(day=1)).strftime("%Y-%m"), "reason": "سلفة", "consent": True})
            if ln:
                bump("loans")
                if k != 2:
                    call("POST", f"/api/v1/hr/payroll/loans/{ln['id']}/decide", json={"approve": True})

        # assets
        for k, (kind, name, model) in enumerate([("laptop", "حاسب محمول", "Lenovo ThinkPad T14"), ("phone", "جوال العمل", "iPhone 15"), ("car", "سيارة الشركة", "Toyota Camry 2024"),
                                                  ("laptop", "حاسب محمول", "MacBook Air M3"), ("sim", "شريحة بيانات", "STC 5G")]):
            a = call("POST", "/api/v1/hr/assets", json={"company_id": comp_id, "kind": kind, "name": name, "brand_model": model,
                                                        "serial": f"DM-SN-{R.randint(100000, 999999)}", "value": R.choice([1200, 3800, 5200, 98000]), "condition": "good",
                                                        "purchase_date": str(TODAY - timedelta(days=R.randint(30, 600)))})
            if a:
                bump("assets")
                if k < 4 and emp_ids:
                    call("POST", f"/api/v1/hr/assets/{a['id']}/assign", json={"user_id": emp_ids[k], "note": "تسليم عهدة"})

        # payroll: last month paid, this month in review
        if comp_id:
            last = (TODAY.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
            run = call("POST", "/api/v1/hr/payroll/runs", json={"company_id": comp_id, "month": last, "notes": "مسير تجريبي"})
            if run:
                bump("payroll_runs")
                call("POST", f"/api/v1/hr/payroll/runs/{run['id']}/submit")
                call("POST", f"/api/v1/hr/payroll/runs/{run['id']}/approve", as_=H2)  # a second person approves
                call("POST", f"/api/v1/hr/payroll/runs/{run['id']}/paid", json={"payment_date": str(TODAY.replace(day=1))})
            run2 = call("POST", "/api/v1/hr/payroll/runs", json={"company_id": comp_id, "month": TODAY.strftime("%Y-%m"), "notes": "مسير الشهر الحالي"})
            if run2:
                bump("payroll_runs")
                call("POST", f"/api/v1/hr/payroll/runs/{run2['id']}/submit")

    print("Demo data created:")
    for k, v in LOG.items():
        print(f"  {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
