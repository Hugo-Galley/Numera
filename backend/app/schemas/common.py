"""Réponses élémentaires partagées par plusieurs routes d'écriture."""
from pydantic import BaseModel

# Description du champ `base_currency` des analytics
VIEW_CURRENCY = "Devise de tous les montants de la réponse : euros en vue globale, devise du compte avec `account_id`"


class StatusResponse(BaseModel):
    status: str  # « success » ou « ok » selon la route


class OkResponse(BaseModel):
    ok: bool


class HealthStatus(BaseModel):
    status: str
    demo: bool  # public : la page de connexion affiche alors les identifiants de démonstration
    version: str | None = None  # version déployée, donnée par la démo seulement (null ailleurs)
