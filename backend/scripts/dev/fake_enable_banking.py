"""Faux Enable Banking pour développer la connexion bancaire sans compte Enable Banking (`make fake-banking`).

Sert la même API que `api.enablebanking.com` (banques, consentement, sessions, soldes, transactions paginées) avec
des données fictives, et vérifie le JWT RS256 de chaque requête avec la clé publique d'une paire de développement.
La clé privée est créée au premier lancement dans `fake_enable_banking_key.pem` (ignorée par git) : la coller dans
Numera (Paramètres → Banques), avec n'importe quel identifiant d'application. Numera doit viser ce serveur :
`ENABLE_BANKING_API_URL=http://localhost:8099` (procédure : docs/BANKING.md).

Pour simuler une panne : `FAKE_ENABLE_BANKING_ERROR=EXPIRED_SESSION` (ou ASPSP_RATE_LIMIT_EXCEEDED, ASPSP_ERROR…)
fait échouer les lectures de soldes et de transactions.
"""
import os
import secrets
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

KEY_PATH = Path(__file__).with_name("fake_enable_banking_key.pem")
PORT = 8099
PAGE_SIZE = 10
CONSENT_DAYS = 180
ERROR_STATUS = {"EXPIRED_SESSION": 401, "REVOKED_SESSION": 401, "CLOSED_SESSION": 401,
                "ASPSP_RATE_LIMIT_EXCEEDED": 429, "ASPSP_ERROR": 502, "ASPSP_TIMEOUT": 504}

BANKS: list[dict[str, Any]] = [
    {"name": "Banque Démo", "country": "FR", "logo": "https://enablebanking.com/brands/FR/Demo.png",
     "maximum_consent_validity": CONSENT_DAYS * 86400, "psu_types": ["personal"], "beta": False},
    {"name": "Crédit Fictif", "country": "FR", "logo": None,
     "maximum_consent_validity": 90 * 86400, "psu_types": ["personal"], "beta": False},
    {"name": "Néobanque Test", "country": "FR", "logo": None,
     "maximum_consent_validity": CONSENT_DAYS * 86400, "psu_types": ["personal", "business"], "beta": True},
]
ACCOUNTS = [
    {"uid": "fake-courant", "account_id": {"iban": "FR7630004000031234567890143"}, "identification_hash": "fake-h1",
     "name": "Compte chèques", "currency": "EUR", "cash_account_type": "CACC", "product": "Compte courant"},
    {"uid": "fake-livret", "account_id": {"iban": "FR7610107001011234567890129"}, "identification_hash": "fake-h2",
     "name": "Livret A", "currency": "EUR", "cash_account_type": "SVGS", "product": "Livret A"},
]
OPENING_BALANCE = {"fake-courant": 1250.0, "fake-livret": 8000.0}
# (jours avant aujourd'hui, montant signé, contrepartie, libellé) : ~30 lignes sur 90 jours, cohérentes avec le solde
_COURANT = [(d, -amount, name, label) for d, amount, name, label in [
    (3, 54.20, "Carrefour", "CB CARREFOUR MARKET"), (5, 12.90, "Netflix", "PRLV NETFLIX"),
    (8, 35.00, "SNCF", "CB SNCF CONNECT"), (11, 72.45, "Leclerc", "CB E.LECLERC"),
    (15, 9.99, "Spotify", "PRLV SPOTIFY"), (18, 41.10, "Total Energies", "CB TOTAL ACCESS"),
    (22, 650.00, "Agence Immo", "PRLV LOYER"), (26, 23.50, "Boulangerie", "CB BOULANGERIE DU COIN"),
    (31, 88.30, "Fnac", "CB FNAC"), (36, 54.00, "EDF", "PRLV EDF"), (41, 61.75, "Monoprix", "CB MONOPRIX"),
    (47, 15.00, "Free", "PRLV FREE MOBILE"), (52, 650.00, "Agence Immo", "PRLV LOYER"),
    (58, 33.20, "Pharmacie", "CB PHARMACIE"), (63, 47.80, "Carrefour", "CB CARREFOUR MARKET"),
    (70, 120.00, "Decathlon", "CB DECATHLON"), (77, 650.00, "Agence Immo", "PRLV LOYER"),
    (84, 26.40, "Uber", "CB UBER"),
]] + [(4, 2100.0, "Employeur SA", "VIR SALAIRE"), (34, 2100.0, "Employeur SA", "VIR SALAIRE"),
      (64, 2100.0, "Employeur SA", "VIR SALAIRE"), (20, 45.0, "Remboursement", "VIR AMELI")]
