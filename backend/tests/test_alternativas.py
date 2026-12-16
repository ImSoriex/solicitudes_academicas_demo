from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, inspect, select
from sqlalchemy.orm import Session

from app.academico.models import ContextoAcademico, HorarioSeccion, Inscripcion
from app.alternativas import service as alternativas_service
from app.alternativas.models import Alternativa, EstadoAlternativa
from app.auth.models import Estudiante, Usuario
from app.catalogo.models import Curso, Periodo, Seccion, UnidadAcademica
from app.core.db import engine
from app.demo.models import DemoRun
from app.notificaciones.models import Notificacion
from app.solicitudes.models import EventoSolicitud, Solicitud
from app.solicitudes import service as solicitudes_service
from tests.conftest import login
from tests.test_delegaciones import crear_colaborador, crear_delegacion_api
from tests.test_solicitudes import create_as_student, take_as_coordinator


def _periodo(db: Session) -> Periodo:
    return db.scalar(select(Periodo).where(Periodo.codigo == "P-DEMO"))


def _curso(db: Session, codigo: str = "CMP-1") -> Curso:
    return db.scalar(select(Curso).where(Curso.codigo == codigo))


def _crear_seccion(
    db: Session,
    *,
    nrc: str,
    componente: str,
    curso: Curso | None = None,
    periodo: Periodo | None = None,
    liga_nrc: str | None = None,
    liga_rel: str | None = None,
    activa: bool = True,
    corte: datetime | None = None,
) -> Seccion:
    corte = corte or datetime.now(timezone.utc) - timedelta(hours=1)
    seccion = Seccion(
        periodo_id=(periodo or _periodo(db)).id,
        curso_id=(curso or _curso(db)).id,
        nrc=nrc,
        componente=componente,
        cupo_publicado=24,
        inscritos=22,
        cupos_disponibles=2,
        liga_nrc=liga_nrc,
        liga_rel=liga_rel,
        fuente="BANNER_SINTETICO_PRUEBA",
        consultado_en=corte,
        activa=activa,
    )
    db.add(seccion)
    db.flush()
    return seccion


def _crear_par_ligado(
    db: Session,
    *,
    prefijo: str = "ALT",
    curso: Curso | None = None,
    periodo: Periodo | None = None,
    corte: datetime | None = None,
) -> tuple[Seccion, Seccion]:
    teoria = _crear_seccion(
        db,
        nrc=f"{prefijo}1",
        componente="TEORIA",
        curso=curso,
        periodo=periodo,
        liga_nrc=f"{prefijo}-T",
        liga_rel=f"{prefijo}-E",
        corte=corte,
    )
    ejercicio = _crear_seccion(
        db,
        nrc=f"{prefijo}2",
        componente="EJERCICIO",
        curso=curso,
        periodo=periodo,
        liga_nrc=f"{prefijo}-E",
        liga_rel=f"{prefijo}-T",
        corte=corte,
    )
    db.commit()
    return teoria, ejercicio


def _caso_tomado(
    client: TestClient,
    db: Session,
    *,
    estudiante: int = 1,
) -> dict:
    return take_as_coordinator(
        client,
        create_as_student(client, db, student=estudiante),
    )


def _datos_alternativa(
    caso: dict,
    secciones: list[Seccion],
    *,
    tipo: str = "MISMO_CURSO",
    gestion_previa: bool = False,
    explicacion: str = "Estas secciones forman una alternativa académica viable.",
) -> dict:
    return {
        "version": caso["version"],
        "tipo": tipo,
        "seccion_ids": [item.id for item in secciones],
        "explicacion": explicacion,
        "requiere_gestion_previa": gestion_previa,
    }


def _detalle_caso(client: TestClient, solicitud_id: int) -> dict:
    response = client.get(f"/api/coordinacion/solicitudes/{solicitud_id}")
    assert response.status_code == 200, response.text
    return response.json()


def _publicar(
    client: TestClient,
    caso: dict,
    secciones: list[Seccion],
    **opciones,
) -> dict:
    response = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(caso, secciones, **opciones),
    )
    assert response.status_code == 201, response.text
    return response.json()


