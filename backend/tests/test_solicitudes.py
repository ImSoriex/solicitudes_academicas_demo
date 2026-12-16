from datetime import date, datetime, time, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.auth.models import Estudiante
from app.academico.models import HorarioSeccion
from app.demo.models import DemoRun
from app.solicitudes import service
from app.solicitudes.models import EventoSolicitud, Solicitud
from app.catalogo.models import Curso, Periodo, Seccion
from app.core.db import engine
from tests.conftest import login


def payload(db: Session, *course_codes: str) -> dict:
    if not course_codes:
        course_codes = ("CMP-1",)

    period_id = db.scalar(select(Periodo.id))
    return {
        "periodo_id": period_id,
        "cursos": [
            {
                "curso_id": db.scalar(
                    select(Curso.id).where(Curso.codigo == course_code)
                ),
                "seccion_preferida_id": None,
                "explicacion": (
                    "Necesito esta materia y no encontré una sección disponible."
                ),
            }
            for course_code in course_codes
        ],
    }


def create_as_student(
    client: TestClient,
    db: Session,
    student: int = 1,
    course_code: str = "CMP-1",
) -> dict:
    login(client, f"estudiante{student}@example.com", f"clave-demo-{student}")
    response = client.post("/api/solicitudes", json=payload(db, course_code))
    assert response.status_code == 201, response.text
    created = response.json()
    assert len(created) == 1
    return created[0]


def take_as_coordinator(client: TestClient, request_case: dict, coordinator: int = 1) -> dict:
    login(client, f"coord{coordinator}@example.com", f"clave-coord-{coordinator}")
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/tomar",
        json={"version": request_case["version"]},
    )
    assert response.status_code == 200, response.text
    return response.json()


def close_as_coordinator(client: TestClient, request_case: dict) -> dict:
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/cierre",
        json={
            "version": request_case["version"],
            "resultado": "MATERIA_SOLICITADA",
            "fuente_resultado": "COORDINADOR_MANUAL",
            "detalle": "Se verificó manualmente el resultado del caso.",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def wait_for_enrollment(client: TestClient, request_case: dict) -> dict:
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/espera-inscripcion",
        json={
            "version": request_case["version"],
            "detalle": "El estudiante debe intentar la inscripción en la sección indicada.",
        },
    )
    assert response.status_code == 200, response.text
    return response.json()


def test_migraciones_crearon_esquema_postgresql() -> None:
    inspector = inspect(engine)
    assert engine.dialect.name == "postgresql"
    assert {"usuario", "solicitud", "evento_solicitud"}.issubset(
        set(inspector.get_table_names())
    )
    request_columns = {column["name"] for column in inspector.get_columns("solicitud")}
    assert {
        "responsable_id",
        "regla_asignacion_id",
        "accion_pendiente",
        "evento_accion_pendiente_id",
        "resultado",
        "fuente_resultado",
        "detalle_resultado",
        "registrado_resultado_por",
        "resultado_en",
        "cerrado_en",
        "version",
    }.issubset(request_columns)
    event_columns = {
        column["name"] for column in inspector.get_columns("evento_solicitud")
    }
    assert "visibilidad" in event_columns


def test_crea_lista_de_solicitudes_con_un_evento_por_caso(
    client: TestClient,
    db: Session,
) -> None:
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        "/api/solicitudes",
        json=payload(db, "CMP-1", "EXT-1"),
    )

    assert response.status_code == 201, response.text
    created = response.json()
    assert len(created) == 2
    assert {item["curso"]["codigo"] for item in created} == {"CMP-1", "EXT-1"}
    assert db.scalar(select(func.count()).select_from(Solicitud)) == 2
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == 2
    assert all(item["evento_accion_pendiente_id"] is None for item in created)
    assert all(item["contexto_accion_pendiente"] is None for item in created)


def test_periodo_con_fechas_pasadas_admite_solicitud_si_sigue_activo(
    client: TestClient,
    db: Session,
) -> None:
    period = db.scalar(select(Periodo))
    period.fecha_inicio = date(2020, 1, 1)
    period.fecha_fin = date(2020, 6, 30)
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post("/api/solicitudes", json=payload(db))

    assert response.status_code == 201, response.text


