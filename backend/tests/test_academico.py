from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import inspect, select
from sqlalchemy.orm import Session

from app.academico.banner_aulas import importar_capacidades_aulas
from app.academico.conflicts import BloqueComparable, bloques_se_cruzan
from app.academico.linkages import ligaduras_faltantes
from app.academico.models import (
    ContextoAcademico,
    HorarioSeccion,
    Inscripcion,
    ObservacionSeccion,
)
from app.academico.normalization import normalizar_dias, normalizar_hora
from app.auth.models import Usuario
from app.catalogo.models import Curso, Periodo, Seccion
from app.core.db import engine
from tests.conftest import login
from tests.test_solicitudes import create_as_student


def test_migracion_creo_apoyo_academico_y_campos_de_ligadura() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    assert {
        "horario_seccion",
        "inscripcion",
        "contexto_academico",
        "observacion_seccion",
    }.issubset(tables)
    section_columns = {
        column["name"] for column in inspector.get_columns("seccion")
    }
    assert {
        "cupos_disponibles",
        "capacidad_fisica",
        "liga_nrc",
        "liga_rel",
        "fuente",
        "consultado_en",
    }.issubset(section_columns)
    observation_columns = {
        column["name"] for column in inspector.get_columns("observacion_seccion")
    }
    assert "capacidad_fisica" in observation_columns


def test_importa_capacidad_fisica_y_cupo_como_conceptos_distintos(
    db: Session,
    tmp_path,
) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(
        [
            "Crs.",
            "Num.",
            "NRC",
            "Tip. Hora.",
            "Capac.",
            "Cupo",
            "Reg.",
            "Disp.",
            "Liga NRC",
            "Liga Rel",
        ]
    )
    sheet.append(
        ["CMP", 1, "1001", "Teoría", 30, 20, 22, -2, "DZ", "DY"]
    )
    path = tmp_path / "aulas.xlsx"
    workbook.save(path)
    period = db.scalar(select(Periodo))
    course = db.scalar(select(Curso).where(Curso.codigo == "CMP-1"))

    result = importar_capacidades_aulas(
        db,
        path=path,
        periodo_id=period.id,
        unidad_id=course.unidad_id,
        fuente="ARCHIVO_PRUEBA",
    )
    db.commit()

    section = db.scalar(
        select(Seccion).where(Seccion.curso_id == course.id)
    )
    observation = db.scalar(
        select(ObservacionSeccion).where(
            ObservacionSeccion.seccion_id == section.id
        )
    )
    assert result.secciones_actualizadas == 1
    assert section.capacidad_fisica == 30
    assert section.cupo_publicado == 20
    assert section.inscritos == 22
    assert section.cupos_disponibles == -2
    assert section.liga_nrc == "DZ"
    assert section.liga_rel == "DY"
    assert observation.capacidad_fisica == 30
    assert observation.cupo_publicado == 20


def test_normaliza_dias_compuestos_y_horas_banner() -> None:
    assert normalizar_dias("MW") == [1, 3]
    assert normalizar_dias("TR") == [2, 4]
    assert normalizar_dias(None) == []
    assert normalizar_hora(700) == time(7, 0)
    assert normalizar_hora("13:30") == time(13, 30)
    assert normalizar_hora(0) is None
    assert normalizar_hora(1) is None
    with pytest.raises(ValueError):
        normalizar_dias("MX")
    with pytest.raises(ValueError):
        normalizar_hora(2460)


def _block(
    *,
    day: int = 1,
    start: time = time(9),
    end: time = time(10),
    date_from: date = date(2026, 8, 17),
    date_to: date = date(2026, 12, 18),
) -> BloqueComparable:
    return BloqueComparable(day, start, end, date_from, date_to)


def test_cruce_exige_dia_vigencia_y_solapamiento_estricto() -> None:
    base = _block()
    assert bloques_se_cruzan(
        base,
        _block(start=time(9, 30), end=time(10, 30)),
    )
    assert not bloques_se_cruzan(
        base,
        _block(start=time(10), end=time(11)),
    )
    assert not bloques_se_cruzan(base, _block(day=2))
    assert not bloques_se_cruzan(
        base,
        _block(
            date_from=date(2027, 1, 1),
            date_to=date(2027, 2, 1),
        ),
    )


def test_ligadura_admite_codigos_compartidos_y_exige_el_requerido() -> None:
    theory = Seccion(liga_nrc="DEMO-T", liga_rel="DEMO-J")
    exercise_a = Seccion(liga_nrc="DEMO-J", liga_rel="DEMO-T")
    exercise_b = Seccion(liga_nrc="DEMO-J", liga_rel="DEMO-T")

    assert ligaduras_faltantes([theory]) == ["DEMO-J"]
    assert ligaduras_faltantes([exercise_a]) == ["DEMO-T"]
    assert ligaduras_faltantes([theory, exercise_a]) == []
    assert ligaduras_faltantes([theory, exercise_b]) == []