def _agregar_horario(
    db: Session,
    seccion: Seccion,
    *,
    inicio: time,
    fin: time,
    corte: datetime,
) -> None:
    periodo = _periodo(db)
    db.add(
        HorarioSeccion(
            seccion_id=seccion.id,
            dia_semana=1,
            hora_inicio=inicio,
            hora_fin=fin,
            fecha_desde=periodo.fecha_inicio,
            fecha_hasta=periodo.fecha_fin,
            fuente="BANNER_SINTETICO_PRUEBA",
            consultado_en=corte,
        )
    )


def _agregar_contexto_con_inscripcion(
    db: Session,
    *,
    corte: datetime,
) -> Seccion:
    estudiante_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "estudiante1@example.com")
    )
    periodo = _periodo(db)
    inscrita = db.scalar(
        select(Seccion).where(
            Seccion.periodo_id == periodo.id,
            Seccion.nrc == "1001",
        )
    )
    inscrita.fuente = "BANNER_SINTETICO_PRUEBA"
    inscrita.consultado_en = corte
    db.add_all(
        [
            ContextoAcademico(
                estudiante_id=estudiante_id,
                periodo_id=periodo.id,
                programas=["Programa sintético"],
                creditos_aprobados=40,
                creditos_inscritos=4,
                resumen_avance="Contexto sintético para pruebas.",
                fuente="BANNER_SINTETICO_PRUEBA",
                consultado_en=corte,
                inscripciones_completas=True,
            ),
            Inscripcion(
                estudiante_id=estudiante_id,
                seccion_id=inscrita.id,
                estado_banner="INSCRITO",
                es_activa=True,
                fuente="BANNER_SINTETICO_PRUEBA",
                consultado_en=corte,
            ),
        ]
    )
    _agregar_horario(
        db,
        inscrita,
        inicio=time(9),
        fin=time(10),
        corte=corte,
    )
    db.commit()
    return inscrita


def test_migracion_creo_alternativas_y_referencia_de_inscripcion() -> None:
    inspector = inspect(engine)
    assert {"alternativa", "alternativa_seccion"}.issubset(
        set(inspector.get_table_names())
    )
    columnas_alternativa = {
        item["name"] for item in inspector.get_columns("alternativa")
    }
    assert {
        "solicitud_id",
        "propuesta_por",
        "tipo",
        "estado",
        "advertencias",
        "fuente_contexto",
        "corte_contexto_en",
        "cobertura_contexto",
    }.issubset(columnas_alternativa)
    columnas_solicitud = {
        item["name"] for item in inspector.get_columns("solicitud")
    }
    assert "alternativa_inscripcion_id" in columnas_solicitud


def test_previsualizacion_comparte_validador_y_exige_ligadura_completa(
    client: TestClient,
    db: Session,
) -> None:
    corte = datetime.now(timezone.utc) - timedelta(hours=1)
    teoria, ejercicio = _crear_par_ligado(db, corte=corte)
    _agregar_horario(
        db,
        teoria,
        inicio=time(10),
        fin=time(11, 25),
        corte=corte,
    )
    _agregar_horario(
        db,
        ejercicio,
        inicio=time(12),
        fin=time(13, 25),
        corte=corte,
    )
    db.commit()
    caso = _caso_tomado(client, db)

    valida = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )
    incompleta = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria]),
    )
    publicacion_invalida = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(caso, [teoria]),
    )
    publicacion_valida = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )

    assert valida.status_code == 200, valida.text
    assert valida.json()["valida"] is True
    assert valida.json()["secciones"][0]["horarios"][0] == {
        "dia_semana": 1,
        "hora_inicio": "10:00:00",
        "hora_fin": "11:25:00",
        "fecha_desde": "2026-08-17",
        "fecha_hasta": "2026-12-18",
    }
    assert incompleta.status_code == 200, incompleta.text
    assert incompleta.json()["valida"] is False
    assert "ligadura" in " ".join(incompleta.json()["errores"])
    assert publicacion_invalida.status_code == 422
    assert publicacion_invalida.json()["detail"]["errores"] == incompleta.json()[
        "errores"
    ]
    assert publicacion_valida.status_code == 201, publicacion_valida.text
    assert publicacion_valida.json()["componentes"][1]["seccion"]["horarios"][0][
        "hora_inicio"
    ] == "12:00:00"