def test_periodo_con_fechas_futuras_admite_recepcion_anticipada_si_esta_activo(
    client: TestClient,
    db: Session,
) -> None:
    period = db.scalar(select(Periodo))
    period.fecha_inicio = date(2030, 5, 1)
    period.fecha_fin = date(2030, 6, 30)
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post("/api/solicitudes", json=payload(db))

    assert response.status_code == 201, response.text


def test_periodo_inactivo_rechaza_nuevas_solicitudes(
    client: TestClient,
    db: Session,
) -> None:
    period = db.scalar(select(Periodo))
    period.activo = False
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post("/api/solicitudes", json=payload(db))

    assert response.status_code == 409
    assert "no está activo" in response.json()["detail"]


def test_catalogo_no_publica_periodos_inactivos(
    client: TestClient,
    db: Session,
) -> None:
    period = db.scalar(select(Periodo))
    period.activo = False
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.get("/api/periodos")

    assert response.status_code == 200, response.text
    assert response.json() == []


def test_lote_rechaza_un_curso_repetido_sin_guardar_datos(
    client: TestClient,
    db: Session,
) -> None:
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        "/api/solicitudes",
        json=payload(db, "CMP-1", "CMP-1"),
    )

    assert response.status_code == 422
    assert "repetir un curso" in response.json()["detail"]
    assert db.scalar(select(func.count()).select_from(Solicitud)) == 0
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == 0


def test_lote_invalido_revierte_solicitudes_y_eventos_preparados(
    client: TestClient,
    db: Session,
) -> None:
    login(client, "estudiante1@example.com", "clave-demo-1")
    request_payload = payload(db, "CMP-1")
    request_payload["cursos"].append(
        {
            "curso_id": 999_999,
            "seccion_preferida_id": None,
            "explicacion": "Este curso inexistente debe revertir el lote completo.",
        }
    )

    response = client.post("/api/solicitudes", json=request_payload)

    assert response.status_code == 422
    assert response.json()["detail"] == "Curso inválido"
    assert db.scalar(select(func.count()).select_from(Solicitud)) == 0
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == 0


def test_lote_con_caso_abierto_revierte_solo_las_nuevas_operaciones(
    client: TestClient,
    db: Session,
) -> None:
    existing = create_as_student(client, db, course_code="CMP-1")

    response = client.post(
        "/api/solicitudes",
        json=payload(db, "EXT-1", "CMP-1"),
    )

    assert response.status_code == 409
    solicitudes = list(db.scalars(select(Solicitud)))
    eventos = list(db.scalars(select(EventoSolicitud)))
    assert [solicitud.id for solicitud in solicitudes] == [existing["id"]]
    assert len(eventos) == 1
    assert eventos[0].solicitud_id == existing["id"]


def test_impide_solicitudes_abiertas_duplicadas(
    client: TestClient,
    db: Session,
) -> None:
    create_as_student(client, db)
    response = client.post("/api/solicitudes", json=payload(db))
    assert response.status_code == 409
    assert db.scalar(select(func.count()).select_from(Solicitud)) == 1


