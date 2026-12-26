"""Fabriques communes aux tests des modifications faites par un agent (`/agent-edits`)."""
from datetime import datetime

from app.controllers.deps import get_current_user
from app.main import app
from app.models.account import Account
from app.models.transaction import Transaction
from app.services.budget.balances import recalculate_running_balances


def make_token(client, *, can_write: bool = True, name: str = "Claude Code") -> dict[str, str]:
    """En-têtes d'un jeton MCP neuf ; l'authentification réelle s'applique ensuite."""
    response = client.post("/admin/mcp-tokens", json={"name": name, "current_password": "admin", "can_write": can_write})
    assert response.status_code == 201, response.text
    app.dependency_overrides.pop(get_current_user, None)
    return {"Authorization": f"Bearer {response.json()['token']}"}


def as_owner():
    """Rétablit la session de l'interface (les routes /admin refusent un jeton MCP)."""
    app.dependency_overrides[get_current_user] = lambda: "admin"


def account(db, name: str = "Courant", type_: str = "courant", currency: str = "EUR") -> Account:
    row = Account(name=name, type=type_, currency=currency, active=True)
    db.add(row)
    db.commit()
    return row


def transaction(db, owner: Account, amount: float, *, day: int = 5, merchant: str = "CARREFOUR CITY", type_: str = "Sortie", **fields) -> Transaction:
    row = Transaction(
        account_id=owner.id, date=datetime(2026, 11, day), month_label="Novembre", type=type_, merchant=merchant, amount=amount,
        original_amount=amount, currency=owner.currency, running_balance=0.0, **fields)
    db.add(row)
    db.flush()
    recalculate_running_balances(db, owner.id)
    db.commit()
    return row


def undo(client, *ids: int) -> dict:
    as_owner()
    response = client.post("/admin/agent-edits/undo", json={"ids": list(ids)})
    assert response.status_code == 200, response.text
    return response.json()
