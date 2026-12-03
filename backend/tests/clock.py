"""Date figée des tests : aucun test ne lit l'horloge réelle (garde-fou `garde_fous/test_clock_guard.py`).

Un test qui dépend d'« aujourd'hui » déclare `pytestmark = pytest.mark.usefixtures("frozen_clock")` (ou prend la
fixture) et écrit ses dates relatives à `FROZEN_NOW` au lieu de `datetime.now()` / `date.today()`."""
from datetime import datetime

# Milieu de mois, jour ouvré : ni fin de mois ni passage d'année ne faussent un calcul de période par hasard.
FROZEN_NOW = datetime(2026, 11, 16, 10, 0, 0)