def test_datos_obsoletos_exigen_confirmacion_manual_y_la_auditan(
    client: TestClient,
    db: Session,
) -> None:
    corte = datetime.now(timezone.utc) - timedelta(hours=100)
    teoria, ejercicio = _crear_par_ligado(
        db,
        prefijo="OLD",
        corte=corte,
    )
    _agregar_contexto_con_inscripcion(db, corte=corte)
    caso = _caso_tomado(client, db)
    payload = _datos_alternativa(caso, [teoria, ejercicio])

    preview = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=payload,
    )
    assert preview.status_code == 200, preview.text
    assert preview.json()["valida"] is True
    assert preview.json()["requiere_confirmacion_datos"] is True

    blocked = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=payload,
    )
    assert blocked.status_code == 422
    assert "confirma" in blocked.json()["detail"]

    payload["confirmo_datos_obsoletos"] = True
    published = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=payload,
    )
    assert published.status_code == 201, published.text
    alternativa = published.json()
    assert alternativa["datos_obsoletos_confirmados"] is True
    assert alternativa["datos_obsoletos_confirmados_por_id"] is not None
    assert alternativa["datos_obsoletos_confirmados_en"] is not None
    evento = db.scalar(
        select(EventoSolicitud).where(
            EventoSolicitud.solicitud_id == caso["id"],
            EventoSolicitud.tipo == "ALTERNATIVA_PROPUESTA",
        )
    )
    assert "confirmó manualmente la revisión" in evento.detalle


def test_validador_bloquea_duplicados_componentes_ambito_e_inactividad(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="VAL")
    teoria_extra = _crear_seccion(
        db,
        nrc="VAL3",
        componente="TEORIA",
    )
    inactiva = _crear_seccion(
        db,
        nrc="VAL4",
        componente="LABORATORIO",
        activa=False,
    )
    db.commit()
    caso = _caso_tomado(client, db)

    scenarios = [
        ([teoria, teoria], "repetir una sección"),
        ([teoria, ejercicio, teoria_extra], "una sección por componente"),
        ([teoria, ejercicio, inactiva], "están inactivas"),
    ]
    for secciones, texto in scenarios:
        response = client.post(
            f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
            json=_datos_alternativa(caso, secciones),
        )
        assert response.status_code == 200, response.text
        assert response.json()["valida"] is False
        assert texto in " ".join(response.json()["errores"])

    externa = db.scalar(select(Seccion).where(Seccion.nrc == "2001"))
    mismo_curso = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [externa]),
    )
    otro_con_solicitado = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria], tipo="OTRO_CURSO"),
    )
    assert "mismo curso" in " ".join(mismo_curso.json()["errores"])
    assert "curso solicitado" in " ".join(otro_con_solicitado.json()["errores"])

    otro_periodo = Periodo(
        codigo="P-OTRO",
        nombre="Otro periodo",
        fecha_inicio=date(2027, 1, 1),
        fecha_fin=date(2027, 5, 31),
    )
    db.add(otro_periodo)
    db.flush()
    fuera_periodo = _crear_seccion(
        db,
        nrc="VAL5",
        componente="TEORIA",
        periodo=otro_periodo,
    )
    db.commit()
    response = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [fuera_periodo]),
    )
    assert "periodo de la solicitud" in " ".join(response.json()["errores"])


