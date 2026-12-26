"""Coût des récurrences, classement essentiel / non essentiel et reste à vivre (calcul pur)."""
import re
import unicodedata
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

# Échéances par an, par fréquence de récurrence
PAYMENTS_PER_YEAR = {
    "daily": 365,
    "weekly": 52,
    "monthly": 12,
    "quarterly": 4,
    "yearly": 1,
    "annual": 1,  # ancien libellé
}
# Fréquences dont les mois exclus retirent leur part de l'année (une échéance trimestrielle ou annuelle n'en a pas)
_SPREAD_OVER_MONTHS = ("daily", "weekly", "monthly")


def billed_months(excluded_months: Collection[int]) -> int:
    """Nombre de mois prélevés dans l'année."""
    return 12 - len(set(excluded_months))


def recurring_costs(amount_eur: float, frequency: str, excluded_months: Collection[int] = ()) -> tuple[float, float]:
    """Coût mensuel et annuel en EUR d'une récurrence (montant déjà converti : `domain/currency.py::to_eur`).

    Le coût mensuel est toujours le douzième du coût annuel, qui ne compte pas les mois exclus."""
    annual_cost = float(amount_eur) * PAYMENTS_PER_YEAR.get(frequency, 0)
    if frequency in _SPREAD_OVER_MONTHS:
        annual_cost = annual_cost * billed_months(excluded_months) / 12
    return annual_cost / 12, annual_cost


SAVINGS_CATEGORIES = ("Investissement", "Epargne")


Kind = Literal["subscriptions", "investments", "other"]
KindSource = Literal["auto", "manual"]
KINDS: tuple[Kind, ...] = ("subscriptions", "investments", "other")


def subscription_kind(category_name: str | None, flow_type: str, is_transfer: bool = False) -> Kind:
    """Onglet d'une récurrence : alimentation d'épargne/investissement, autre flux que Sortie, sinon abonnement.

    Un virement interne récurrent (`transfer_to_account_id`, ex. « Virement Livret A ») alimente un autre compte :
    c'est de l'épargne, jamais un abonnement ni une charge.
    """
    if is_transfer or category_name in SAVINGS_CATEGORIES:
        return "investments"
    return "subscriptions" if flow_type == "Sortie" else "other"


def is_coherent_kind(kind: str | None, flow_type: str, is_transfer: bool) -> bool:
    """Un abonnement est une sortie d'argent, jamais un virement entre ses propres comptes."""
    return kind != "subscriptions" or (flow_type == "Sortie" and not is_transfer)


def resolve_kind(chosen: str | None, category_name: str | None, flow_type: str,
                 is_transfer: bool = False) -> tuple[Kind, KindSource]:
    """Type choisi par l'utilisateur s'il existe et reste cohérent, sinon type déduit."""
    if is_coherent_kind(chosen, flow_type, is_transfer):
        for kind in KINDS:
            if chosen == kind:
                return kind, "manual"
    return subscription_kind(category_name, flow_type, is_transfer), "auto"


# Flux qui sortent de la poche de l'utilisateur ; les autres (entrée, intérêts, retrait, vente, dividende) y rentrent
_OUTGOING_FLOW_TYPES = ("Sortie", "versement", "achat")


def flow_direction(flow_type: str) -> Literal["incoming", "outgoing"]:
    return "outgoing" if flow_type in _OUTGOING_FLOW_TYPES else "incoming"


def counted_in_kind_total(kind: str, status: str, counts_in_total: bool, is_recurring_entity: bool,
                          is_chosen_withdrawal: bool = False) -> bool:
    """Une récurrence entre dans le total de son onglet : confirmée, et active (plans d'investissement) ou comptée (le reste).

    `is_chosen_withdrawal` : retrait, vente ou dividende rangé à la main dans les investissements ; ce n'est pas de
    l'argent investi."""
    if not is_recurring_entity:
        return False
    return status == "active" and not is_chosen_withdrawal if kind == "investments" else counts_in_total


# Catégories essentielles par défaut (mots normalisés : minuscules, sans accents).
# Mot entier, ou début de mot pour les racines (« assur » couvre assurance, assurances…).
_ESSENTIAL_WORDS = frozenset({
    "sante", "logement", "loyer", "loyers", "charge", "charges", "gaz", "eau", "mobile", "internet", "box", "fibre",
    "credit", "credits", "pret", "prets", "emprunt", "emprunts", "edf", "engie",
})
_ESSENTIAL_ROOTS = ("assur", "mutuel", "energ", "electri", "telephon", "medic", "medec", "pharma", "habitat")

EssentialSource = Literal["auto", "manual"]


def _words(text: str) -> list[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z0-9]+", plain)


def default_is_essential(category_name: str | None) -> bool:
    """Essentiel par défaut : assurance, santé/mutuelle, logement (loyer, charges), énergie, téléphonie/internet, crédit."""
    return any(w in _ESSENTIAL_WORDS or w.startswith(_ESSENTIAL_ROOTS) for w in _words(category_name or ""))


def effective_essential(is_essential: bool | None, category_name: str | None) -> tuple[bool, EssentialSource]:
    """Choix de l'utilisateur s'il existe, sinon valeur déduite de la catégorie."""
    if is_essential is None:
        return default_is_essential(category_name), "auto"
    return is_essential, "manual"


INCOME_FLOW_TYPES = ("Entree", "Interets")


@dataclass(frozen=True)
class RecurringLine:
    flow_type: str
    kind: str
    in_kind_total: bool
    is_essential: bool
    monthly_cost: float


@dataclass(frozen=True)
class ResteAVivre:
    revenus_recurrents: float
    charges_essentielles: float
    charges_non_essentielles: float
    reste_a_vivre_essentiel: float
    reste_a_vivre_total: float


def reste_a_vivre(lines: list[RecurringLine]) -> ResteAVivre:
    """Revenus récurrents − charges récurrentes, ramenés au mois.

    Seules les récurrences comptées dans le total de leur onglet entrent (`in_kind_total` : actives, encore
    prélevées, hors virement interne et alimentation d'épargne). Charges = toutes les sorties hors investissement,
    y compris celles classées « autres » ; revenus = entrées et intérêts de l'onglet « autres ». Les flux titres (achat, versement…) n'entrent pas.
    """
    counted = [line for line in lines if line.in_kind_total]
    income = sum(line.monthly_cost for line in counted if line.kind == "other" and line.flow_type in INCOME_FLOW_TYPES)
    charges = [line for line in counted if line.kind != "investments" and line.flow_type == "Sortie"]
    essential = sum(line.monthly_cost for line in charges if line.is_essential)
    optional = sum(line.monthly_cost for line in charges if not line.is_essential)
    return ResteAVivre(
        revenus_recurrents=round(income, 2),
        charges_essentielles=round(essential, 2),
        charges_non_essentielles=round(optional, 2),
        reste_a_vivre_essentiel=round(income - essential, 2),
        reste_a_vivre_total=round(income - essential - optional, 2),
    )
