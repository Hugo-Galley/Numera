"""Outils MCP de lecture du rangement : marchands canoniques, libellés à regrouper, règles de classement."""

from typing import Any

from numera_mcp.api_client import api, handle_response
from numera_mcp.formatting import as_data_tool, format_table


def _table(path: str, title: str, columns: dict[str, str], params: dict[str, Any] | None = None) -> str:
    """Lignes de `path` réduites à `columns` (champ -> intitulé)."""
    try:
        resp = api.get(path, params=params)
        error = handle_response(resp)
        if error:
            return error
        rows = [{label: row.get(field) if row.get(field) is not None else "—" for field, label in columns.items()} for row in resp.json()]
        return f"{title} ({len(rows)}) :\n\n" + format_table(rows, max_col_width=120)
    except Exception as e:
        return f"❌ Erreur : {e}"


def list_canonical_merchants(search: str | None = None) -> str:
    """Marchands créés dans Numera, avec leur ID et leur catégorie habituelle (`list_merchants` donne les libellés bruts).

    Args:
        search: Recherche partielle dans le nom
    """
    return _table("/merchants", "🏪 Marchands", {"id": "id", "name": "nom", "category_id": "category_id"}, {"search": search} if search else None)


def list_unnormalized_labels(min_count: int = 2) -> str:
    """Libellés bancaires qui ne sont rattachés à aucun marchand, du plus fréquent au plus rare.

    Args:
        min_count: Nombre minimum de transactions portant le libellé (défaut 2)
    """
    return _table("/merchants/suggestions/unnormalized", "🏷️ Libellés sans marchand", {"label": "libelle", "count": "transactions"},
                  {"min_count": min_count})


def list_categorization_rules() -> str:
    """Règles de classement automatique, avec leur ID : texte cherché et ce qu'elles donnent à la transaction."""
    columns = {"id": "id", "pattern": "motif", "category_id": "category_id", "merchant_name": "marchand", "direction": "sens",
               "transaction_type": "type_donne", "priority": "priorite"}
    return _table("/categorization-rules/", "⚙️ Règles", columns)



def list_category_groups() -> str:
    """Groupes qui rassemblent les catégories de dépense dans le Sankey, avec leur ID et leur ordre d'affichage."""
    return _table("/category-groups", "🗂️ Groupes", {"id": "id", "name": "nom", "color": "couleur", "position": "position"})


TOOLS = [list_canonical_merchants, list_unnormalized_labels, list_categorization_rules, list_category_groups]


def register(mcp) -> None:
    for tool in TOOLS:
        mcp.tool()(as_data_tool(tool))
