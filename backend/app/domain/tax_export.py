"""Export fiscal : mise en forme CSV pure (aucun calcul de montant : ceux-ci viennent du backend fiscal)."""
import csv
import io
from typing import NamedTuple

BOM = "﻿"  # Excel (français) ne détecte l'UTF-8 qu'avec une signature
EUR = "EUR"
DAYS = "days"


class ExportRow(NamedTuple):
    section: str
    label: str
    amount: float | None = None
    unit: str = EUR  # EUR ou DAYS (le libellé affiché est fourni au rendu)
    box: str = ""


def format_amount(value: float | None, unit: str) -> str:
    """Virgule décimale (tableur français) ; les jours sont des entiers ; zéro jamais signé (« -0,00 »)."""
    if value is None:
        return ""
    if unit != EUR:
        return str(round(value))
    return f"{round(value, 2) + 0.0:.2f}".replace(".", ",")


def render_csv(rows: list[ExportRow], header: list[str], unit_labels: dict[str, str]) -> str:
    """CSV `;` avec signature UTF-8 : une ligne par montant, une section par type de revenu."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        unit = unit_labels.get(row.unit, row.unit) if row.amount is not None else ""
        writer.writerow([row.section, row.label, format_amount(row.amount, row.unit), unit, row.box])
    return BOM + out.getvalue()