def test_cruce_es_advertencia_no_bloqueo_y_horarios_contiguos_no_chocan(
    client: TestClient,
    db: Session,
) -> None:
    corte = datetime.now(timezone.utc) - timedelta(hours=1)
    conflicto, complemento = _crear_par_ligado(
        db,
        prefijo="CHO",
        corte=corte,
    )
    contigua = _crear_seccion(
        db,
        nrc="LIB1",
        componente="TEORIA",
        corte=corte,
    )
    _agregar_contexto_con_inscripcion(db, corte=corte)
    _agregar_horario(
        db,
        conflicto,
        inicio=time(9, 30),
        fin=time(10, 30),
        corte=corte,
    )
    _agregar_horario(
        db,
        complemento,
        inicio=time(11),
        fin=time(12),
        corte=corte,
    )
    _agregar_horario(
        db,
        contigua,
        inicio=time(10),
        fin=time(11),
        corte=corte,
    )
    db.commit()
    caso = _caso_tomado(client, db)

    con_cruce = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [conflicto, complemento]),
    ).json()
    sin_cruce = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [contigua]),
    ).json()

    assert con_cruce["valida"] is True
    assert "se cruza" in " ".join(con_cruce["advertencias"])
    assert con_cruce["fuente_contexto"] == "BANNER_SINTETICO_PRUEBA"
    assert con_cruce["cobertura_contexto"] == "COMPLETA"
    assert sin_cruce["valida"] is True
    assert "se cruza" not in " ".join(sin_cruce["advertencias"])


def test_publicar_guarda_fotografia_y_sustituye_la_propuesta_pendiente(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="PUB")
    caso = _caso_tomado(client, db)
    preview = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    ).json()

    primera = _publicar(client, caso, [teoria, ejercicio])
    caso_actual = _detalle_caso(client, caso["id"])
    segunda = _publicar(
        client,
        caso_actual,
        [teoria, ejercicio],
        explicacion="Esta propuesta actualiza y reemplaza la alternativa anterior.",
    )

    db.expire_all()
    primera_db = db.get(Alternativa, primera["id"])
    segunda_db = db.get(Alternativa, segunda["id"])
    solicitud = db.get(Solicitud, caso["id"])
    assert primera_db.estado == EstadoAlternativa.SUPERADA
    assert primera_db.superado_en is not None
    assert segunda_db.estado == EstadoAlternativa.PENDIENTE
    assert segunda_db.advertencias == preview["advertencias"]
    assert solicitud.estado.value == "ESPERA_ESTUDIANTE"
    assert solicitud.accion_pendiente.value == "ESTUDIANTE_RESPONDER_ALTERNATIVA"
    assert db.scalar(
        select(func.count())
        .select_from(Alternativa)
        .where(
            Alternativa.solicitud_id == caso["id"],
            Alternativa.estado == EstadoAlternativa.PENDIENTE,
        )
    ) == 1
    assert db.scalar(
        select(func.count())
        .select_from(Notificacion)
        .where(Notificacion.solicitud_id == caso["id"])
    ) >= 2


