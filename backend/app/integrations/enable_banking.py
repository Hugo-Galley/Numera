"""Client de l'API Enable Banking (agrégateur DSP2) : banques, consentement, sessions, soldes et transactions.

Authentification : un JWT RS256 par requête, signé par la clé privée de l'application (en-tête `kid` = identifiant
de l'application). Seul appel sortant de ce module : `api.enablebanking.com`, ou `ENABLE_BANKING_API_URL` (faux
serveur local en développement). Une lecture sans en-têtes `Psu-*` compte comme « en arrière-plan » chez la banque
(quota de ≈ 4 par jour) : la synchro lancée par l'utilisateur transmet son adresse et son navigateur.
"""
import asyncio
import time
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime
from types import TracebackType
from typing import Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.core.config import settings

HTTP_TIMEOUT_S = 30.0
JWT_TTL_S = 3600
MAX_ATTEMPTS = 3
AUDIENCE = "api.enablebanking.com"
ISSUER = "enablebanking.com"
UNREACHABLE = "UNREACHABLE"
REDIRECT_REFUSED = "REDIRECT_URI_NOT_ALLOWED"
PERIOD_REFUSED = "WRONG_TRANSACTIONS_PERIOD"
PSU_HEADER_CODES = ("PSU_HEADER_NOT_PROVIDED", "PSU_HEADER_INVALID")
# Jeton de l'application refusé (« Wrong signature ») : l'API répond 401 sans champ `error`
CREDENTIAL_CODES = ("HTTP_401", "HTTP_403", "AUTHORIZATION_NOT_PROVIDED")

Sleep = Callable[[float], Awaitable[None]]


class EnableBankingError(Exception):
    """Refus ou panne d'Enable Banking : `code` reprend son champ `error` (EXPIRED_SESSION…), `status` le code HTTP."""

    def __init__(self, code: str, status: int, message: str = "") -> None:
        super().__init__(f"{code} ({status}) {message}".strip())
        self.code, self.status, self.message = code, status, message

    @property
    def credentials_refused(self) -> bool:
        """L'identifiant d'application et la clé privée ne vont pas ensemble (rien à voir avec la banque)."""
        return self.code in CREDENTIAL_CODES


def _rsa_key(private_key: str) -> rsa.RSAPrivateKey:
    text = private_key.strip().replace("\\n", "\n")
    try:
        key = serialization.load_pem_private_key(text.encode(), password=None)
    except (ValueError, TypeError) as exc:
        raise ValueError("clé privée illisible") from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError("clé RSA attendue")
    return key


def validate_private_key(private_key: str) -> None:
    """`ValueError` si la clé n'est pas une clé privée RSA au format PEM."""
    _rsa_key(private_key)


def build_jwt(app_id: str, private_key: str, now: int | None = None) -> str:
    issued = int(time.time()) if now is None else now
    claims = {"iss": ISSUER, "aud": AUDIENCE, "iat": issued, "exp": issued + JWT_TTL_S}
    return jwt.encode(claims, _rsa_key(private_key), algorithm="RS256", headers={"kid": app_id})


def _error(response: httpx.Response) -> EnableBankingError:
    try:
        body: Any = response.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    code = body.get("error") or (body.get("code") if isinstance(body.get("code"), str) else None)
    return EnableBankingError(str(code or f"HTTP_{response.status_code}"), response.status_code,
                              str(body.get("message") or ""))


def _psu_headers(psu: dict[str, str] | None) -> dict[str, str]:
    if not psu:
        return {}
    headers = {"Psu-Ip-Address": psu.get("ip", ""), "Psu-User-Agent": psu.get("user_agent", "")}
    return {name: value for name, value in headers.items() if value}


def _rfc3339(moment: datetime) -> str:
    aware = moment if moment.tzinfo else moment.replace(tzinfo=UTC)
    return aware.astimezone(UTC).isoformat(timespec="seconds")


