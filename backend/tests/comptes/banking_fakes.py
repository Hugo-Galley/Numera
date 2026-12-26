"""Faux Enable Banking pour les tests de service et de route (httpx.MockTransport, état en mémoire).

La fixture `fake_bank` (tests/conftest.py) l'installe à la place du réseau et configure l'application."""
import asyncio
import functools
import json
from datetime import date, timedelta

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.models.account import Account
from app.services.comptes.banking import sessions as session_service
from tests.clock import FROZEN_NOW

RSA_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
PEM = RSA_KEY.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
APP_ID = "app-0001"
PUBLIC_URL = "https://numera.test"
IBAN_1 = "FR7630004000031234567890143"
IBAN_2 = "FR7610107001011234567890129"


def sync(coroutine_function):
    """Exécute un test asynchrone (pas de plugin asyncio dans la suite)."""
    @functools.wraps(coroutine_function)
    def wrapper(*args, **kwargs):
        return asyncio.run(coroutine_function(*args, **kwargs))
    return wrapper


def tx_row(ref, day, amount, indicator="DBIT", name="Carrefour", currency="EUR", remittance=None):
    party = {"creditor": {"name": name}} if indicator == "DBIT" else {"debtor": {"name": name}}
    return {"entry_reference": ref, "transaction_amount": {"amount": f"{amount:.2f}", "currency": currency},
            "credit_debit_indicator": indicator, "status": "BOOK", "booking_date": day.isoformat(),
            "value_date": day.isoformat(), "remittance_information": remittance or [], **party}


class FakeEnableBanking:
    """Banque Démo : deux comptes ; `errors[(méthode, chemin)] = (statut, code)` simule un refus."""

    def __init__(self):
        self.aspsps = [{"name": "Banque Démo", "country": "FR", "logo": "https://logo.test/demo.png",
                        "maximum_consent_validity": 90 * 86400, "psu_types": ["personal"], "beta": False}]
        self.accounts = [
            {"uid": "uid-1", "account_id": {"iban": IBAN_1}, "identification_hash": "hash-1", "name": "Compte courant",
             "currency": "EUR", "cash_account_type": "CACC", "product": "Compte"},
            {"uid": "uid-2", "account_id": {"iban": IBAN_2}, "identification_hash": "hash-2", "name": "Livret A",
             "currency": "EUR", "cash_account_type": "SVGS", "product": "Livret"},
        ]
        self.valid_until = (FROZEN_NOW + timedelta(days=90)).strftime("%Y-%m-%dT%H:%M:%S.000000+00:00")
        self.transactions: dict[str, list[dict]] = {"uid-1": [], "uid-2": []}
        self.balances: dict[str, list[dict]] = {}
        self.errors: dict[tuple[str, str], tuple[int, str]] = {}
        self.requests: list[httpx.Request] = []
        self.deleted: list[str] = []
        self.sessions_created = 0
        self.refuse_partial_psu = False  # banque qui exige d'autres en-têtes PSU que l'adresse et le navigateur
        self.oldest: date | None = None  # historique le plus ancien que la banque accepte de rendre

    def set_balance(self, uid, amount, balance_type="CLBD"):
        self.balances[uid] = [{"balance_type": balance_type,
                               "balance_amount": {"amount": f"{amount:.2f}", "currency": "EUR"}}]

    def calls(self, method, path):
        return [r for r in self.requests if r.method == method and r.url.path == path]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        token = request.headers["Authorization"].removeprefix("Bearer ")
        jwt.decode(token, RSA_KEY.public_key(), algorithms=["RS256"], audience="api.enablebanking.com")
        key = (request.method, request.url.path)
        if key in self.errors:
            status, code = self.errors[key]
            return httpx.Response(status, json={"message": code, "code": status, "error": code})
        path = request.url.path
        if key == ("GET", "/aspsps"):
            return httpx.Response(200, json={"aspsps": self.aspsps})
        if key == ("POST", "/auth"):
            state = json.loads(request.content)["state"]
            return httpx.Response(200, json={"url": f"https://bank.test/consent?state={state}",
                                             "authorization_id": "auth-1"})
        if key == ("POST", "/sessions"):
            self.sessions_created += 1
            return httpx.Response(200, json={
                "session_id": f"sess-{self.sessions_created}", "accounts": self.accounts,
                "aspsp": {"name": "Banque Démo", "country": "FR"}, "access": {"valid_until": self.valid_until}})
        if request.method == "DELETE" and path.startswith("/sessions/"):
            self.deleted.append(path.rsplit("/", 1)[-1])
            return httpx.Response(200, json={"message": "OK"})
        return self._accounts_route(request)

    def _accounts_route(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if self.refuse_partial_psu and "psu-ip-address" in request.headers:
            return httpx.Response(422, json={"error": "PSU_HEADER_NOT_PROVIDED", "code": 422})
        uid = path.split("/")[2] if path.startswith("/accounts/") else ""
        if path.endswith("/balances"):
            return httpx.Response(200, json={"balances": self.balances.get(uid, [])})
        if path.endswith("/transactions"):
            since = request.url.params["date_from"]
            longest = request.url.params.get("strategy") == "longest"
            if self.oldest and since < self.oldest.isoformat() and not longest:
                return httpx.Response(422, json={"error": "WRONG_TRANSACTIONS_PERIOD", "code": 422})
            rows = [r for r in self.transactions.get(uid, []) if r["booking_date"] >= since]
            return httpx.Response(200, json={"transactions": rows, "continuation_key": None})
        return httpx.Response(404, json={"error": "NOT_FOUND"})


def make_account(db, name="BRED", type_="courant", currency="EUR"):
    account = Account(name=name, type=type_, currency=currency, active=True)
    db.add(account)
    db.commit()
    return account


async def connected_session(db, fake):
    """Session active (consentement donné) : renvoie le `BankSessionRead`."""
    await session_service.authorize(db, "Banque Démo", "FR")
    state = json.loads(fake.calls("POST", "/auth")[-1].content)["state"]
    return await session_service.complete_session(db, "code-1", state)
