import argparse

from app.core.db import SessionLocal
from app.notificaciones.service import reintentar_entregas_pendientes


def run() -> None:
    parser = argparse.ArgumentParser(
        description="Reintenta correos pendientes o fallidos sin duplicar notificaciones.",
    )
    parser.add_argument("--limit", type=int, default=100)
    args = parser.parse_args()
    if args.limit < 1 or args.limit > 1000:
        raise SystemExit("--limit debe estar entre 1 y 1000")

    with SessionLocal() as db:
        total = reintentar_entregas_pendientes(db, args.limit)
    print(f"Notificaciones consideradas para reintento: {total}")


if __name__ == "__main__":
    run()
