"""Salaire : le compte du salaire n'est plus enregistré comme compte tickets restaurant

Sans compte tickets saisi, la configuration recevait le compte du salaire, que tout le budget excluait alors
(revenus et dépenses à 0). Le lien est vidé quand il désigne un compte de salaire : celui de la configuration, celui
d'une autre configuration, ou un ancien compte de salaire (il a reçu le salaire généré) resté après un changement.

Revision ID: c1f7a3e9d5b2
Revises: b8d4f2a6c1e9
"""

from collections.abc import Sequence

from alembic import op

revision: str = "c1f7a3e9d5b2"
down_revision: str | Sequence[str] | None = "b8d4f2a6c1e9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        UPDATE salary_configs SET ticket_account_id = NULL
        WHERE ticket_account_id IN (SELECT salary_account_id FROM salary_configs)
           OR EXISTS (
               SELECT 1 FROM transactions t
               WHERE t.account_id = salary_configs.ticket_account_id
                 AND t.type = 'Entree'
                 AND t.recurring_transaction_id = salary_configs.salary_recurring_id
           )
        """
    )


def downgrade() -> None:
    """Rien à rétablir : l'ancienne valeur était une erreur."""
