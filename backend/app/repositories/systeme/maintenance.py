"""Opérations sur tout le schéma, par une connexion brute (réinitialisation, vidage de la démo) ; sans commit."""
from sqlalchemy import Connection, text

from app.db.base import Base


def drop_schema(connection: Connection) -> None:
    """Supprime toutes les tables et `alembic_version` (les migrations recréent le schéma)."""
    # FK circulaires (transactions <-> investment_transactions) : un DROP ordonné échoue quand elles sont actives
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    Base.metadata.drop_all(bind=connection)
    connection.execute(text("DROP TABLE IF EXISTS alembic_version"))


def delete_all_rows(connection: Connection) -> None:
    """Vide toutes les tables (le schéma et `alembic_version` restent)."""
    connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
    for table in reversed(Base.metadata.sorted_tables):
        connection.execute(table.delete())


def enable_foreign_keys(connection: Connection) -> None:
    connection.exec_driver_sql("PRAGMA foreign_keys=ON")
