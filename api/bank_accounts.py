"""Bank accounts (IBANs) of owners and agents, each linkable to buildings.

An owner or agent may hold several IBANs. Each account can be linked to buildings: rent of a
linked building goes to that account; a building with no linked account uses the holder's
default account. The legacy ``owners.iban`` / ``agents.iban`` columns mirror the default account
so older code paths (imports, Ejar checks, statements) keep working.
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

from fastapi import HTTPException, status
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from api.models import Agent, BankAccount, BankAccountLink, Building, Owner

bank_account_buildings = BankAccountLink.__table__

MAX_ACCOUNTS = 20
_IBAN_RE = re.compile(r"^[A-Z]{2}\d{2}[A-Z0-9]{10,30}$")


def normalize_iban(v: Optional[str]) -> str:
    return re.sub(r"[\s\-]+", "", v or "").upper()


def iban_valid(v: str) -> bool:
    v = normalize_iban(v)
    if not _IBAN_RE.fullmatch(v):
        return False
    if v.startswith("SA") and len(v) != 24:
        return False
    return int("".join(str(int(ch, 36)) for ch in (v[4:] + v[:4]))) % 97 == 1


def bank_from_iban(iban: str) -> Optional[str]:
    from api.services.payroll import BANK_CODES

    iban = normalize_iban(iban)
    if iban.startswith("SA") and len(iban) >= 6:
        hit = BANK_CODES.get(iban[4:6])
        return hit[1] if hit else None
    return None


class BankAccountIn(BaseModel):
    id: Optional[int] = None
    bank_name: Optional[str] = Field(default=None, max_length=100)
    iban: str = Field(min_length=15, max_length=42)
    account_holder: Optional[str] = Field(default=None, max_length=150)
    label: Optional[str] = Field(default=None, max_length=100)
    is_default: bool = False
    building_ids: list[int] = Field(default_factory=list, max_length=500)

    @field_validator("iban")
    @classmethod
    def _iban(cls, v: str) -> str:
        v = normalize_iban(v)
        if not iban_valid(v):
            raise ValueError("invalid IBAN")
        return v

    @field_validator("bank_name", "account_holder", "label")
    @classmethod
    def _strip(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip()
        return v or None


class BankAccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    bank_name: Optional[str] = None
    iban: str
    account_holder: Optional[str] = None
    label: Optional[str] = None
    is_default: bool = False
    building_ids: list[int] = []
    building_names: list[dict] = []


def holder_building_ids(db: Session, holder: Owner | Agent) -> set[int]:
    """Buildings this holder's accounts may be linked to (scope-filtered for scoped users)."""
    if isinstance(holder, Owner):
        q = select(Building.id).where(Building.owner_id == holder.id)
    else:
        q = select(Building.id).join(Owner, Building.owner_id == Owner.id).where(Owner.agent_id == holder.id)
    return set(db.scalars(q).all())


def _fk(holder: Owner | Agent) -> dict:
    return {"owner_id": holder.id} if isinstance(holder, Owner) else {"agent_id": holder.id}


def _accounts(db: Session, holder: Owner | Agent) -> list[BankAccount]:
    col = BankAccount.owner_id if isinstance(holder, Owner) else BankAccount.agent_id
    return list(db.scalars(select(BankAccount).where(col == holder.id).order_by(BankAccount.is_default.desc(), BankAccount.id)).all())


def _sync_legacy(holder: Owner | Agent, accounts: list[BankAccount]) -> None:
    default = next((a for a in accounts if a.is_default), accounts[0] if accounts else None)
    holder.iban = default.iban if default else None
    holder.bank_name = default.bank_name if default else None


def apply_accounts(db: Session, holder: Owner | Agent, items: Optional[list[BankAccountIn]],
                   legacy_iban: Optional[str] = None, legacy_bank: Optional[str] = None) -> None:
    """Replace the holder's accounts with ``items`` (caller commits).

    ``items is None`` means an older client that only knows the single iban/bank_name field:
    that value becomes / updates the default account.
    """
    db.flush()  # the holder needs an id
    existing = _accounts(db, holder)

    if items is None:
        iban = normalize_iban(legacy_iban)
        if not iban:
            return  # nothing sent — keep whatever accounts exist
        same = next((a for a in existing if a.iban == iban), None)
        if same is not None:  # an existing account: just make it the default
            for a in existing:
                a.is_default = a is same
            existing.sort(key=lambda a: not a.is_default)
            _sync_legacy(holder, existing)
            return
        default = next((a for a in existing if a.is_default), existing[0] if existing else None)
        if default is None:
            default = BankAccount(**_fk(holder), iban=iban, bank_name=legacy_bank or bank_from_iban(iban), is_default=True)
            db.add(default)
            existing = [default]
        else:
            default.iban, default.is_default = iban, True
            default.bank_name = legacy_bank or default.bank_name or bank_from_iban(iban)
        _sync_legacy(holder, existing)
        return

    if len(items) > MAX_ACCOUNTS:
        raise HTTPException(422, f"At most {MAX_ACCOUNTS} bank accounts")
    seen: set[str] = set()
    for it in items:
        if it.iban in seen:
            raise HTTPException(422, f"Duplicate IBAN {it.iban[-4:]}")
        seen.add(it.iban)

    by_id = {a.id: a for a in existing}
    visible = holder_building_ids(db, holder)
    claimed: set[int] = set()
    for it in items:
        bad = set(it.building_ids) - visible
        if bad:
            raise HTTPException(422, "A linked building does not belong to this owner/agent")
        dup = claimed & set(it.building_ids)
        if dup:
            raise HTTPException(422, "A building can be linked to one account only")
        claimed |= set(it.building_ids)
        if it.id is not None and it.id not in by_id:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Bank account not found")

    keep_ids = {it.id for it in items if it.id is not None}
    for a in existing:
        if a.id not in keep_ids:
            db.delete(a)

    want_default = next((i for i, it in enumerate(items) if it.is_default), 0)
    saved: list[BankAccount] = []
    for i, it in enumerate(items):
        acc = by_id.get(it.id) if it.id is not None else None
        if acc is None:
            acc = BankAccount(**_fk(holder))
            db.add(acc)
        acc.iban = it.iban
        acc.bank_name = it.bank_name or bank_from_iban(it.iban)
        acc.account_holder, acc.label = it.account_holder, it.label
        acc.is_default = i == want_default
        saved.append(acc)
    db.flush()

    # Building links: only touch buildings this user can see, so a scoped user never
    # unlinks a building that is outside their scope.
    acc_ids = [a.id for a in saved]
    if visible and acc_ids:
        db.execute(delete(bank_account_buildings).where(
            bank_account_buildings.c.bank_account_id.in_(acc_ids),
            bank_account_buildings.c.building_id.in_(visible),
        ))
    rows = [{"bank_account_id": acc.id, "building_id": b} for acc, it in zip(saved, items) for b in set(it.building_ids)]
    if rows:
        db.execute(insert(bank_account_buildings), rows)  # id is autoincrement
    for acc in saved:
        db.expire(acc, ["buildings"])
    _sync_legacy(holder, saved)


