"""Chiffres fiscaux lus chez les sources officielles, appliqués aux règles de l'année. Calcul pur, aucun appel réseau.

Deux sources : les fiches de Service-Public (plafonds, taux des livrets, prélèvements sociaux) et OpenFisca, le modèle
socio-fiscal publié par l'État (plafond de la Sécurité sociale, part d'impôt du PFU). Règle de prudence : un chiffre
absent, contradictoire ou invraisemblable est ignoré ; l'ancien reste, jamais une valeur devinée.
"""
import html
import re
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from typing import Any, NamedTuple

from app.domain.tax_rules import TaxRules

SHEET_URL = "https://www.service-public.gouv.fr/particuliers/vosdroits/{sheet}"
OPENFISCA_URL = "https://api.fr.openfisca.org/latest/parameter/{parameter}"
# Première année où dividendes et plus-values suivent le même taux (LFSS 2026, art. 12)
SINGLE_LEVY_RATE_FROM = 2026
PASS_MULTIPLE = 8  # le plafond PER est assis sur 8 PASS au plus

_NUMBER = r"(\d[\d ]*(?:,\d+)?)"
_EURO = _NUMBER + r" ?€"
_PERCENT = _NUMBER + r" ?%"


class Figure(NamedTuple):
    """Un chiffre officiel : montant en euros ou taux en fraction, et l'adresse où le vérifier."""

    value: float
    source: str
    url: str
    published: str | None


@dataclass(frozen=True)
class Spec:
    """Phrase qui porte un chiffre dans une fiche ; `{year}` y est remplacé par l'année lue."""

    key: str
    pattern: str
    percent: bool = False
    low: float = 0.0
    high: float = 0.0  # bornes d'un taux ; un montant est comparé à la valeur connue


SHEETS: dict[str, tuple[Spec, ...]] = {
    "F2365": (
        Spec("livret_a_ceiling", r"inscrit sur le livret A est de " + _EURO),
        Spec("livret_a_rate", r"taux d['’]intérêt annuel du livret A est de " + _PERCENT, True, 0.001, 0.15),
    ),
    "F2368": (
        Spec("ldds_ceiling", r"plafond du LDDS est de " + _EURO),
        Spec("ldds_rate", r"taux d['’]intérêt annuel est de " + _PERCENT, True, 0.001, 0.15),
    ),
    "F2367": (
        Spec("lep_ceiling", r"versements sur le LEP est fixé à " + _EURO),
        Spec("lep_rate", r"taux d['’]intérêt du LEP est de " + _PERCENT, True, 0.001, 0.15),
    ),
    "F2904": (Spec("livret_jeune_ceiling", r"versements sur le livret jeune est fixé à " + _EURO),),
    "F2385": (Spec("pea_ceiling", r"versements sur le PEA bancaire est de " + _EURO),),
    "F22414": (
        Spec("av_allowance_single", _EURO + r" pour un célibataire"),
        Spec("av_allowance_couple", _EURO + r" pour un couple"),
    ),
    "F2142": (Spec("pee_voluntary_rate", r"au maximum " + _PERCENT + r" de sa rémunération annuelle brute", True, 0.1, 0.5),),
    "F2329": (
        # Premier total du bloc de l'année : le cas général (l'assurance-vie, à part, vient ensuite)
        Spec("social_levies_rate", r"Revenus de placements .*?Revenus de {year} (?:(?!Revenus de 20).)*?TOTAL " + _PERCENT, True, 0.1, 0.35),
    ),
}

# Paramètres OpenFisca lus, par nom court
OPENFISCA_PARAMETERS: dict[str, str] = {
    "pass": "prelevements_sociaux.pss.plafond_securite_sociale_annuel",
    "income_tax_flat_rate": (
        "taxation_capital.prelevement_forfaitaire.partir_2018."
        "taux_prelevement_forfaitaire_rev_capital_eligibles_pfu_interets_dividendes_etc"
    ),
}


def _plain_text(markup: str) -> str:
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", markup)).split())
    return re.sub(r"([€%]) \.", r"\1.", text)


def _plausible(spec: Spec, value: float, known: float | None) -> bool:
    if spec.percent:
        return spec.low <= value <= spec.high
    return known is not None and known / 2 <= value <= known * 2


def sheet_figures(sheet: str, markup: str, rules: TaxRules) -> dict[str, Figure]:
    """Chiffres d'une fiche Service-Public pour l'année des règles ; une phrase introuvable ou douteuse est omise."""
    text = _plain_text(markup)
    published = re.search(r"modified (\d{4}-\d{2}-\d{2})", text)
    found: dict[str, Figure] = {}
    for spec in SHEETS[sheet]:
        pattern = spec.pattern.replace("{year}", str(rules.year))
        read = [float(raw.replace(" ", "").replace(",", ".")) for raw in re.findall(pattern, text)]
        # Écarté avant de comparer : la même tournure peut porter un autre seuil (« 50 000 € pour un couple »)
        values = {value for value in ((round(v / 100, 6) if spec.percent else v) for v in read) if _plausible(spec, value, getattr(rules, spec.key, None))}
        if len(values) == 1:
            url = SHEET_URL.format(sheet=sheet)
            found[spec.key] = Figure(values.pop(), "service_public", url, published.group(1) if published else None)
    return found


def openfisca_figures(parameters: Mapping[str, Mapping[str, Any]], year: int) -> dict[str, Figure]:
    """Plafonds du PER (PASS de N-1) et part d'impôt du PFU ; `parameters` : nom court -> {date d'effet: valeur}."""
    found: dict[str, Figure] = {}

    def add(key: str, parameter: str, value: float, effective: str) -> None:
        url = OPENFISCA_URL.format(parameter=OPENFISCA_PARAMETERS[parameter].replace(".", "/"))
        found[key] = Figure(value, "openfisca", url, effective)

    effective = f"{year - 1}-01-01"
    ceiling = parameters.get("pass", {}).get(effective)
    if isinstance(ceiling, int | float) and 40_000 <= ceiling <= 100_000:
        add("per_floor", "pass", float(round(ceiling * 0.10)), effective)
        add("per_ceiling", "pass", float(round(ceiling * 0.10 * PASS_MULTIPLE)), effective)
    rates = {day: rate for day, rate in parameters.get("income_tax_flat_rate", {}).items() if day <= f"{year}-01-01"}
    if rates:
        latest = max(rates)
        rate = rates[latest]
        if isinstance(rate, int | float) and 0.05 <= rate <= 0.35:
            add("income_tax_flat_rate", "income_tax_flat_rate", float(rate), latest)
    return found


def apply_figures(rules: TaxRules, values: Mapping[str, float]) -> TaxRules:
    """Règles de l'année où les chiffres lus remplacent les valeurs intégrées ; le PFU en découle."""
    known = {field.name for field in fields(rules)}
    changes: dict[str, Any] = {key: value for key, value in values.items() if key in known}
    updated = replace(rules, **changes)
    levies = values.get("social_levies_rate")
    if levies is None or rules.year < SINGLE_LEVY_RATE_FROM:
        return updated
    flat_tax = round(updated.income_tax_flat_rate + levies, 6)
    return replace(updated, pfu_rate_dividends=flat_tax, pfu_rate_gains=flat_tax)
