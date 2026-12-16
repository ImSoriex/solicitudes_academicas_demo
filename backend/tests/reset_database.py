from sqlalchemy import text
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.db import engine


def run() -> None:
    database_name = make_url(settings.database_url).database
    if database_name != "solicitudes_test":
        raise RuntimeError(
            "Se rechazó reiniciar una base que no es solicitudes_test."
        )

    with engine.begin() as connection:
        connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
        connection.execute(text("CREATE SCHEMA public"))


if __name__ == "__main__":
    run()
