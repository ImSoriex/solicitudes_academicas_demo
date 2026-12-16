from collections import Counter
import os
from pathlib import Path
import subprocess
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.models import Estudiante, Usuario
from app.catalogo.models import Seccion
from app.core.config import settings
from app.core.security import verify_password
from app.demo.models import DemoRun
from app.integrations.banner.sync import SOURCE_SYSTEM
from app.seed import seed_database
from app.solicitudes.models import EstadoSolicitud, ResultadoSolicitud, Solicitud


def test_seed_configura_mappers_desde_un_proceso_limpio() -> None:
    backend_root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import app.seed; "
                "from sqlalchemy.orm import configure_mappers; "
                "configure_mappers()"
            ),
        ],
        cwd=backend_root,
        env=os.environ.copy(),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr


def test_seed_respeta_poblacion_referencias_y_solicitudes(db: Session) -> None:
    seed_database(db)
    db.flush()

    baseline_students = list(
        db.scalars(
            select(Estudiante).where(
                Estudiante.banner_student_id.between(
                    "SYN-STU-0001", "SYN-STU-0030"
                )
            )
        )
    )
    interactive = list(
        db.scalars(
            select(Estudiante).where(Estudiante.es_interactivo.is_(True))
        )
    )
    requests = list(
        db.scalars(
            select(Solicitud).where(Solicitud.codigo_publico.like("SIM-REQ-%"))
        )
    )

    assert len(baseline_students) == 30
    assert all(item.usuario_id is None for item in baseline_students)
    assert len(interactive) == 8
    assert all(item.usuario_id is not None for item in interactive)
    assert {
        item.banner_student_id for item in baseline_students
    }.isdisjoint({item.banner_student_id for item in interactive})
    assert len(requests) == 36
    assert all(item.demo_run_id is None for item in requests)

    by_student = Counter(item.estudiante_id for item in requests)
    assert Counter(by_student.values()) == {1: 24, 2: 6}
    assert Counter(item.estado for item in requests) == {
        EstadoSolicitud.RECIBIDA: 10,
        EstadoSolicitud.EN_REVISION: 6,
        EstadoSolicitud.ESPERA_ESTUDIANTE: 4,
        EstadoSolicitud.ESPERA_INSCRIPCION: 4,
        EstadoSolicitud.CERRADA: 8,
        EstadoSolicitud.CANCELADA: 4,
    }
    assert sum(
        item.resultado == ResultadoSolicitud.MATERIA_SOLICITADA
        for item in requests
    ) == 4
    assert sum(item.resultado == ResultadoSolicitud.NO_RESUELTA for item in requests) == 4
    assert db.scalar(
        select(func.count(DemoRun.id)).where(DemoRun.estado == "ACTIVE")
    ) == 8

    student_user = db.scalar(
        select(Usuario).where(Usuario.email == "estudiante1@example.com")
    )
    coordinator = db.scalar(
        select(Usuario).where(Usuario.email == "coordinador1@example.com")
    )
    assistant = db.scalar(
        select(Usuario).where(Usuario.email == "colaborador1@example.com")
    )
    assert verify_password(
        settings.demo_student_password,
        student_user.password_hash,
    )
    assert verify_password(
        settings.demo_coordinator_password,
        coordinator.password_hash,
    )
    assert verify_password(
        settings.demo_assistant_password,
        assistant.password_hash,
    )
    assert not verify_password(
        settings.demo_student_password,
        coordinator.password_hash,
    )

    components = Counter(
        db.scalars(
            select(Seccion.componente).where(
                Seccion.source_system == SOURCE_SYSTEM,
                Seccion.activa.is_(True),
            )
        )
    )
    assert components == {"TEORIA": 54, "EJERCICIO": 14, "LABORATORIO": 2}
