from types import SimpleNamespace

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academico.schemas import EstadoCobertura, HorarioEstudianteOut
from app.auth.models import Estudiante, Usuario
from app.catalogo.models import Curso, Periodo, Seccion
from app.demo import harness_router
from app.demo import security as demo_security
from app.demo.models import DemoRun
from app.solicitudes.models import AccionPendiente, EstadoSolicitud, Solicitud
from tests.conftest import login


def _create_demo_request(db: Session) -> Solicitud:
    user = db.scalar(
        select(Usuario).where(Usuario.email == "estudiante1@example.com")
    )
    student = db.scalar(
        select(Estudiante).where(Estudiante.usuario_id == user.id)
    )
    period = db.scalar(select(Periodo).where(Periodo.codigo == "P-DEMO"))
    course = db.scalar(select(Curso).where(Curso.codigo == "CMP-1"))
    section = db.scalar(select(Seccion).where(Seccion.nrc == "1001"))

    student.es_interactivo = True
    run = DemoRun(
        id="HARNESS-TEST-RUN",
        usuario_id=user.id,
        estudiante_id=student.id,
        estado="ACTIVE",
    )
    request_case = Solicitud(
        codigo_publico="SOL-HARNESS",
        estudiante_id=student.id,
        demo_run_id=run.id,
        periodo_id=period.id,
        curso_id=course.id,
        unidad_id=course.unidad_id,
        seccion_preferida_id=section.id,
        explicacion="Solicitud sintética para probar el arnés externo.",
        estado=EstadoSolicitud.ESPERA_INSCRIPCION,
        accion_pendiente=AccionPendiente.ESTUDIANTE_INSCRIBIR,
        version=3,
    )
    db.add_all([run, request_case])
    db.commit()
    db.refresh(request_case)
    return request_case


def _empty_schedule() -> HorarioEstudianteOut:
    return HorarioEstudianteOut(
        estado_cobertura=EstadoCobertura.COMPLETA,
        contexto=None,
        inscripciones=[],
        antiguedad_horas=0,
        datos_obsoletos=False,
        advertencias=[],
    )


def test_harness_exposes_only_own_interactive_demo_schedule(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = _create_demo_request(db)
    calls: list[int] = []
    monkeypatch.setattr(
        harness_router,
        "obtener_horario_estudiante",
        lambda _db, request: calls.append(request.id) or _empty_schedule(),
    )

    login(client, "estudiante1@example.com", "clave-demo-1")
    response = client.get(
        f"/api/demo-harness/solicitudes/{request_case.id}/horario"
    )

    assert response.status_code == 200, response.text
    assert response.json()["estado_cobertura"] == "COMPLETA"
    assert calls == [request_case.id]

    client.post("/api/auth/logout")
    login(client, "estudiante2@example.com", "clave-demo-2")
    hidden = client.get(
        f"/api/demo-harness/solicitudes/{request_case.id}/horario"
    )
    assert hidden.status_code == 404


def test_harness_serves_a_fixed_demo_overlay(client: TestClient) -> None:
    script = client.get("/api/demo-harness/overlay.js")

    assert script.status_code == 200, script.text
    assert "position: fixed" in script.text
    assert "bottom: 16px" in script.text
    assert "right: 16px" in script.text
    assert "Intentar inscripción en el simulador" in script.text
    assert "/intento-inscripcion" in script.text
    assert "La solicitud sigue abierta" in script.text
    assert "mini-timetable" in script.text
    assert script.headers["cache-control"] == "no-store"
    assert client.get("/pruebas").status_code == 404


def test_harness_attempts_registration_without_closing_request(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = _create_demo_request(db)
    calls: dict[str, object] = {}

    class RegistrationPort:
        def simulate_registration(self, **kwargs):
            calls["registration"] = kwargs
            return SimpleNamespace(status="SUCCEEDED", reasons=[])

    monkeypatch.setattr(
        harness_router,
        "get_registration_simulation_port",
        lambda: RegistrationPort(),
    )
    monkeypatch.setattr(
        harness_router,
        "obtener_horario_estudiante",
        lambda _db, _request: _empty_schedule(),
    )
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        f"/api/demo-harness/solicitudes/{request_case.id}/intento-inscripcion"
    )

    assert response.status_code == 200, response.text
    assert calls["registration"]["nrcs"] == ["1001"]
    assert calls["registration"]["demo_run_id"] == "HARNESS-TEST-RUN"
    assert "HARNESS-TEST-RUN" in calls["registration"]["idempotency_key"]
    assert len(calls["registration"]["idempotency_key"]) <= 120
    db.expire_all()
    unchanged = db.get(Solicitud, request_case.id)
    assert unchanged.estado == EstadoSolicitud.ESPERA_INSCRIPCION
    assert unchanged.accion_pendiente == AccionPendiente.ESTUDIANTE_INSCRIBIR
    assert unchanged.resultado is None
    assert unchanged.version == 3


def test_harness_rejection_keeps_request_open_and_returns_reasons(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = _create_demo_request(db)

    class RegistrationPort:
        def simulate_registration(self, **_kwargs):
            return SimpleNamespace(
                status="REJECTED",
                reasons=[SimpleNamespace(message="La sección ya no tiene cupos.")],
            )

    monkeypatch.setattr(
        harness_router,
        "get_registration_simulation_port",
        lambda: RegistrationPort(),
    )
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        f"/api/demo-harness/solicitudes/{request_case.id}/intento-inscripcion"
    )

    assert response.status_code == 409
    assert response.json()["detail"]["razones"] == [
        "La sección ya no tiene cupos."
    ]
    db.expire_all()
    unchanged = db.get(Solicitud, request_case.id)
    assert unchanged.estado == EstadoSolicitud.ESPERA_INSCRIPCION
    assert unchanged.resultado is None


def test_harness_is_hidden_outside_demo_mode(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = _create_demo_request(db)
    monkeypatch.setattr(demo_security.settings, "demo_mode", False)
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.get(
        f"/api/demo-harness/solicitudes/{request_case.id}/horario"
    )

    assert response.status_code == 404
    assert response.json()["detail"] == "Capacidad no disponible"
    assert client.get("/api/demo-harness/overlay.js").status_code == 404
