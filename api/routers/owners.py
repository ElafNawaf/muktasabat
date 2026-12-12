from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from api.bank_accounts import apply_accounts, holder_building_ids

from api.deps import CurrentUser, DbSession
from api.permissions import Perm
from api.models import Agent, Owner
from api.schemas.owner import OwnerCreate, OwnerRead, OwnerUpdate
from api.permissions import PermAny

ReadOwners = PermAny("owners.view", "properties.view", "management_contracts.view", "payments.view", "expenses.view", "contracts.view")

router = APIRouter(prefix="/owners", tags=["owners"])


def _validate_agent_id(db: DbSession, agent_id: int | None) -> None:
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")


@router.get("", response_model=list[OwnerRead])
def list_owners(db: DbSession, _user: ReadOwners):
    return db.scalars(select(Owner).options(selectinload(Owner.bank_accounts)).order_by(Owner.name)).all()


@router.get("/{owner_id}", response_model=OwnerRead)
def get_owner(owner_id: int, db: DbSession, _user: ReadOwners):
    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Owner not found")
    return owner


@router.get("/{owner_id}/bank-buildings")
def bank_buildings(owner_id: int, db: DbSession, _user: ReadOwners):
    """Buildings this owner's IBANs can be linked to."""
    from api.models import Building

    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Owner not found")
    ids = holder_building_ids(db, owner)
    rows = db.scalars(select(Building).where(Building.id.in_(ids)).order_by(Building.name)).all() if ids else []
    return [{"id": b.id, "name": b.name, "name_ar": b.name_ar, "name_en": b.name_en, "owner_id": b.owner_id} for b in rows]


@router.post("", response_model=OwnerRead, status_code=status.HTTP_201_CREATED)
def create_owner(payload: OwnerCreate, db: DbSession, _user: Perm("owners", "create")):
    _validate_agent_id(db, payload.agent_id)
    owner = Owner(**payload.model_dump(exclude={"bank_accounts"}))
    db.add(owner)
    apply_accounts(db, owner, payload.bank_accounts, payload.iban, payload.bank_name)
    db.commit()
    db.refresh(owner)
    return owner


@router.put("/{owner_id}", response_model=OwnerRead)
def update_owner(
    owner_id: int,
    payload: OwnerUpdate,
    db: DbSession,
    _user: Perm("owners", "edit"),
):
    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Owner not found")
    _validate_agent_id(db, payload.agent_id)
    for field, value in payload.model_dump(exclude={"bank_accounts"}).items():
        setattr(owner, field, value)
    apply_accounts(db, owner, payload.bank_accounts, payload.iban, payload.bank_name)
    db.commit()
    db.refresh(owner)
    return owner


@router.delete("/{owner_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_owner(owner_id: int, db: DbSession, _user: Perm("owners", "delete")):
    owner = db.get(Owner, owner_id)
    if owner is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Owner not found")
    db.delete(owner)
    db.commit()