def test_publicar_revalida_secciones_y_contexto_del_proveedor(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    period = _periodo(db)
    period.source_system = "BANNER_SIMULATOR"
    period.source_id = "SIM-2026-1"
    period.simulation_id = "tesis-demo-2026"
    db.commit()
    caso = _caso_tomado(client, db)
    teoria, ejercicio = _crear_par_ligado(db, prefijo="LIVE")
    calls: dict[str, object] = {}

    def refresh_sections(_db, sections, *, critical):
        calls["sections"] = [item.id for item in sections]
        calls["sections_critical"] = critical
        return sections

    def refresh_context(_db, request_case, *, critical):
        calls["request"] = request_case.id
        calls["context_critical"] = critical
        return SimpleNamespace(value=object())

    def save_verification(_db, request_case, *, purpose, context):
        calls["verification"] = (request_case.id, purpose, context)

    monkeypatch.setattr(alternativas_service, "refresh_sections", refresh_sections)
    monkeypatch.setattr(
        alternativas_service,
        "refresh_academic_context",
        refresh_context,
    )
    monkeypatch.setattr(
        alternativas_service,
        "save_verification",
        save_verification,
    )

    published = _publicar(client, caso, [teoria, ejercicio])

    assert set(calls["sections"]) == {teoria.id, ejercicio.id}
    assert calls["sections_critical"] is True
    assert calls["request"] == caso["id"]
    assert calls["context_critical"] is True
    assert calls["verification"][1] == "ALTERNATIVE_PUBLICATION"
    assert published["estado"] == "PENDIENTE"


def test_alternativa_no_puede_repetir_la_combinacion_solicitada(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="MISMA")
    login(client, "estudiante1@example.com", "clave-demo-1")
    data = {
        "periodo_id": teoria.periodo_id,
        "cursos": [{
            "curso_id": teoria.curso_id,
            "seccion_preferida_ids": [teoria.id, ejercicio.id],
            "explicacion": "Necesito esta combinación ligada para continuar.",
        }],
    }
    creada = client.post("/api/solicitudes", json=data)
    assert creada.status_code == 201, creada.text
    caso = take_as_coordinator(client, creada.json()[0])

    preview = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )
    publicacion = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )

    assert preview.status_code == 200, preview.text
    assert preview.json()["valida"] is False
    assert "repite exactamente" in " ".join(preview.json()["errores"])
    assert publicacion.status_code == 422


def test_respuesta_exige_propietario_version_y_motivo_de_rechazo(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="REJ")
    caso = _caso_tomado(client, db)
    alternativa = _publicar(client, caso, [teoria, ejercicio])

    login(client, "estudiante2@example.com", "clave-demo-2")
    ajena = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"] + 1,
            "decision": "RECHAZAR",
            "explicacion": "No sirve para mi horario.",
        },
    )
    assert ajena.status_code == 404

    login(client, "estudiante1@example.com", "clave-demo-1")
    obsoleta = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"],
            "decision": "RECHAZAR",
            "explicacion": "No sirve para mi horario.",
        },
    )
    sin_motivo = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"] + 1,
            "decision": "RECHAZAR",
            "explicacion": "",
        },
    )
    rechazo = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"] + 1,
            "decision": "RECHAZAR",
            "explicacion": "Se cruza con una actividad externa inamovible.",
        },
    )

    assert obsoleta.status_code == 409
    assert sin_motivo.status_code == 422
    assert rechazo.status_code == 200, rechazo.text
    assert rechazo.json()["estado"] == "RECHAZADA"
    assert rechazo.json()["respuesta_estudiante"].startswith("Se cruza")
    db.expire_all()
    solicitud = db.get(Solicitud, caso["id"])
    assert solicitud.estado.value == "EN_REVISION"
    assert solicitud.accion_pendiente.value == "COORDINACION_REVISAR"
    assert solicitud.alternativa_inscripcion_id is None


