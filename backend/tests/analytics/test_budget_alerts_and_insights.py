"""Alertes de budget par catégorie (hors compte titres-restaurant) et insights mensuels, à date figée."""
from datetime import datetime

from fastapi.testclient import TestClient
from freezegun import freeze_time
from sqlalchemy.orm import Session

from app.domain.finance import month_label_from_date
from app.models.account import Account
from app.models.category import Category
from app.models.salary_config import SalaryConfig
from app.models.transaction import Transaction

NOW = "2026-06-15 10:00:00"


@freeze_time(NOW)
def test_budget_alert_counts_spending_but_ignores_meal_voucher_account(client: TestClient, db_session: Session):
    cat = Category(name="Food", type="depense", monthly_limit=100.0)
    account = Account(name="Wallet", type="courant", currency="EUR", active=True)
    tr_account = Account(name="Ticket Restaurant", type="courant", currency="EUR", active=True)
    db_session.add_all([cat, account, tr_account])
    db_session.commit()
    db_session.add(SalaryConfig(salary_account_id=account.id, ticket_account_id=tr_account.id, net_salary=2000.0,
                                ticket_value=10.50, ticket_employee_share=4.20, is_active=True))
    db_session.commit()
    for acc_id, merchant, amount in ((account.id, "Expensive Restaurant", 120.0), (tr_account.id, "Midi Lunch", 15.0)):
        created = client.post("/transactions", json={
            "account_id": acc_id, "date": "2026-06-10T12:00:00", "type": "Sortie", "merchant": merchant,
            "category_id": cat.id, "amount": amount,
        })
        assert created.status_code == 201

    response = client.get("/analytics/budget-alerts", params={"year": 2026, "month": 6})

    assert response.status_code == 200
    food_alert = next(a for a in response.json() if a["category_name"] == "Food")
    assert food_alert["monthly_spent"] == 120.0  # les 15 € du compte titres-restaurant ne comptent pas
    assert food_alert["monthly_limit"] == 100.0
    assert food_alert["monthly_ratio"] == 1.2


@freeze_time(NOW)
def test_insights_flag_isolated_large_expense_of_the_month(client: TestClient, db_session: Session):
    account = Account(name="Checking", type="courant", currency="EUR", active=True)
    db_session.add(account)
    db_session.commit()
    for date, merchant, amount in ((datetime(2026, 5, 31), "Rent", 1000.0), (datetime(2026, 6, 15, 9), "Luxury", 2000.0)):
        db_session.add(Transaction(account_id=account.id, date=date, month_label=month_label_from_date(date),
                                   type="Sortie", merchant=merchant, amount=amount, original_amount=amount,
                                   currency="EUR", running_balance=0))
    db_session.commit()

    response = client.get("/analytics/insights", params={"year": 2026, "month": 6})

    assert response.status_code == 200
    body = response.json()
    cash_flow = next(m for m in body["health_score"]["metrics"] if m["name"] == "Flux de Trésorerie")
    assert cash_flow["value"] == -2000.0  # dépenses du mois, sans revenu
    assert [(i["type"], i["value"]) for i in body["insights"]] == [("anomaly", 2000.0)]
