"""Modifications faites par un agent (token MCP avec droit d'écriture) ; leur journal : `agent_history.py`.

`/agent-edits/` est la seule porte d'écriture d'un token MCP (`controllers/deps.py`) : une route ajoutée ici lui est
ouverte, partout ailleurs elle lui est refusée."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.controllers.deps import get_db, get_writing_agent
from app.schemas.agent_edits import (
    AgentAliasCreate,
    AgentCategoryCreate,
    AgentCategoryUpdate,
    AgentEditResult,
    AgentIdentity,
    AgentMerchantCreate,
    AgentMerchantUpdate,
    AgentRuleCreate,
    AgentRuleUpdate,
    AgentTagCreate,
    AgentTagUpdate,
    AgentTransactionsUpdate,
    AgentTransactionUpdate,
)
from app.services.systeme.agent_edits import actions

router = APIRouter(prefix="/agent-edits", tags=["agent-edits"])

DB = Depends(get_db)
AGENT = Depends(get_writing_agent)
DRY_RUN = Query(default=False, description="Simule : rend l'effet complet sans rien écrire")


@router.patch("/transactions", response_model=AgentEditResult)
def edit_transactions(payload: AgentTransactionsUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.edit_transactions(db, agent, payload, dry_run)


@router.patch("/transactions/{transaction_id}", response_model=AgentEditResult)
def edit_transaction(
    transaction_id: int, payload: AgentTransactionUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT,
) -> AgentEditResult:
    return actions.edit_transaction(db, agent, transaction_id, payload, dry_run)


@router.post("/categories", response_model=AgentEditResult)
def create_category(payload: AgentCategoryCreate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.create_category(db, agent, payload, dry_run)


@router.patch("/categories/{category_id}", response_model=AgentEditResult)
def edit_category(
    category_id: int, payload: AgentCategoryUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT,
) -> AgentEditResult:
    return actions.edit_category(db, agent, category_id, payload, dry_run)


@router.post("/tags", response_model=AgentEditResult)
def create_tag(payload: AgentTagCreate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.create_tag(db, agent, payload, dry_run)


@router.patch("/tags/{tag_id}", response_model=AgentEditResult)
def edit_tag(tag_id: int, payload: AgentTagUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.edit_tag(db, agent, tag_id, payload, dry_run)


@router.post("/merchants", response_model=AgentEditResult)
def create_merchant(payload: AgentMerchantCreate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.create_merchant(db, agent, payload, dry_run)


@router.patch("/merchants/{merchant_id}", response_model=AgentEditResult)
def edit_merchant(
    merchant_id: int, payload: AgentMerchantUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT,
) -> AgentEditResult:
    return actions.edit_merchant(db, agent, merchant_id, payload, dry_run)


@router.post("/merchants/{merchant_id}/aliases", response_model=AgentEditResult)
def add_alias(
    merchant_id: int, payload: AgentAliasCreate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT,
) -> AgentEditResult:
    return actions.add_alias(db, agent, merchant_id, payload, dry_run)


@router.post("/categorization-rules", response_model=AgentEditResult)
def create_rule(payload: AgentRuleCreate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.create_rule(db, agent, payload, dry_run)


@router.post("/categorization-rules/apply", response_model=AgentEditResult)
def apply_rules(dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.apply_rules(db, agent, dry_run)


@router.patch("/categorization-rules/{rule_id}", response_model=AgentEditResult)
def edit_rule(rule_id: int, payload: AgentRuleUpdate, dry_run: bool = DRY_RUN, db: Session = DB, agent: AgentIdentity = AGENT) -> AgentEditResult:
    return actions.edit_rule(db, agent, rule_id, payload, dry_run)