def test_estudiante_no_consulta_caso_ajeno(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    login(client, "estudiante2@example.com", "clave-demo-2")
    response = client.get(f"/api/solicitudes/{request_case['id']}")
    assert response.status_code == 404


def test_coordinacion_no_actua_sobre_otra_unidad(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    login(client, "coord2@example.com", "clave-coord-2")
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/tomar",
        json={"version": request_case["version"]},
    )
    assert response.status_code == 404


def test_bandeja_coordinacion_incluye_estudiante_y_curso(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")

    response = client.get("/api/coordinacion/solicitudes")

    assert response.status_code == 200
    item = next(
        case
        for case in response.json()["items"]
        if case["id"] == request_case["id"]
    )
    assert item["curso"]["nombre"] == "Curso CMP"
    assert item["estudiante"]["usuario"]["nombre"] == "Estudiante Uno"


def test_detalle_estudiante_omite_datos_tecnicos_y_coordinacion_los_incluye(
    client: TestClient,
    db: Session,
) -> None:
    request_payload = payload(db)
    section = db.scalar(
        select(Seccion).where(Seccion.curso_id == request_payload["cursos"][0]["curso_id"])
    )
    section.liga_nrc = "T-1"
    corte = datetime(2026, 11, 5, 14, tzinfo=timezone.utc)
    section.consultado_en = corte
    period = db.get(Periodo, request_payload["periodo_id"])
    db.add(
        HorarioSeccion(
            seccion_id=section.id,
            dia_semana=1,
            hora_inicio=time(8),
            hora_fin=time(9, 25),
            fecha_desde=period.fecha_inicio,
            fecha_hasta=period.fecha_fin,
            fuente="FUENTE_PRUEBA",
            consultado_en=corte,
        )
    )
    db.commit()
    request_payload["cursos"][0]["seccion_preferida_id"] = section.id
    login(client, "estudiante1@example.com", "clave-demo-1")

    catalog_response = client.get(
        f"/api/secciones?periodo_id={request_payload['periodo_id']}"
    )
    assert catalog_response.status_code == 200, catalog_response.text
    catalog_section = next(
        item for item in catalog_response.json() if item["id"] == section.id
    )
    assert catalog_section["horarios"] == [
        {
            "dia_semana": 1,
            "hora_inicio": "08:00:00",
            "hora_fin": "09:25:00",
            "fecha_desde": "2026-08-17",
            "fecha_hasta": "2026-12-18",
        }
    ]

    response = client.post("/api/solicitudes", json=request_payload)

    assert response.status_code == 201, response.text
    preferred = response.json()[0]["seccion_preferida"]
    assert preferred == {
        "id": section.id,
        "nrc": "1001",
        "componente": "TEORIA",
        "cupo_publicado": 20,
        "inscritos": 22,
        "cupos_disponibles": -2,
        "consultado_en": "2026-11-05T14:00:00Z",
        "horarios": catalog_section["horarios"],
    }
    assert response.json()[0]["secciones_preferidas"] == [preferred]

    login(client, "coord1@example.com", "clave-coord-1")
    coordinator_response = client.get(
        f"/api/coordinacion/solicitudes/{response.json()[0]['id']}"
    )

    assert coordinator_response.status_code == 200, coordinator_response.text
    coordinator_section = coordinator_response.json()["seccion_preferida"]
    assert coordinator_section["capacidad_fisica"] == 30
    assert coordinator_section["liga_nrc"] == "T-1"
    assert coordinator_section["fuente"] == "FUENTE_PRUEBA"
    assert coordinator_section["horarios"] == catalog_section["horarios"]


@pytest.mark.parametrize(
    ("componente_ligado", "codigo_ligado"),
    [
        ("LABORATORIO", "GRUPO-L"),
        ("EJERCICIO", "GRUPO-E"),
    ],
)
def test_creacion_exige_combinacion_ligada_completa_en_ambos_sentidos(
    client: TestClient,
    db: Session,
    componente_ligado: str,
    codigo_ligado: str,
) -> None:
    request_payload = payload(db)
    course_id = request_payload["cursos"][0]["curso_id"]
    period_id = request_payload["periodo_id"]
    teoria = Seccion(
        periodo_id=period_id,
        curso_id=course_id,
        nrc="LIG-T",
        componente="TEORIA",
        liga_nrc="GRUPO-T",
        liga_rel=codigo_ligado,
        activa=True,
    )
    seccion_ligada = Seccion(
        periodo_id=period_id,
        curso_id=course_id,
        nrc=f"LIG-{codigo_ligado[-1]}",
        componente=componente_ligado,
        liga_nrc=codigo_ligado,
        liga_rel="GRUPO-T",
        activa=True,
    )
    db.add_all([teoria, seccion_ligada])
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    request_payload["cursos"][0].pop("seccion_preferida_id")
    request_payload["cursos"][0]["seccion_preferida_ids"] = [teoria.id]
    incompleta = client.post("/api/solicitudes", json=request_payload)
    assert incompleta.status_code == 422
    assert codigo_ligado in incompleta.json()["detail"]

    request_payload["cursos"][0]["seccion_preferida_ids"] = [seccion_ligada.id]
    incompleta_inversa = client.post("/api/solicitudes", json=request_payload)
    assert incompleta_inversa.status_code == 422
    assert "GRUPO-T" in incompleta_inversa.json()["detail"]

    request_payload["cursos"][0]["seccion_preferida_ids"] = [
        teoria.id,
        seccion_ligada.id,
    ]
    completa = client.post("/api/solicitudes", json=request_payload)
    assert completa.status_code == 201, completa.text
    creada = completa.json()[0]
    assert creada["seccion_preferida_id"] == teoria.id
    assert {item["id"] for item in creada["secciones_preferidas"]} == {
        teoria.id,
        seccion_ligada.id,
    }


def test_alias_singular_debe_coincidir_con_primera_seccion_preferida(
    client: TestClient,
    db: Session,
) -> None:
    request_payload = payload(db)
    course_id = request_payload["cursos"][0]["curso_id"]
    period_id = request_payload["periodo_id"]
    teoria = db.scalar(
        select(Seccion).where(
            Seccion.curso_id == course_id,
            Seccion.periodo_id == period_id,
        )
    )
    laboratorio = Seccion(
        periodo_id=period_id,
        curso_id=course_id,
        nrc="ALIAS-L",
        componente="LABORATORIO",
        activa=True,
    )
    db.add(laboratorio)
    db.commit()
    login(client, "estudiante1@example.com", "clave-demo-1")

    request_payload["cursos"][0].update(
        {
            "seccion_preferida_id": laboratorio.id,
            "seccion_preferida_ids": [teoria.id, laboratorio.id],
        }
    )
    inconsistente = client.post("/api/solicitudes", json=request_payload)

    assert inconsistente.status_code == 422
    assert "primera de la combinación" in inconsistente.text

    request_payload["cursos"][0]["seccion_preferida_id"] = teoria.id
    consistente = client.post("/api/solicitudes", json=request_payload)

    assert consistente.status_code == 201, consistente.text
    assert consistente.json()[0]["seccion_preferida_id"] == teoria.id


def test_pedir_aclaracion_cambia_estado_y_crea_evento(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    initial_events = db.scalar(select(func.count()).select_from(EventoSolicitud))

    response = client.post(
        f"/api/solicitudes/{request_case['id']}/aclaraciones",
        json={
            "version": request_case["version"],
            "detalle": "Aclara el motivo académico de la solicitud.",
        },
    )

    assert response.status_code == 200
    assert response.json()["estado"] == "ESPERA_ESTUDIANTE"
    assert response.json()["accion_pendiente"] == "ESTUDIANTE_ACLARAR"
    context = response.json()["contexto_accion_pendiente"]
    assert context["tipo"] == "ACLARACION_SOLICITADA"
    assert context["detalle"] == "Aclara el motivo académico de la solicitud."
    assert response.json()["evento_accion_pendiente_id"] == context["id"]
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == initial_events + 1


def test_estudiante_responde_unicamente_su_solicitud(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    clarification = client.post(
        f"/api/solicitudes/{request_case['id']}/aclaraciones",
        json={
            "version": request_case["version"],
            "detalle": "Necesitamos una aclaración del caso.",
        },
    ).json()

    login(client, "estudiante2@example.com", "clave-demo-2")
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/respuestas",
        json={
            "version": clarification["version"],
            "detalle": "Intento responder un caso ajeno.",
        },
    )
    assert response.status_code == 404

    login(client, "estudiante1@example.com", "clave-demo-1")
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/respuestas",
        json={
            "version": clarification["version"],
            "detalle": "Esta es la aclaración solicitada por coordinación.",
        },
    )
    assert response.status_code == 200
    answered = response.json()
    assert answered["estado"] == "EN_REVISION"
    assert answered["contexto_accion_pendiente"]["tipo"] == "ACLARACION_RESPONDIDA"
    assert answered["contexto_accion_pendiente"]["detalle"] == (
        "Esta es la aclaración solicitada por coordinación."
    )


def test_estudiante_reporta_inscripcion_lograda_como_declaracion_propia(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    waiting = wait_for_enrollment(client, request_case)
    login(client, "estudiante1@example.com", "clave-demo-1")
    student_view = client.get(f"/api/solicitudes/{waiting['id']}").json()
    assert student_view["acciones_disponibles"] == [
        "REPORTAR_INSCRIPCION_LOGRADA",
        "REPORTAR_PROBLEMA_INSCRIPCION",
        "CANCELAR",
    ]

    response = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": student_view["version"],
            "resultado": "LOGRADA",
            "detalle": "La sección apareció disponible y pude completar el proceso.",
        },
    )

    assert response.status_code == 200, response.text
    closed = response.json()
    assert closed["estado"] == "CERRADA"
    assert closed["resultado"] == "MATERIA_SOLICITADA"
    assert closed["fuente_resultado"] == "ESTUDIANTE"
    assert closed["acciones_disponibles"] == []
    assert closed["evento_accion_pendiente_id"] is None
    assert closed["contexto_accion_pendiente"] is None
    event = db.scalar(
        select(EventoSolicitud).where(
            EventoSolicitud.solicitud_id == waiting["id"],
            EventoSolicitud.tipo == "INSCRIPCION_LOGRADA_REPORTADA",
        )
    )
    assert event is not None
    assert "no constituye una verificación de Banner" in event.detalle


def _convertir_en_caso_demo(
    db: Session,
    solicitud_id: int,
    *,
    run_id: str,
) -> Solicitud:
    request_case = db.get(Solicitud, solicitud_id)
    period = db.get(Periodo, request_case.periodo_id)
    period.source_system = "BANNER_SIMULATOR"
    period.source_id = "SIM-2026-1"
    period.simulation_id = "tesis-demo-2026"
    student = db.get(Estudiante, request_case.estudiante_id)
    run = DemoRun(
        id=run_id,
        usuario_id=student.usuario_id,
        estudiante_id=student.id,
        estado="ACTIVE",
    )
    db.add(run)
    request_case.demo_run_id = run.id
    preferred_section = db.scalar(
        select(Seccion).where(Seccion.nrc == "1001")
    )
    request_case.seccion_preferida_id = preferred_section.id
    request_case.seccion_preferida = preferred_section
    db.commit()
    return request_case


def test_demo_habilita_cupo_solo_despues_de_registrar_gestion(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    persisted = _convertir_en_caso_demo(
        db,
        request_case["id"],
        run_id="APP-MANAGED-SEAT-RUN",
    )
    section = persisted.seccion_preferida
    section.curso.codigo = "MAC-1001"
    section.data_context = {"component": "T", "component_index": 1}
    db.commit()
    calls: dict[str, object] = {}

    class ScenarioPort:
        def advance_scenario(self, **kwargs):
            calls["scenario"] = kwargs
            return SimpleNamespace(
                demo_run_id=kwargs["demo_run_id"],
                transition=kwargs["transition"],
                applied=True,
                result={"nrcs": [section.nrc]},
            )

    monkeypatch.setattr(service.settings, "demo_mode", True)
    monkeypatch.setattr(
        service,
        "get_scenario_simulation_port",
        lambda: ScenarioPort(),
    )
    monkeypatch.setattr(
        service,
        "refresh_sections",
        lambda _db, sections, *, critical: calls.update(
            refreshed=([item.nrc for item in sections], critical)
        )
        or sections,
    )

    premature = client.post(
        f"/api/solicitudes/{persisted.id}/espera-inscripcion",
        json={
            "version": persisted.version,
            "detalle": "Todavía no existe una gestión registrada.",
        },
    )
    assert premature.status_code == 409
    assert "Registre primero la gestión" in premature.json()["detail"]
    assert "scenario" not in calls

    managed = client.post(
        f"/api/solicitudes/{persisted.id}/gestiones",
        json={
            "version": persisted.version,
            "detalle": "Se autorizó un cupo dentro de la capacidad física.",
        },
    )
    assert managed.status_code == 200, managed.text
    waiting = wait_for_enrollment(client, managed.json())

    assert waiting["estado"] == "ESPERA_INSCRIPCION"
    assert calls["scenario"]["transition"] == "OPEN_SINGLE_FULL_SEAT"
    assert calls["scenario"]["demo_run_id"] == "APP-MANAGED-SEAT-RUN"
    assert calls["refreshed"] == ([section.nrc], True)


def test_demo_cierra_por_declaracion_sin_depender_del_simulador(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    waiting = wait_for_enrollment(client, request_case)
    persisted = _convertir_en_caso_demo(
        db,
        waiting["id"],
        run_id="APP-REGISTRATION-RUN",
    )
    monkeypatch.setattr(service.settings, "demo_mode", True)

    def unexpected_provider_call(*_args, **_kwargs):
        raise AssertionError("La declaración no debe consultar al proveedor académico")

    monkeypatch.setattr(service, "refresh_academic_context", unexpected_provider_call)
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": persisted.version,
            "resultado": "LOGRADA",
            "detalle": "Inscripción sintética completada.",
        },
    )

    assert response.status_code == 200, response.text
    assert response.json()["fuente_resultado"] == "ESTUDIANTE"
    db.expire_all()
    closed = db.get(Solicitud, waiting["id"])
    assert closed.estado.value == "CERRADA"
    assert "no constituye una verificación de Banner" in closed.detalle_resultado


def test_estudiante_reporta_que_problema_persiste_y_devuelve_caso_a_revision(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    waiting = wait_for_enrollment(client, request_case)
    login(client, "estudiante1@example.com", "clave-demo-1")

    missing_detail = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": waiting["version"],
            "resultado": "PROBLEMA_PERSISTE",
            "detalle": "",
        },
    )
    assert missing_detail.status_code == 422

    response = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": waiting["version"],
            "resultado": "PROBLEMA_PERSISTE",
            "detalle": "La sección continúa sin cupos disponibles.",
        },
    )

    assert response.status_code == 200, response.text
    updated = response.json()
    assert updated["estado"] == "EN_REVISION"
    assert updated["accion_pendiente"] == "COORDINACION_REVISAR"
    assert updated["resultado"] is None
    assert updated["version"] == waiting["version"] + 1
    event = db.scalar(
        select(EventoSolicitud).where(
            EventoSolicitud.solicitud_id == waiting["id"],
            EventoSolicitud.tipo == "PROBLEMA_INSCRIPCION_REPORTADO",
        )
    )
    assert event is not None
    assert updated["evento_accion_pendiente_id"] == event.id
    assert updated["contexto_accion_pendiente"]["tipo"] == (
        "PROBLEMA_INSCRIPCION_REPORTADO"
    )