def test_aceptar_primera_alternativa_demo_avanza_perdida_de_cupo(
    client: TestClient,
    db: Session,
    monkeypatch,
) -> None:
    period = _periodo(db)
    period.source_system = "BANNER_SIMULATOR"
    period.source_id = "SIM-2026-1"
    period.simulation_id = "tesis-demo-2026"
    unit = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    course = Curso(
        codigo="CMP-1002",
        nombre="Programación en Python +Ej",
        unidad_id=unit.id,
    )
    db.add(course)
    db.flush()
    theory, exercise = _crear_par_ligado(
        db,
        prefijo="SCENARIO",
        curso=course,
        periodo=period,
    )
    theory.data_context = {"component": "T", "component_index": 2}
    exercise.data_context = {"component": "J", "component_index": 2}
    requested_theory, requested_exercise = _crear_par_ligado(
        db,
        prefijo="SCENARIO-REQUESTED",
        curso=course,
        periodo=period,
    )
    requested_theory.data_context = {"component": "T", "component_index": 1}
    requested_exercise.data_context = {"component": "J", "component_index": 1}
    db.commit()

    case = take_as_coordinator(
        client,
        create_as_student(client, db, course_code="CMP-1002"),
    )
    student = db.scalar(
        select(Estudiante).join(Usuario).where(
            Usuario.email == "estudiante1@example.com"
        )
    )
    run = DemoRun(
        id="SCENARIO-APP-RUN",
        usuario_id=student.usuario_id,
        estudiante_id=student.id,
        estado="ACTIVE",
    )
    db.add(run)
    request_model = db.get(Solicitud, case["id"])
    request_model.demo_run_id = run.id
    request_model.secciones_preferidas = [requested_theory, requested_exercise]
    request_model.seccion_preferida_id = requested_theory.id
    db.commit()

    monkeypatch.setattr(alternativas_service.settings, "demo_mode", True)
    monkeypatch.setattr(
        alternativas_service,
        "refresh_sections",
        lambda _db, sections, *, critical: sections,
    )
    monkeypatch.setattr(
        alternativas_service,
        "refresh_academic_context",
        lambda *_args, **_kwargs: SimpleNamespace(value=object()),
    )
    monkeypatch.setattr(
        alternativas_service,
        "save_verification",
        lambda *_args, **_kwargs: None,
    )
    calls: list[dict] = []

    class ScenarioPort:
        def advance_scenario(self, **kwargs):
            calls.append(kwargs)
            return SimpleNamespace(
                demo_run_id=kwargs["demo_run_id"],
                transition=kwargs["transition"],
                applied=True,
                result={},
            )

    monkeypatch.setattr(
        alternativas_service,
        "get_scenario_simulation_port",
        lambda: ScenarioPort(),
    )
    alternative = _publicar(client, case, [theory, exercise])
    login(client, "estudiante1@example.com", "clave-demo-1")

    accepted = client.post(
        f"/api/alternativas/{alternative['id']}/respuesta",
        json={
            "version": case["version"] + 1,
            "decision": "ACEPTAR",
            "explicacion": "La primera alternativa me sirve.",
        },
    )

    assert accepted.status_code == 200, accepted.text
    assert len(calls) == 1
    assert calls[0]["demo_run_id"] == run.id
    assert calls[0]["transition"] == "OCCUPY_LINKED_LAST_SEAT"
    assert str(alternative["id"]) in calls[0]["idempotency_key"]


@pytest.mark.parametrize(
    ("tipo", "curso_codigo", "resultado_esperado"),
    [
        ("MISMO_CURSO", "CMP-1", "MATERIA_SOLICITADA"),
        ("OTRO_CURSO", "EXT-1", "OTRA_MATERIA"),
    ],
)
def test_aceptar_no_inscribe_y_el_resultado_distingue_el_tipo_de_alternativa(
    client: TestClient,
    db: Session,
    tipo: str,
    curso_codigo: str,
    resultado_esperado: str,
) -> None:
    seccion = _crear_seccion(
        db,
        nrc=f"ACE-{tipo}",
        componente="TEORIA",
        curso=_curso(db, curso_codigo),
    )
    db.commit()
    caso = _caso_tomado(client, db)
    alternativa = _publicar(client, caso, [seccion], tipo=tipo)
    version_publicada = caso["version"] + 1

    login(client, "estudiante1@example.com", "clave-demo-1")
    aceptacion = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": version_publicada,
            "decision": "ACEPTAR",
            "explicacion": "La alternativa sí me sirve.",
        },
    )
    assert aceptacion.status_code == 200, aceptacion.text
    assert aceptacion.json()["estado"] == "ACEPTADA"
    solicitud = client.get(f"/api/solicitudes/{caso['id']}").json()
    assert solicitud["estado"] == "ESPERA_INSCRIPCION"
    assert solicitud["resultado"] is None
    assert solicitud["alternativa_inscripcion_id"] == alternativa["id"]

    resultado = client.post(
        f"/api/solicitudes/{caso['id']}/resultado-inscripcion",
        json={
            "version": solicitud["version"],
            "resultado": "LOGRADA",
            "detalle": "La inscripción sintética fue reportada como lograda.",
        },
    )
    assert resultado.status_code == 200, resultado.text
    assert resultado.json()["estado"] == "CERRADA"
    assert resultado.json()["resultado"] == resultado_esperado
    assert resultado.json()["alternativa_inscripcion_id"] is None
    db.expire_all()
    assert db.get(Alternativa, alternativa["id"]).estado == EstadoAlternativa.ACEPTADA


