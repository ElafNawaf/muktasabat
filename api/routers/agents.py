from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from api.bank_accounts import apply_accounts, holder_building_ids

from api.deps import CurrentUser, DbSession
from api.models import Agent
from api.permissions import Perm
from api.schemas.agent import AgentCreate, AgentRead, AgentUpdate
from api.permissions import PermAny

ReadAgents = PermAny("agents.view", "contracts.view", "management_contracts.view", "payments.view")

router = APIRouter(prefix="/agents", tags=["agents"])


@router.get("", response_model=list[AgentRead])
def list_agents(db: DbSession, _user: ReadAgents):
    return db.scalars(select(Agent).options(selectinload(Agent.bank_accounts)).order_by(Agent.name)).all()


@router.get("/{agent_id}", response_model=AgentRead)
def get_agent(agent_id: int, db: DbSession, _user: ReadAgents):
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")
    return agent


@router.get("/{agent_id}/bank-buildings")
def bank_buildings(agent_id: int, db: DbSession, _user: ReadAgents):
    """Buildings this agent's IBANs can be linked to."""
    from api.models import Building

    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")
    ids = holder_building_ids(db, agent)
    rows = db.scalars(select(Building).where(Building.id.in_(ids)).order_by(Building.name)).all() if ids else []
    return [{"id": b.id, "name": b.name, "name_ar": b.name_ar, "name_en": b.name_en, "owner_id": b.owner_id} for b in rows]


@router.post("", response_model=AgentRead, status_code=status.HTTP_201_CREATED)
def create_agent(payload: AgentCreate, db: DbSession, _user: Perm("agents", "create")):
    agent = Agent(**payload.model_dump(exclude={"bank_accounts"}))
    db.add(agent)
    apply_accounts(db, agent, payload.bank_accounts, payload.iban, payload.bank_name)
    db.commit()
    db.refresh(agent)
    return agent


@router.put("/{agent_id}", response_model=AgentRead)
def update_agent(
    agent_id: int,
    payload: AgentUpdate,
    db: DbSession,
    _user: Perm("agents", "edit"),
):
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")
    for field, value in payload.model_dump(exclude={"bank_accounts"}).items():
        setattr(agent, field, value)
    apply_accounts(db, agent, payload.bank_accounts, payload.iban, payload.bank_name)
    db.commit()
    db.refresh(agent)
    return agent


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: int, db: DbSession, _user: Perm("agents", "delete")):
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Agent not found")
    db.delete(agent)
    db.commit()