class EnableBankingClient:
    """À utiliser dans un `async with` : une connexion HTTP pour toute la synchro d'un compte."""

    def __init__(self, app_id: str, private_key: str, base_url: str | None = None,
                 transport: httpx.AsyncBaseTransport | None = None, sleep: Sleep = asyncio.sleep) -> None:
        validate_private_key(private_key)
        self.app_id, self._private_key = app_id, private_key
        self.base_url = (base_url or settings.ENABLE_BANKING_API_URL).rstrip("/")
        self._http = httpx.AsyncClient(timeout=HTTP_TIMEOUT_S, transport=transport)
        self._sleep = sleep

    async def __aenter__(self) -> "EnableBankingClient":
        await self._http.__aenter__()
        return self

    async def __aexit__(self, exc_type: type[BaseException] | None, exc: BaseException | None,
                        tb: TracebackType | None) -> None:
        await self._http.__aexit__(exc_type, exc, tb)

    async def _request(self, method: str, path: str, *, params: dict[str, str] | None = None,
                       body: dict[str, Any] | None = None, psu: dict[str, str] | None = None) -> Any:
        """Réessaie sur coupure réseau et erreur 5xx ; un refus (4xx, dont 429 : quota du jour) est levé tout de suite."""
        for attempt in range(1, MAX_ATTEMPTS + 1):
            headers = {"Authorization": f"Bearer {build_jwt(self.app_id, self._private_key)}", **_psu_headers(psu)}
            try:
                response = await self._http.request(method, f"{self.base_url}{path}", params=params, json=body,
                                                    headers=headers)
            except httpx.TransportError as exc:
                if attempt == MAX_ATTEMPTS:
                    raise EnableBankingError(UNREACHABLE, 0, type(exc).__name__) from exc
                await self._sleep(float(2 ** attempt))
                continue
            if response.status_code >= 500 and attempt < MAX_ATTEMPTS:
                await self._sleep(float(2 ** attempt))
                continue
            if response.status_code >= 400:
                raise _error(response)
            return response.json() if response.content else {}
        raise AssertionError("inaccessible")  # la dernière tentative lève ou renvoie

    async def _read_account(self, path: str, params: dict[str, str] | None, psu: dict[str, str] | None) -> Any:
        """Une banque exige tous ses en-têtes PSU ou aucun : si les nôtres ne lui suffisent pas, relit sans."""
        try:
            return await self._request("GET", path, params=params, psu=psu)
        except EnableBankingError as exc:
            if not psu or exc.code not in PSU_HEADER_CODES:
                raise
            return await self._request("GET", path, params=params)

    async def aspsps(self, country: str) -> list[dict[str, Any]]:
        data = await self._request("GET", "/aspsps", params={"country": country, "psu_type": "personal",
                                                              "service": "AIS"})
        return list(data.get("aspsps") or [])

    async def start_auth(self, aspsp_name: str, country: str, valid_until: datetime, state: str,
                         redirect_url: str) -> dict[str, Any]:
        body = {"access": {"valid_until": _rfc3339(valid_until)}, "aspsp": {"name": aspsp_name, "country": country},
                "state": state, "redirect_url": redirect_url, "psu_type": "personal", "language": "fr"}
        data: dict[str, Any] = await self._request("POST", "/auth", body=body)
        return data

    async def create_session(self, code: str) -> dict[str, Any]:
        data: dict[str, Any] = await self._request("POST", "/sessions", body={"code": code})
        return data

    async def get_session(self, session_id: str) -> dict[str, Any]:
        data: dict[str, Any] = await self._request("GET", f"/sessions/{session_id}")
        return data

    async def delete_session(self, session_id: str) -> None:
        await self._request("DELETE", f"/sessions/{session_id}")

    async def balances(self, account_uid: str, psu: dict[str, str] | None = None) -> list[dict[str, Any]]:
        data = await self._read_account(f"/accounts/{account_uid}/balances", None, psu)
        return list(data.get("balances") or [])

    async def transactions(self, account_uid: str, date_from: date,
                           psu: dict[str, str] | None = None) -> list[dict[str, Any]]:
        """Toutes les transactions comptabilisées depuis `date_from`, pages vides comprises, jusqu'à la dernière.
        Période trop ancienne pour la banque (compte sans mouvement récent) : tout ce qu'elle peut rendre."""
        params = {"date_from": date_from.isoformat(), "transaction_status": "BOOK"}
        try:
            return await self._all_pages(account_uid, params, psu)
        except EnableBankingError as exc:
            if exc.code != PERIOD_REFUSED:
                raise
            return await self._all_pages(account_uid, {**params, "strategy": "longest"}, psu)

    async def _all_pages(self, account_uid: str, base: dict[str, str],
                         psu: dict[str, str] | None) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        continuation = ""
        while True:
            params = {**base, "continuation_key": continuation} if continuation else base
            data = await self._read_account(f"/accounts/{account_uid}/transactions", params, psu)
            rows.extend(data.get("transactions") or [])
            continuation = str(data.get("continuation_key") or "")
            if not continuation:
                return rows