_LIVRET = [(10, 200.0, "Moi", "VIR EPARGNE"), (40, 200.0, "Moi", "VIR EPARGNE"), (70, 200.0, "Moi", "VIR EPARGNE"),
           (55, -300.0, "Moi", "VIR VERS COMPTE CHEQUES"), (1, 12.5, "Banque Démo", "INTERETS")]


@dataclass
class FakeState:
    public_key: rsa.RSAPublicKey
    today: date
    codes: dict[str, dict[str, Any]] = field(default_factory=dict)  # code → banque choisie
    sessions: dict[str, dict[str, Any]] = field(default_factory=dict)  # session_id → statut
    error: str = ""


def _transactions(uid: str, today: date) -> list[dict[str, Any]]:
    rows = _COURANT if uid == "fake-courant" else _LIVRET
    out = []
    for days, amount, name, label in sorted(rows, key=lambda r: -r[0]):
        day = (today - timedelta(days=days)).isoformat()
        credit = amount > 0
        out.append({"entry_reference": f"{uid}-{days}-{abs(amount):.2f}",
                    "transaction_amount": {"amount": f"{abs(amount):.2f}", "currency": "EUR"},
                    "credit_debit_indicator": "CRDT" if credit else "DBIT", "status": "BOOK",
                    "booking_date": day, "value_date": day, "transaction_date": day,
                    "remittance_information": [label], ("debtor" if credit else "creditor"): {"name": name},
                    "bank_transaction_code": {"description": "Virement" if "VIR" in label else "Carte"}})
    return out


def _balance(uid: str) -> float:
    rows = _COURANT if uid == "fake-courant" else _LIVRET
    return round(OPENING_BALANCE[uid] + sum(amount for _, amount, _, _ in rows), 2)


def _check_jwt(fake: FakeState, authorization: str | None) -> None:
    token = (authorization or "").removeprefix("Bearer ").strip()
    try:
        if not jwt.get_unverified_header(token).get("kid"):
            raise jwt.InvalidTokenError("kid manquant")
        jwt.decode(token, fake.public_key, algorithms=["RS256"], audience="api.enablebanking.com",
                   issuer="enablebanking.com")
    except jwt.InvalidTokenError as exc:
        raise HTTPException(401, detail={"error": "UNAUTHORIZED", "message": str(exc)}) from exc


def _fail_if_asked(fake: FakeState) -> JSONResponse | None:
    if not fake.error:
        return None
    return JSONResponse({"message": fake.error, "code": ERROR_STATUS.get(fake.error, 400), "error": fake.error},
                        status_code=ERROR_STATUS.get(fake.error, 400))


def _account(uid: str) -> dict[str, Any]:
    if uid not in OPENING_BALANCE:
        raise HTTPException(404, detail={"error": "ACCOUNT_DOES_NOT_EXIST"})
    return next(a for a in ACCOUNTS if a["uid"] == uid)


