"""Jeux de catégories de départ de l'onboarding : noms enregistrés en base, jamais traduits."""
from app.services.systeme.seeds import DEFAULT_CATEGORIES

_EXTRA_CATEGORIES = [
    # (name, type, group)
    ("Logement", "depense", "Fixe"),
    ("Assurances", "depense", "Fixe"),
    ("Transports", "depense", "Vie courante"),
    ("Santé", "depense", "Vie courante"),
    ("Restaurants", "depense", "Loisirs"),
    ("Voyages", "depense", "Loisirs"),
    ("Impôts et taxes", "depense", "Fixe"),
    ("Éducation", "depense", "Autres"),
]
_MINIMAL: list[tuple[str, str, str | None]] = [("Dépenses courantes", "depense", None), ("Salaire", "revenu", None), ("Autres revenus", "revenu", None)]

CATEGORY_PRESETS: dict[str, list[tuple[str, str, str | None]]] = {
    "essentiel": list(DEFAULT_CATEGORIES),
    "detaille": [*DEFAULT_CATEGORIES, *_EXTRA_CATEGORIES],
    "minimal": _MINIMAL,
}