def account_for(holder: Owner | Agent | None, building_id: Optional[int] = None) -> Optional[BankAccount]:
    """The account rent of ``building_id`` goes to: the linked one, else the default."""
    if holder is None:
        return None
    accounts = list(holder.bank_accounts)
    if building_id is not None:
        for a in accounts:
            if building_id in a.building_ids:
                return a
    return next((a for a in accounts if a.is_default), accounts[0] if accounts else None)


def iban_for(holder: Owner | Agent | None, building_id: Optional[int] = None) -> tuple[Optional[str], Optional[str]]:
    """(iban, bank_name) for a holder and building, falling back to the legacy columns."""
    if holder is None:
        return None, None
    acc = account_for(holder, building_id)
    if acc is not None:
        return acc.iban, acc.bank_name
    return (normalize_iban(holder.iban) or None), holder.bank_name


def masked_accounts(holder: Owner | Agent | None, locale: str = "ar", full: bool = False) -> list[dict]:
    """Accounts with the buildings they serve, for statements and the owner portal."""
    if holder is None:
        return []
    out = []
    for a in holder.bank_accounts:
        out.append({
            "id": a.id,
            "bank_name": a.bank_name,
            "label": a.label,
            "iban": a.iban if full else None,
            "iban_last4": a.iban[-4:],
            "is_default": a.is_default,
            "buildings": [(b.name_en if locale == "en" else b.name_ar) or b.name for b in a.buildings],
        })
    return out


def normalize_holder(db: Session, holder: Owner | Agent) -> None:
    """Exactly one default account (the first marked, else the oldest); legacy columns follow it.
    Fills a missing bank name from the IBAN."""
    db.flush()
    accs = _accounts(db, holder)
    if not accs:
        return
    default = next((a for a in sorted(accs, key=lambda a: a.id) if a.is_default), min(accs, key=lambda a: a.id))
    for a in accs:
        a.is_default = a is default
        a.iban = normalize_iban(a.iban)
        if not a.bank_name:
            a.bank_name = bank_from_iban(a.iban)
    _sync_legacy(holder, [default])


def sync_from_legacy(db: Session, holders: Iterable[Owner | Agent]) -> None:
    """After a spreadsheet import set ``iban`` directly, mirror it into the default account."""
    for h in holders:
        iban = normalize_iban(h.iban)
        if not iban:
            continue
        accs = _accounts(db, h)
        if any(a.iban == iban for a in accs):
            continue
        apply_accounts(db, h, None, iban, h.bank_name)


def backfill(engine) -> None:
    """One account per owner/agent that has a legacy IBAN but no accounts yet (idempotent).
    Also moves links from the first version's ``bank_account_buildings`` table."""
    from sqlalchemy import inspect, text

    if inspect(engine).has_table("bank_account_buildings"):
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO bank_account_links (bank_account_id, building_id) "
                "SELECT o.bank_account_id, o.building_id FROM bank_account_buildings o "
                "WHERE NOT EXISTS (SELECT 1 FROM bank_account_links n WHERE n.bank_account_id = o.bank_account_id AND n.building_id = o.building_id)"))
            conn.execute(text("DROP TABLE bank_account_buildings"))
    with Session(engine) as db:
        for model, col in ((Owner, BankAccount.owner_id), (Agent, BankAccount.agent_id)):
            have = select(col).where(col.is_not(None))
            for h in db.scalars(select(model).where(model.iban.is_not(None), model.iban != "", model.id.not_in(have))).all():
                iban = normalize_iban(h.iban)
                if iban:
                    db.add(BankAccount(**_fk(h), iban=iban, bank_name=h.bank_name or bank_from_iban(iban), is_default=True))
        db.commit()