def test_gestion_previa_y_retiro_conservan_un_flujo_explicito(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="GES")
    caso = _caso_tomado(client, db)
    alternativa = _publicar(
        client,
        caso,
        [teoria, ejercicio],
        gestion_previa=True,
    )

    login(client, "estudiante1@example.com", "clave-demo-1")
    aceptacion = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"] + 1,
            "decision": "ACEPTAR",
            "explicacion": "Acepto mientras coordinación realiza la gestión.",
        },
    )
    assert aceptacion.status_code == 200, aceptacion.text
    solicitud = client.get(f"/api/solicitudes/{caso['id']}").json()
    assert solicitud["estado"] == "ESPERA_GESTION"
    assert solicitud["accion_pendiente"] == "COORDINACION_GESTIONAR"
    assert solicitud["resultado"] is None

    # Un caso distinto demuestra que coordinación puede retirar mientras la
    # propuesta todavía espera respuesta del estudiante.
    segundo_caso = _caso_tomado(client, db, estudiante=2)
    segunda = _publicar(client, segundo_caso, [teoria, ejercicio])
    version_pendiente = segundo_caso["version"] + 1
    retiro = client.post(
        f"/api/alternativas/{segunda['id']}/retiro",
        json={
            "version": version_pendiente,
            "detalle": "La disponibilidad cambió antes de recibir respuesta.",
        },
    )
    assert retiro.status_code == 200, retiro.text
    assert retiro.json()["estado"] == "RETIRADA"
    db.expire_all()
    solicitud_retirada = db.get(Solicitud, segundo_caso["id"])
    assert solicitud_retirada.estado.value == "EN_REVISION"
    assert solicitud_retirada.accion_pendiente.value == "COORDINACION_REVISAR"
    tipos = list(
        db.scalars(
            select(EventoSolicitud.tipo)
            .where(EventoSolicitud.solicitud_id == segundo_caso["id"])
            .order_by(EventoSolicitud.id)
        )
    )
    assert tipos[-2:] == ["ALTERNATIVA_PROPUESTA", "ALTERNATIVA_RETIRADA"]


def test_alternativas_respetan_responsable_y_aislamiento_de_unidad(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="SEG")
    caso = _caso_tomado(client, db)

    login(client, "coord2@example.com", "clave-coord-2")
    preview_ajeno = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )
    lista_ajena = client.get(
        f"/api/solicitudes/{caso['id']}/alternativas"
    )
    assert preview_ajeno.status_code == 404
    assert lista_ajena.status_code == 404

    login(client, "coord1@example.com", "clave-coord-1")
    publicada = _publicar(client, caso, [teoria, ejercicio])
    login(client, "estudiante1@example.com", "clave-demo-1")
    lista_propietaria = client.get(
        f"/api/solicitudes/{caso['id']}/alternativas"
    )
    assert lista_propietaria.status_code == 200, lista_propietaria.text
    assert [item["id"] for item in lista_propietaria.json()] == [publicada["id"]]


def test_colaborador_asignado_puede_proponer_solo_con_potestad_explicita(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="COL")
    caso = _caso_tomado(client, db)
    colaborador = crear_colaborador(db)
    crear_delegacion_api(
        client,
        db,
        colaborador,
        ["VER_CASOS", "PROPONER_ALTERNATIVA"],
    )
    asignacion = client.post(
        f"/api/solicitudes/{caso['id']}/asignacion",
        json={"version": caso["version"], "responsable_id": colaborador.id},
    )
    assert asignacion.status_code == 200, asignacion.text

    login(client, colaborador.email, "clave-colaborador")
    preview = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas/previsualizacion",
        json=_datos_alternativa(asignacion.json(), [teoria, ejercicio]),
    )
    publicada = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(asignacion.json(), [teoria, ejercicio]),
    )

    assert preview.status_code == 200, preview.text
    assert preview.json()["valida"] is True
    assert publicada.status_code == 201, publicada.text
    assert publicada.json()["propuesta_por"] == colaborador.id


