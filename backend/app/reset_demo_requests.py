"""Limpia únicamente los casos transaccionales de la base local de demo."""

import argparse
import os

from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.db import engine


REQUEST_TABLES = (
    "verificacion_academica",
    "notificacion",
    "alternativa_seccion",
    "alternativa",
    "evento_solicitud",
    "solicitud_seccion_preferida",
    "solicitud",
)
LOCAL_DATABASE_HOSTS = {"db", "localhost", "127.0.0.1"}


def _validate_target() -> str:
    url = make_url(settings.database_url)
    if (
        url.get_backend_name() != "postgresql"
        or url.database != "solicitudes"
        or url.host not in LOCAL_DATABASE_HOSTS
    ):
        raise SystemExit(
            "Operación rechazada: el destino no es la base PostgreSQL local "
            "de demostración 'solicitudes'."
        )
    return url.render_as_string(hide_password=True)


def _counts(connection) -> dict[str, int]:
    return {
        table: connection.scalar(text(f"SELECT count(*) FROM {table}")) or 0
        for table in REQUEST_TABLES
    }


def _print_counts(label: str, counts: dict[str, int]) -> None:
    values = ", ".join(f"{table}={count}" for table, count in counts.items())
    print(f"{label}: {values}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--status",
        action="store_true",
        help="Muestra conteos sin modificar la base.",
    )
    args = parser.parse_args()

    target = _validate_target()
    print(f"Base verificada: {target}")
    with engine.begin() as connection:
        _print_counts("Antes", _counts(connection))
        if args.status:
            return
        if os.getenv("CONFIRM_RESET_DEMO_REQUESTS") != "SI":
            raise SystemExit(
                "Falta CONFIRM_RESET_DEMO_REQUESTS=SI; no se modificó la base."
            )

        table_list = ", ".join(REQUEST_TABLES)
        connection.execute(
            text(f"TRUNCATE TABLE {table_list} RESTART IDENTITY")
        )
        _print_counts("Después", _counts(connection))


if __name__ == "__main__":
    main()