def _add_academic_snapshot(
    db: Session,
    *,
    complete: bool = True,
    stale: bool = False,
    with_schedule: bool = True,
) -> tuple[int, Seccion]:
    student_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "estudiante1@example.com")
    )
    period = db.scalar(select(Periodo))
    course = db.scalar(select(Curso).where(Curso.codigo == "CMP-1"))
    section = db.scalar(
        select(Seccion).where(
            Seccion.periodo_id == period.id,
            Seccion.curso_id == course.id,
        )
    )
    cutoff = datetime.now(timezone.utc) - (
        timedelta(days=10) if stale else timedelta(hours=1)
    )
    section.liga_nrc = "DEMO-T"
    section.liga_rel = None
    section.cupos_disponibles = 2
    section.fuente = "FUENTE_PRUEBA"
    section.consultado_en = cutoff
    db.add(
        ContextoAcademico(
            estudiante_id=student_id,
            periodo_id=period.id,
            programas=["Programa sintético"],
            creditos_aprobados=40,
            creditos_inscritos=4,
            resumen_avance="Resumen sintético sin calificaciones.",
            fuente="FUENTE_PRUEBA",
            consultado_en=cutoff,
            inscripciones_completas=complete,
        )
    )
    db.add(
        Inscripcion(
            estudiante_id=student_id,
            seccion_id=section.id,
            estado_banner="INSCRITO",
            es_activa=True,
            fuente="FUENTE_PRUEBA",
            consultado_en=cutoff,
        )
    )
    if with_schedule:
        db.add(
            HorarioSeccion(
                seccion_id=section.id,
                dia_semana=1,
                hora_inicio=time(9),
                hora_fin=time(10, 20),
                fecha_desde=period.fecha_inicio,
                fecha_hasta=period.fecha_fin,
                fuente="FUENTE_PRUEBA",
                consultado_en=cutoff,
            )
        )
    db.commit()
    return student_id, section


def test_coordinacion_consulta_horario_con_fuente_corte_y_cobertura(
    client: TestClient,
    db: Session,
) -> None:
    _, section = _add_academic_snapshot(db)
    request_case = create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")

    response = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}/contexto-academico"
    )

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["estado_cobertura"] == "COMPLETA"
    assert payload["contexto"]["fuente"] == "FUENTE_PRUEBA"
    assert payload["contexto"]["inscripciones_completas"] is True
    assert payload["datos_obsoletos"] is False
    assert len(payload["inscripciones"]) == 1
    enrollment = payload["inscripciones"][0]
    assert enrollment["seccion"]["id"] == section.id
    assert enrollment["seccion"]["liga_nrc"] == "DEMO-T"
    assert enrollment["seccion"]["horarios"][0]["dia_semana"] == 1


def test_contexto_parcial_antiguo_y_sin_bloques_advierte_incertidumbre(
    client: TestClient,
    db: Session,
) -> None:
    _add_academic_snapshot(
        db,
        complete=False,
        stale=True,
        with_schedule=False,
    )
    request_case = create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")

    payload = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}/contexto-academico"
    ).json()

    assert payload["estado_cobertura"] == "INCOMPLETA"
    assert payload["datos_obsoletos"] is True
    warning_text = " ".join(payload["advertencias"])
    assert "parcial" in warning_text
    assert "antigüedad" in warning_text
    assert "compatibilidad es desconocida" in warning_text


def test_sin_contexto_no_afirma_que_el_horario_este_libre(
    client: TestClient,
    db: Session,
) -> None:
    request_case = create_as_student(client, db)
    login(client, "coord1@example.com", "clave-coord-1")

    response = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}/contexto-academico"
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["estado_cobertura"] == "SIN_DATOS"
    assert payload["inscripciones"] == []
    assert "No se puede concluir" in payload["advertencias"][0]


def test_contexto_academico_respeta_el_alcance_de_unidad(
    client: TestClient,
    db: Session,
) -> None:
    _add_academic_snapshot(db)
    request_case = create_as_student(client, db)
    login(client, "coord2@example.com", "clave-coord-2")

    response = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}/contexto-academico"
    )

    assert response.status_code == 404

    login(client, "estudiante1@example.com", "clave-demo-1")
    own_response = client.get(
        f"/api/coordinacion/solicitudes/{request_case['id']}/contexto-academico"
    )
    assert own_response.status_code == 404
