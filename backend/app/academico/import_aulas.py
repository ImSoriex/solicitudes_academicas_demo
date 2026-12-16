from __future__ import annotations

import argparse

from app.academico.banner_aulas import importar_capacidades_aulas
from app.core.db import SessionLocal


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Importa capacidad, cupos y ligaduras desde Aulas de Banner",
    )
    parser.add_argument("--archivo", required=True)
    parser.add_argument("--periodo-id", required=True, type=int)
    parser.add_argument("--unidad-id", required=True, type=int)
    parser.add_argument("--fuente", default="BANNER_AULAS_XLSX")
    args = parser.parse_args()

    with SessionLocal() as db:
        try:
            result = importar_capacidades_aulas(
                db,
                path=args.archivo,
                periodo_id=args.periodo_id,
                unidad_id=args.unidad_id,
                fuente=args.fuente,
            )
            db.commit()
        except Exception:
            db.rollback()
            raise
    print(
        "Importación completada: "
        f"{result.secciones_actualizadas} secciones actualizadas, "
        f"{result.filas_sin_coincidencia} filas sin coincidencia."
    )


if __name__ == "__main__":
    main()
