from sqlalchemy import text
from sqlalchemy.orm import Session

from app.reset_demo_requests import REQUEST_TABLES


def test_reset_demo_incluye_y_trunca_relacion_de_secciones(
    db: Session,
) -> None:
    assert "solicitud_seccion_preferida" in REQUEST_TABLES
    assert REQUEST_TABLES.index("solicitud_seccion_preferida") < REQUEST_TABLES.index(
        "solicitud"
    )

    db.execute(
        text(
            f"TRUNCATE TABLE {', '.join(REQUEST_TABLES)} RESTART IDENTITY"
        )
    )

    for table in REQUEST_TABLES:
        assert db.scalar(text(f"SELECT count(*) FROM {table}")) == 0