def test_solo_propietario_puede_reportar_intento_de_inscripcion(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    waiting = wait_for_enrollment(client, request_case)
    login(client, "estudiante2@example.com", "clave-demo-2")

    response = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": waiting["version"],
            "resultado": "LOGRADA",
        },
    )

    assert response.status_code == 404


def test_reporte_de_inscripcion_y_evento_se_revierten_atomicamente(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    waiting = wait_for_enrollment(client, request_case)
    login(client, "estudiante1@example.com", "clave-demo-1")
    initial_events = db.scalar(select(func.count()).select_from(EventoSolicitud))

    def fail_event(*args, **kwargs):
        raise RuntimeError("fallo simulado al guardar el evento")

    monkeypatch.setattr(service, "guardar_evento", fail_event)
    response = client.post(
        f"/api/solicitudes/{waiting['id']}/resultado-inscripcion",
        json={
            "version": waiting["version"],
            "resultado": "PROBLEMA_PERSISTE",
            "detalle": "Este cambio debe revertirse por completo.",
        },
    )

    assert response.status_code == 500
    db.expire_all()
    persisted = db.get(Solicitud, waiting["id"])
    assert persisted.estado.value == "ESPERA_INSCRIPCION"
    assert persisted.version == waiting["version"]
    assert persisted.evento_accion_pendiente_id == waiting["evento_accion_pendiente_id"]
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == initial_events


def test_cerrar_exige_resultado_fuente_y_detalle(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/cierre",
        json={"version": request_case["version"]},
    )
    assert response.status_code == 422


def test_cierre_con_proveedor_revalida_contexto_critico(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    period = db.get(Periodo, request_case["periodo"]["id"])
    period.source_system = "BANNER_SIMULATOR"
    period.source_id = "SIM-2026-1"
    period.simulation_id = "tesis-demo-2026"
    db.commit()
    calls: dict[str, object] = {}

    def refresh_context(_db, request_model, *, critical):
        calls["refresh"] = (request_model.id, critical)
        return SimpleNamespace(value=object())

    monkeypatch.setattr(service, "refresh_academic_context", refresh_context)
    monkeypatch.setattr(
        service,
        "save_verification",
        lambda _db, request_model, *, purpose, context: calls.update(
            verification=(request_model.id, purpose, context)
        ),
    )

    response = client.post(
        f"/api/solicitudes/{request_case['id']}/cierre",
        json={
            "version": request_case["version"],
            "resultado": "NO_RESUELTA",
            "fuente_resultado": "COORDINADOR_MANUAL",
            "detalle": "Cierre manual después de revalidar el contexto.",
        },
    )

    assert response.status_code == 200, response.text
    assert calls["refresh"] == (request_case["id"], True)
    assert calls["verification"][1] == "CASE_CLOSE"


def test_resultado_desconocido_exige_sin_confirmacion(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/cierre",
        json={
            "version": request_case["version"],
            "resultado": "DESCONOCIDO",
            "fuente_resultado": "COORDINADOR_MANUAL",
            "detalle": "No fue posible confirmar el resultado.",
        },
    )
    assert response.status_code == 422
    assert "SIN_CONFIRMACION" in response.json()["detail"]


def test_cierre_manual_no_admite_fuente_banner(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/cierre",
        json={
            "version": request_case["version"],
            "resultado": "MATERIA_SOLICITADA",
            "fuente_resultado": "BANNER",
            "detalle": "No existe una integración que respalde esta fuente.",
        },
    )

    assert response.status_code == 422
    assert "integración futura" in response.json()["detail"]


def test_solicitud_cerrada_rechaza_interacciones(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    closed = close_as_coordinator(client, request_case)

    response = client.post(
        f"/api/solicitudes/{closed['id']}/gestiones",
        json={
            "version": closed["version"],
            "detalle": "No debe guardarse después del cierre.",
        },
    )
    assert response.status_code == 409
    assert "solo lectura" in response.json()["detail"]


def test_solicitud_cancelada_rechaza_interacciones(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    cancelled = client.post(
        f"/api/solicitudes/{request_case['id']}/cancelacion",
        json={
            "version": request_case["version"],
            "detalle": "Ya no necesito continuar con esta solicitud.",
        },
    ).json()

    response = client.post(
        f"/api/solicitudes/{cancelled['id']}/respuestas",
        json={
            "version": cancelled["version"],
            "detalle": "No debe aceptarse esta interacción.",
        },
    )
    assert response.status_code == 409
    assert "solo lectura" in response.json()["detail"]


def test_solo_coordinacion_puede_reabrir(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    closed = close_as_coordinator(client, request_case)
    login(client, "estudiante1@example.com", "clave-demo-1")

    response = client.post(
        f"/api/solicitudes/{closed['id']}/reapertura",
        json={
            "version": closed["version"],
            "detalle": "El estudiante no puede reabrir directamente.",
        },
    )
    assert response.status_code == 404


def test_reabrir_exige_justificacion_y_conserva_resultado_en_historial(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    closed = close_as_coordinator(client, request_case)

    invalid = client.post(
        f"/api/solicitudes/{closed['id']}/reapertura",
        json={"version": closed["version"], "detalle": ""},
    )
    assert invalid.status_code == 422

    response = client.post(
        f"/api/solicitudes/{closed['id']}/reapertura",
        json={
            "version": closed["version"],
            "detalle": "Apareció nueva información que requiere revisión.",
        },
    )
    assert response.status_code == 200
    reopened = response.json()
    assert reopened["estado"] == "EN_REVISION"
    assert reopened["resultado"] is None
    assert reopened["contexto_accion_pendiente"]["tipo"] == "CASO_REABIERTO"

    history = client.get(f"/api/solicitudes/{closed['id']}/eventos").json()
    reopening_event = next(event for event in history if event["tipo"] == "CASO_REABIERTO")
    assert "MATERIA_SOLICITADA" in reopening_event["detalle"]
    assert "COORDINADOR_MANUAL" in reopening_event["detalle"]


def test_version_obsoleta_produce_conflicto(
    client: TestClient,
    db: Session,
) -> None:
    created = create_as_student(client, db)
    taken = take_as_coordinator(client, created)

    response = client.post(
        f"/api/solicitudes/{taken['id']}/aclaraciones",
        json={
            "version": created["version"],
            "detalle": "Esta operación usa una versión que ya quedó obsoleta.",
        },
    )
    assert response.status_code == 409
    assert "modificada por otra operación" in response.json()["detail"]


def test_estudiante_no_recibe_eventos_internos(
    client: TestClient,
    db: Session,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    management = client.post(
        f"/api/solicitudes/{request_case['id']}/gestiones",
        json={
            "version": request_case["version"],
            "detalle": "Nota interna sobre una gestión externa.",
        },
    )
    assert management.status_code == 200
    coordinator_detail = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}"
    ).json()
    assert coordinator_detail["contexto_accion_pendiente"]["tipo"] == (
        "GESTION_REGISTRADA"
    )

    coordinator_history = client.get(
        f"/api/solicitudes/{request_case['id']}/eventos"
    ).json()
    assert any(event["tipo"] == "GESTION_REGISTRADA" for event in coordinator_history)

    login(client, "estudiante1@example.com", "clave-demo-1")
    student_history = client.get(
        f"/api/solicitudes/{request_case['id']}/eventos"
    ).json()
    assert all(event["visibilidad"] == "ESTUDIANTE" for event in student_history)
    assert all(event["tipo"] != "GESTION_REGISTRADA" for event in student_history)
    assert all(event["autor"]["nombre"] for event in student_history)
    student_detail = client.get(
        f"/api/solicitudes/{request_case['id']}"
    ).json()
    assert student_detail["evento_accion_pendiente_id"] is None
    assert student_detail["contexto_accion_pendiente"] is None


def test_accion_y_evento_se_revierten_atomicamente(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    request_case = take_as_coordinator(client, create_as_student(client, db))
    initial_events = db.scalar(select(func.count()).select_from(EventoSolicitud))

    def fail_event(*args, **kwargs):
        raise RuntimeError("fallo simulado al guardar el evento")

    monkeypatch.setattr(service, "guardar_evento", fail_event)
    response = client.post(
        f"/api/solicitudes/{request_case['id']}/aclaraciones",
        json={
            "version": request_case["version"],
            "detalle": "Este cambio debe revertirse completamente.",
        },
    )
    assert response.status_code == 500

    db.expire_all()
    persisted = db.get(Solicitud, request_case["id"])
    assert persisted.estado.value == "EN_REVISION"
    assert persisted.version == request_case["version"]
    assert persisted.evento_accion_pendiente_id is None
    assert db.scalar(select(func.count()).select_from(EventoSolicitud)) == initial_events


def test_cambio_generico_de_estado_no_es_publico(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")
    response = client.patch(
        f"/api/solicitudes/{request_case['id']}/estado",
        json={"estado": "EN_REVISION", "detalle": "Cambio directo"},
    )
    assert response.status_code == 404


def test_flujo_completo_cierre_y_reapertura(
    client: TestClient,
    db: Session,
) -> None:
    created = create_as_student(client, db)
    taken = take_as_coordinator(client, created)
    clarification = client.post(
        f"/api/solicitudes/{taken['id']}/aclaraciones",
        json={
            "version": taken["version"],
            "detalle": "Indica por qué necesitas cursar esta materia ahora.",
        },
    ).json()

    login(client, "estudiante1@example.com", "clave-demo-1")
    answered = client.post(
        f"/api/solicitudes/{taken['id']}/respuestas",
        json={
            "version": clarification["version"],
            "detalle": "La materia es necesaria para continuar la secuencia académica.",
        },
    ).json()

    login(client, "coord1@example.com", "clave-coord-1")
    managed = client.post(
        f"/api/solicitudes/{taken['id']}/gestiones",
        json={
            "version": answered["version"],
            "detalle": "Se revisó manualmente la disponibilidad de la sección.",
        },
    ).json()
    closed = close_as_coordinator(client, managed)

    assert closed["estado"] == "CERRADA"
    assert closed["acciones_disponibles"] == ["REABRIR"]
    assert closed["resultado"] == "MATERIA_SOLICITADA"

    reopened = client.post(
        f"/api/solicitudes/{taken['id']}/reapertura",
        json={
            "version": closed["version"],
            "detalle": "Se recibió información nueva que cambia la revisión.",
        },
    )
    assert reopened.status_code == 200
    assert reopened.json()["estado"] == "EN_REVISION"
    assert reopened.json()["resultado"] is None

    event_types = list(
        db.scalars(
            select(EventoSolicitud.tipo)
            .where(EventoSolicitud.solicitud_id == taken["id"])
            .order_by(EventoSolicitud.id)
        )
    )
    assert event_types == [
        "CREACION",
        "TOMA_CASO",
        "ACLARACION_SOLICITADA",
        "ACLARACION_RESPONDIDA",
        "GESTION_REGISTRADA",
        "CASO_CERRADO",
        "CASO_REABIERTO",
    ]
