"""Types de champs partagés : bornes sur les montants et les dates (audit R1), refus d'un `null` explicite."""
from datetime import date, datetime
from typing import Annotated, Any

from pydantic import AfterValidator, Field, field_validator

from app.core.i18n import tr
from app.core.time import to_naive_utc

MAX_AMOUNT = 1e12
MIN_DATE = datetime(1900, 1, 1)
MAX_DATE = datetime(2200, 1, 1)

# Montant strictement positif, fini et borné (Infinity/NaN/1e308 refusés).
Amount = Annotated[float, Field(gt=0, lt=MAX_AMOUNT, allow_inf_nan=False)]
# Montant pouvant valoir 0 (ex. Solde Initial à 0).
AmountOrZero = Annotated[float, Field(ge=0, lt=MAX_AMOUNT, allow_inf_nan=False)]
# Quantité de titres / prix unitaire.
Quantity = Annotated[float, Field(ge=0, lt=MAX_AMOUNT, allow_inf_nan=False)]


def _check_date_range(value: datetime) -> datetime:
    naive = to_naive_utc(value) if value.tzinfo else value
    if not (MIN_DATE <= naive < MAX_DATE):
        raise ValueError(tr("validation.date_range"))
    return value


# Date saisie : bornée, et un fuseau éventuel est converti en UTC naïf (jamais tronqué : 23:30−05:00 change de mois)
BoundedDatetime = Annotated[datetime, AfterValidator(_check_date_range), AfterValidator(to_naive_utc)]

BoundedNaiveUTCDatetime = BoundedDatetime


def _check_day_range(value: date) -> date:
    if not (MIN_DATE.date() <= value < MAX_DATE.date()):
        raise ValueError(tr("validation.date_range"))
    return value


# Jour saisi (sans heure) : mêmes bornes que `BoundedDatetime`
BoundedDate = Annotated[date, AfterValidator(_check_day_range)]

# Identifiant reçu en paramètre : au-delà, SQLite ne sait pas le lire (entier signé sur 64 bits)
MAX_ID = 2**63 - 1


def _refuse_null(value: Any) -> Any:
    if value is None:
        raise ValueError(tr("validation.null_not_allowed"))
    return value


def not_null(*fields: str) -> Any:
    """Validateur d'un schéma `Update` : un champ absent n'est pas modifié, un `null` explicite sur une colonne
    obligatoire est refusé (422). Usage : `_required = not_null("date", "type")`."""
    return field_validator(*fields, mode="before")(_refuse_null)
