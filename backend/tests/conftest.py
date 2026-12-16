from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from app.auth.models import Estudiante, Usuario
from app.catalogo.models import (
    Colegio,
    CoordinadorUnidad,
    Curso,
    Periodo,
    Seccion,
    UnidadAcademica,
)
from app.core.config import settings
from app.core.db import engine, get_db
from app.core.security import hash_password
from app.main import app


if make_url(settings.database_url).database != "solicitudes_test":
    raise RuntimeError(
        "Las pruebas de integración solo pueden ejecutarse contra solicitudes_test"
    )


@pytest.fixture()
def db() -> Session:
    connection = engine.connect()
    outer_transaction = connection.begin()
    factory = sessionmaker(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    session = factory()

    college_cmp = Colegio(codigo="COL-CMP", nombre="Colegio CMP Demo")
    college_ext = Colegio(codigo="COL-EXT", nombre="Colegio Externo Demo")
    session.add_all([college_cmp, college_ext])
    session.flush()
    unit_cmp = UnidadAcademica(
        codigo="CMP",
        nombre="CMP Demo",
        colegio_id=college_cmp.id,
    )
    unit_ext = UnidadAcademica(
        codigo="EXT",
        nombre="Otra unidad demo",
        colegio_id=college_ext.id,
    )
    period = Periodo(
        codigo="P-DEMO",
        nombre="Periodo demo",
        fecha_inicio=date(2026, 8, 17),
        fecha_fin=date(2026, 12, 18),
    )
    users = [
        Usuario(
            email="estudiante1@example.com",
            nombre="Estudiante Uno",
            password_hash=hash_password("clave-demo-1"),
        ),
        Usuario(
            email="estudiante2@example.com",
            nombre="Estudiante Dos",
            password_hash=hash_password("clave-demo-2"),
        ),
        Usuario(
            email="coord1@example.com",
            nombre="Coordinación Uno",
            password_hash=hash_password("clave-coord-1"),
        ),
        Usuario(
            email="coord2@example.com",
            nombre="Coordinación Dos",
            password_hash=hash_password("clave-coord-2"),
        ),
    ]
    session.add_all([unit_cmp, unit_ext, period, *users])
    session.flush()
    session.add_all(
        [
            Estudiante(
                id=users[0].id,
                usuario_id=users[0].id,
                codigo_demo="DEMO-1",
                banner_student_id="TEST-STU-1",
                nombre_demo="Estudiante Uno",
            ),
            Estudiante(
                id=users[1].id,
                usuario_id=users[1].id,
                codigo_demo="DEMO-2",
                banner_student_id="TEST-STU-2",
                nombre_demo="Estudiante Dos",
            ),
            CoordinadorUnidad(usuario_id=users[2].id, unidad_id=unit_cmp.id),
            CoordinadorUnidad(usuario_id=users[3].id, unidad_id=unit_ext.id),
        ]
    )
    session.flush()
    session.execute(
        text(
            "SELECT setval('estudiante_id_seq', "
            "GREATEST((SELECT MAX(id) FROM estudiante), 1), true)"
        )
    )
    courses = [
        Curso(codigo="CMP-1", nombre="Curso CMP", unidad_id=unit_cmp.id),
        Curso(codigo="EXT-1", nombre="Curso externo", unidad_id=unit_ext.id),
    ]
    session.add_all(courses)
    session.flush()
    session.add_all(
        [
            Seccion(
                periodo_id=period.id,
                curso_id=courses[0].id,
                nrc="1001",
                componente="TEORIA",
                capacidad_fisica=30,
                cupo_publicado=20,
                inscritos=22,
                cupos_disponibles=-2,
                fuente="FUENTE_PRUEBA",
            ),
            Seccion(
                periodo_id=period.id,
                curso_id=courses[1].id,
                nrc="2001",
                componente="TEORIA",
                capacidad_fisica=24,
                cupo_publicado=24,
                inscritos=20,
                cupos_disponibles=4,
                fuente="FUENTE_PRUEBA",
            ),
        ]
    )
    session.commit()

    yield session

    session.close()
    if outer_transaction.is_active:
        outer_transaction.rollback()
    connection.close()


@pytest.fixture()
def client(db: Session) -> TestClient:
    def override_db():
        yield db

    app.dependency_overrides[get_db] = override_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def login(client: TestClient, email: str, password: str) -> None:
    response = client.post(
        "/api/auth/login",
        json={"email": email, "password": password},
    )
    assert response.status_code == 200, response.text
