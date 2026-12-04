"""Émetteur hors ligne de l'instance de démo : compositions figées livrées avec l'application.

La démo bloque l'actualisation des ETF (aucun appel réseau à la demande d'un visiteur) ; sans ce fournisseur,
ses fonds n'auraient aucune composition. Instantané des émetteurs réels (iShares, Amundi), régénérable
en relisant ces fonds chez leurs émetteurs. Seul écart assumé : PAEEM (indice ESG Transition) y est rattaché
au MSCI Emerging Markets pour être décomposé.

Rien à attendre (fichier local) : chaque méthode renvoie un awaitable déjà résolu pour respecter `Provider`."""
import asyncio
import gzip
import json
from collections.abc import Awaitable
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.integrations.etf_providers.base import Composition, Constituent, ProviderFund

SNAPSHOT_FILE = Path(__file__).resolve().parent.parent.parent / "assets" / "demo_etf_compositions.json.gz"


@lru_cache(maxsize=1)
def _snapshot() -> dict[str, Any]:
    with gzip.open(SNAPSHOT_FILE, "rt", encoding="utf-8") as f:
        data: dict[str, Any] = json.load(f)
        return data


class DemoSnapshot:
    name = "demo"

    def lookup(self, isin: str) -> Awaitable[ProviderFund | None]:
        fund = _snapshot()["funds"].get(isin)
        return asyncio.sleep(0, ProviderFund(**fund) if fund else None)

    def find_isin_by_ticker(self, symbol: str) -> Awaitable[str | None]:  # noqa: ARG002 (signature de Provider)
        return asyncio.sleep(0, None)

    def fetch(self, fund: ProviderFund) -> Awaitable[Composition]:
        return asyncio.sleep(0, _composition(fund.isin))


def _composition(isin: str) -> Composition:
    snapshot = _snapshot()
    composition = snapshot["compositions"].get(isin, {"as_of": None, "lines": []})
    fields = snapshot["fields"]
    lines = [Constituent(**dict(zip(fields, row, strict=True))) for row in composition["lines"]]
    as_of = date.fromisoformat(composition["as_of"]) if composition["as_of"] else None
    return Composition(as_of=as_of, lines=lines)