def _add_consent_routes(app: FastAPI, fake: FakeState) -> None:
    @app.post("/auth")
    async def start_auth(request: Request, authorization: str | None = Header(None)) -> dict[str, str]:
        _check_jwt(fake, authorization)
        body = await request.json()
        code = secrets.token_urlsafe(16)
        fake.codes[code] = {"aspsp": body["aspsp"], "valid_until": body["access"]["valid_until"]}
        query = urlencode({"redirect_url": body["redirect_url"], "state": body["state"], "code": code})
        return {"url": f"{request.base_url}consent?{query}", "authorization_id": secrets.token_hex(8)}

    @app.get("/consent")
    def consent(redirect_url: str, state: str = "", code: str = "", deny: bool = False) -> RedirectResponse:
        """Page de la banque : consentement accordé d'office (`deny=true` : refusé)."""
        if deny:
            target = {"error": "access_denied", "error_description": "Refusé sur le faux serveur", "state": state}
        else:
            target = {"code": code, "state": state}
        return RedirectResponse(f"{redirect_url}?{urlencode(target)}", status_code=302)

    @app.post("/sessions")
    async def create_session(request: Request, authorization: str | None = Header(None)) -> dict[str, Any]:
        _check_jwt(fake, authorization)
        grant = fake.codes.pop((await request.json()).get("code", ""), None)
        if grant is None:
            raise HTTPException(400, detail={"error": "WRONG_AUTHORIZATION_CODE"})
        session_id = secrets.token_hex(8)
        fake.sessions[session_id] = {"status": "AUTHORIZED", "valid_until": grant["valid_until"]}
        return {"session_id": session_id, "accounts": ACCOUNTS, "aspsp": grant["aspsp"],
                "access": {"valid_until": grant["valid_until"]}, "psu_type": "personal"}

    @app.get("/sessions/{session_id}")
    def get_session(session_id: str, authorization: str | None = Header(None)) -> dict[str, Any]:
        _check_jwt(fake, authorization)
        if session_id not in fake.sessions:
            raise HTTPException(404, detail={"error": "SESSION_DOES_NOT_EXIST"})
        return {**fake.sessions[session_id], "accounts": [a["uid"] for a in ACCOUNTS]}

    @app.delete("/sessions/{session_id}")
    def delete_session(session_id: str, authorization: str | None = Header(None)) -> dict[str, str]:
        _check_jwt(fake, authorization)
        fake.sessions.pop(session_id, None)
        return {"message": "OK"}


def _add_account_routes(app: FastAPI, fake: FakeState) -> None:
    @app.get("/aspsps")
    def aspsps(country: str = "FR", authorization: str | None = Header(None)) -> dict[str, Any]:
        _check_jwt(fake, authorization)
        return {"aspsps": [b for b in BANKS if b["country"] == country]}

    @app.get("/accounts/{uid}/balances", response_model=None)
    def balances(uid: str, authorization: str | None = Header(None)) -> dict[str, Any] | JSONResponse:
        _check_jwt(fake, authorization)
        _account(uid)
        failure = _fail_if_asked(fake)
        if failure is not None:
            return failure
        amount = {"amount": f"{_balance(uid):.2f}", "currency": "EUR"}
        return {"balances": [{"name": "Solde", "balance_amount": amount, "balance_type": "CLBD",
                              "reference_date": fake.today.isoformat()},
                             {"name": "Disponible", "balance_amount": amount, "balance_type": "ITAV"}]}

    @app.get("/accounts/{uid}/transactions", response_model=None)
    def transactions(uid: str, date_from: str | None = None, continuation_key: str | None = None,
                     authorization: str | None = Header(None)) -> dict[str, Any] | JSONResponse:
        _check_jwt(fake, authorization)
        _account(uid)
        failure = _fail_if_asked(fake)
        if failure is not None:
            return failure
        rows = [r for r in _transactions(uid, fake.today) if not date_from or r["booking_date"] >= date_from]
        start = int(continuation_key or 0)
        page = rows[start:start + PAGE_SIZE]
        following = start + PAGE_SIZE
        return {"transactions": page, "continuation_key": str(following) if following < len(rows) else None}


def create_app(public_key: rsa.RSAPublicKey, today: date | None = None, error: str = "") -> FastAPI:
    fake = FakeState(public_key, today or datetime.now(UTC).date(), error=error)
    app = FastAPI(title="Faux Enable Banking")
    _add_consent_routes(app, fake)
    _add_account_routes(app, fake)
    return app


def load_or_create_key(path: Path = KEY_PATH) -> rsa.RSAPrivateKey:
    if path.exists():
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
        if isinstance(key, rsa.RSAPrivateKey):
            return key
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    path.chmod(0o600)
    return key


def main() -> None:
    import uvicorn

    key = load_or_create_key()
    print(f"Faux Enable Banking sur http://localhost:{PORT} ; clé privée à coller dans Numera : {KEY_PATH}")
    app = create_app(key.public_key(), error=os.environ.get("FAKE_ENABLE_BANKING_ERROR", ""))
    uvicorn.run(app, host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