def test_fallo_de_notificacion_revierte_alternativa_evento_y_caso(
    client: TestClient,
    db: Session,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="RBK")
    caso = _caso_tomado(client, db)
    eventos_antes = db.scalar(
        select(func.count())
        .select_from(EventoSolicitud)
        .where(EventoSolicitud.solicitud_id == caso["id"])
    )

    def fallar_notificaciones(*_args, **_kwargs):
        raise RuntimeError("fallo sintético al crear notificaciones")

    monkeypatch.setattr(
        solicitudes_service,
        "crear_notificaciones_para_evento",
        fallar_notificaciones,
    )
    response = client.post(
        f"/api/solicitudes/{caso['id']}/alternativas",
        json=_datos_alternativa(caso, [teoria, ejercicio]),
    )

    assert response.status_code == 500
    db.rollback()
    db.expire_all()
    solicitud = db.get(Solicitud, caso["id"])
    assert solicitud.estado.value == "EN_REVISION"
    assert solicitud.version == caso["version"]
    assert db.scalar(
        select(func.count())
        .select_from(Alternativa)
        .where(Alternativa.solicitud_id == caso["id"])
    ) == 0
    assert db.scalar(
        select(func.count())
        .select_from(EventoSolicitud)
        .where(EventoSolicitud.solicitud_id == caso["id"])
    ) == eventos_antes


def test_problema_de_inscripcion_supera_el_intento_y_permite_nueva_revision(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="FAL")
    caso = _caso_tomado(client, db)
    alternativa = _publicar(client, caso, [teoria, ejercicio])
    login(client, "estudiante1@example.com", "clave-demo-1")
    aceptada = client.post(
        f"/api/alternativas/{alternativa['id']}/respuesta",
        json={
            "version": caso["version"] + 1,
            "decision": "ACEPTAR",
            "explicacion": "Intentaré esta combinación.",
        },
    )
    assert aceptada.status_code == 200, aceptada.text
    solicitud = client.get(f"/api/solicitudes/{caso['id']}").json()

    problema = client.post(
        f"/api/solicitudes/{caso['id']}/resultado-inscripcion",
        json={
            "version": solicitud["version"],
            "resultado": "PROBLEMA_PERSISTE",
            "detalle": "Banner sintético continuó mostrando falta de cupo.",
        },
    )

    assert problema.status_code == 200, problema.text
    assert problema.json()["estado"] == "EN_REVISION"
    assert problema.json()["accion_pendiente"] == "COORDINACION_REVISAR"
    assert problema.json()["alternativa_inscripcion_id"] is None
    db.expire_all()
    alternativa_db = db.get(Alternativa, alternativa["id"])
    assert alternativa_db.estado == EstadoAlternativa.SUPERADA
    assert alternativa_db.superado_en is not None


def test_cancelar_retira_una_propuesta_que_aun_esperaba_respuesta(
    client: TestClient,
    db: Session,
) -> None:
    teoria, ejercicio = _crear_par_ligado(db, prefijo="CAN")
    caso = _caso_tomado(client, db)
    alternativa = _publicar(client, caso, [teoria, ejercicio])
    login(client, "estudiante1@example.com", "clave-demo-1")

    cancelacion = client.post(
        f"/api/solicitudes/{caso['id']}/cancelacion",
        json={
            "version": caso["version"] + 1,
            "detalle": "Ya no necesito continuar con esta solicitud.",
        },
    )

    assert cancelacion.status_code == 200, cancelacion.text
    assert cancelacion.json()["estado"] == "CANCELADA"
    db.expire_all()
    alternativa_db = db.get(Alternativa, alternativa["id"])
    assert alternativa_db.estado == EstadoAlternativa.RETIRADA
    assert alternativa_db.retirado_en is not None
