from __future__ import annotations

import csv
import hashlib
import io
import zipfile
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.alternativas.models import Alternativa, EstadoAlternativa, TipoAlternativa
from app.analitica.models import (
    EstadoExportacion,
    ExportacionReporte,
    PermisoGlobal,
    PermisoGlobalUsuario,
)
from app.auth.models import Usuario
from app.catalogo.models import Colegio, Curso, Periodo, UnidadAcademica
from app.core.security import hash_password
from app.notificaciones.models import Notificacion
from app.solicitudes.models import (
    EstadoSolicitud,
    EventoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
    Solicitud,
    VisibilidadEvento,
)
from tests.conftest import login


def crear_analista(
    db: Session,
    permisos: list[PermisoGlobal],
    *,
    email: str = "analista@example.com",
) -> Usuario:
    user = Usuario(
        email=email,
        nombre="Analista Demo",
        password_hash=hash_password("clave-analista"),
    )
    db.add(user)
    db.flush()
    db.add_all(
        [
            PermisoGlobalUsuario(
                usuario_id=user.id,
                permiso=permiso,
                activo=True,
            )
            for permiso in permisos
        ]
    )
    db.commit()
    return user


def conceder(db: Session, user: Usuario, permiso: PermisoGlobal) -> None:
    db.add(
        PermisoGlobalUsuario(
            usuario_id=user.id,
            permiso=permiso,
            activo=True,
        )
    )
    db.commit()


def crear_solicitud(
    db: Session,
    *,
    codigo: str,
    estudiante_email: str,
    curso_codigo: str,
    estado: EstadoSolicitud,
    resultado: ResultadoSolicitud | None = None,
    fuente: FuenteResultado | None = None,
    explicacion: str = "Explicación sintética para analítica.",
) -> Solicitud:
    student_id = db.scalar(
        select(Usuario.id).where(Usuario.email == estudiante_email)
    )
    course = db.scalar(select(Curso).where(Curso.codigo == curso_codigo))
    period = db.scalar(select(Periodo))
    created = datetime.now(timezone.utc) - timedelta(hours=12)
    closed = (
        created + timedelta(hours=6)
        if estado in {EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA}
        else None
    )
    request = Solicitud(
        codigo_publico=codigo,
        estudiante_id=student_id,
        periodo_id=period.id,
        curso_id=course.id,
        unidad_id=course.unidad_id,
        explicacion=explicacion,
        estado=estado,
        resultado=resultado,
        fuente_resultado=fuente,
        creado_en=created,
        actualizado_en=closed or created,
        cerrado_en=closed,
        resultado_en=closed if resultado else None,
    )
    db.add(request)
    db.commit()
    db.refresh(request)
    return request


def abrir_zip(response) -> zipfile.ZipFile:
    return zipfile.ZipFile(io.BytesIO(response.content))


def filas_csv(paquete: zipfile.ZipFile, nombre: str) -> list[dict[str, str]]:
    contenido = paquete.read(nombre).decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(contenido)))


def test_acceso_global_es_independiente_de_coordinacion(client, db: Session) -> None:
    other_college = db.scalar(
        select(Colegio).where(Colegio.codigo == "COL-EXT")
    )
    login(client, "coord1@example.com", "clave-coord-1")
    denied = client.get(
        "/api/analitica/dashboard",
        params={"colegio_id": other_college.id},
    )
    assert denied.status_code == 404

    analyst = crear_analista(db, [PermisoGlobal.VER_DASHBOARD_GLOBAL])
    login(client, analyst.email, "clave-analista")
    me = client.get("/api/auth/me")
    dashboard = client.get("/api/analitica/dashboard")
    export = client.post(
        "/api/analitica/exportaciones",
        json={"tipo": "ANALITICA", "filtros": {}},
    )

    assert me.json()["es_coordinador"] is False
    assert me.json()["puede_ver_dashboard_global"] is True
    assert me.json()["puede_exportar_analitica"] is False
    assert dashboard.status_code == 200
    assert export.status_code == 404

    invalid_range = client.get(
        "/api/analitica/dashboard",
        params={"creado_desde": "2026-12-01", "creado_hasta": "2026-11-01"},
    )
    assert invalid_range.status_code == 422


def test_dashboard_distingue_casos_estudiantes_demanda_y_colegios(
    client,
    db: Session,
) -> None:
    analyst = crear_analista(db, [PermisoGlobal.VER_DASHBOARD_GLOBAL])
    first = crear_solicitud(
        db,
        codigo="ANA-001",
        estudiante_email="estudiante1@example.com",
        curso_codigo="CMP-1",
        estado=EstadoSolicitud.CERRADA,
        resultado=ResultadoSolicitud.MATERIA_SOLICITADA,
        fuente=FuenteResultado.ESTUDIANTE,
    )
    second = crear_solicitud(
        db,
        codigo="ANA-002",
        estudiante_email="estudiante1@example.com",
        curso_codigo="CMP-1",
        estado=EstadoSolicitud.EN_REVISION,
    )
    crear_solicitud(
        db,
        codigo="ANA-003",
        estudiante_email="estudiante2@example.com",
        curso_codigo="EXT-1",
        estado=EstadoSolicitud.CANCELADA,
        resultado=ResultadoSolicitud.DESISTIMIENTO,
        fuente=FuenteResultado.ESTUDIANTE,
    )
    db.add(
        Alternativa(
            solicitud_id=second.id,
            propuesta_por=db.scalar(
                select(Usuario.id).where(Usuario.email == "coord1@example.com")
            ),
            tipo=TipoAlternativa.MISMO_CURSO,
            explicacion="Una propuesta no incrementa demanda.",
            estado=EstadoAlternativa.RECHAZADA,
            requiere_gestion_previa=False,
            advertencias=[],
        )
    )
    db.commit()

    login(client, analyst.email, "clave-analista")
    response = client.get("/api/analitica/dashboard")
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["indicadores"] == {
        "solicitudes": 3,
        "abiertas": 1,
        "cerradas": 1,
        "canceladas": 1,
        "estudiantes_distintos": 2,
        "demandas_distintas": 2,
        "cursos_distintos": 2,
        "exitos_reportados": 1,
        "no_resueltas": 0,
        "resultados_desconocidos": 0,
        "desistimientos": 1,
        "promedio_horas_resolucion": 6.0,
    }
    assert sum(item["solicitudes"] for item in data["por_colegio"]) == 3
    assert data["cursos_con_mas_solicitudes"][0]["codigo"] == "CMP-1"
    assert data["cursos_con_mas_solicitudes"][0]["solicitudes"] == 2

    cmp_college_id = db.scalar(
        select(UnidadAcademica.colegio_id).where(
            UnidadAcademica.codigo == "CMP"
        )
    )
    filtered = client.get(
        "/api/analitica/dashboard",
        params={"colegio_id": cmp_college_id},
    ).json()
    assert filtered["indicadores"]["solicitudes"] == 2
    assert filtered["indicadores"]["estudiantes_distintos"] == 1
    assert first.id != second.id


def preparar_exportacion(db: Session) -> tuple[Solicitud, Usuario]:
    analyst = crear_analista(
        db,
        [
            PermisoGlobal.VER_DASHBOARD_GLOBAL,
            PermisoGlobal.EXPORTAR_ANALITICA,
        ],
    )
    request = crear_solicitud(
        db,
        codigo="EXP-001",
        estudiante_email="estudiante1@example.com",
        curso_codigo="CMP-1",
        estado=EstadoSolicitud.EN_REVISION,
        explicacion="TEXTO_LIBRE_RESERVADO",
    )
    student_id = request.estudiante_id
    public_event = EventoSolicitud(
        solicitud_id=request.id,
        autor_id=student_id,
        tipo="COMENTARIO_PUBLICO",
        estado_anterior=EstadoSolicitud.RECIBIDA,
        estado_nuevo=EstadoSolicitud.EN_REVISION,
        detalle="DETALLE_PUBLICO_RESERVADO",
        visibilidad=VisibilidadEvento.ESTUDIANTE,
    )
    internal_event = EventoSolicitud(
        solicitud_id=request.id,
        autor_id=db.scalar(
            select(Usuario.id).where(Usuario.email == "coord1@example.com")
        ),
        tipo="NOTA_INTERNA",
        estado_anterior=EstadoSolicitud.EN_REVISION,
        estado_nuevo=EstadoSolicitud.EN_REVISION,
        detalle="NOTA_INTERNA_ULTRASECRETA",
        visibilidad=VisibilidadEvento.INTERNA,
    )
    db.add_all([public_event, internal_event])
    db.flush()
    db.add(
        Notificacion(
            usuario_id=student_id,
            solicitud_id=request.id,
            evento_id=public_event.id,
            titulo="Título reservado",
            mensaje="MENSAJE_NOTIFICACION_RESERVADO",
        )
    )
    db.commit()
    return request, analyst


def test_exportacion_analitica_es_granular_pseudonima_y_auditada(
    client,
    db: Session,
) -> None:
    _, analyst = preparar_exportacion(db)
    login(client, analyst.email, "clave-analista")
    first = client.post(
        "/api/analitica/exportaciones",
        json={"tipo": "ANALITICA", "filtros": {}},
    )
    second = client.post(
        "/api/analitica/exportaciones",
        json={"tipo": "ANALITICA", "filtros": {}},
    )
    assert first.status_code == 200, first.text
    assert first.headers["content-type"] == "application/zip"
    assert hashlib.sha256(first.content).hexdigest() == first.headers[
        "x-content-sha256"
    ]

    with abrir_zip(first) as package:
        names = set(package.namelist())
        assert {"metadata.json", "README.txt", "diccionario_datos.csv"} <= names
        assert "solicitudes.csv" in names
        assert "solicitud_secciones_preferidas.csv" in names
        assert "estudiantes.csv" in names
        assert "demo_runs.csv" in names
        assert "verificaciones_academicas.csv" in names
        assert not any("solicitudes_por_" in name for name in names)
        solicitudes = filas_csv(package, "solicitudes.csv")
        eventos = filas_csv(package, "eventos.csv")
        usuarios = filas_csv(package, "usuarios.csv")
        estudiantes = filas_csv(package, "estudiantes.csv")
        cursos = filas_csv(package, "cursos.csv")
        assert "explicacion" not in solicitudes[0]
        assert "demo_run_id" in solicitudes[0]
        assert "regla_asignacion_origen_id" in solicitudes[0]
        assert "asignacion_manual_protegida" in solicitudes[0]
        assert "detalle" not in eventos[0]
        assert len(eventos) == 1
        assert "email" not in usuarios[0]
        assert "banner_student_id" not in estudiantes[0]
        assert {row["codigo"] for row in cursos} == {"CMP-1", "EXT-1"}
        all_bytes = b"".join(package.read(name) for name in names)
        assert b"TEXTO_LIBRE_RESERVADO" not in all_bytes
        assert b"NOTA_INTERNA_ULTRASECRETA" not in all_bytes
        first_pseudo = solicitudes[0]["estudiante_pseudonimo"]

    with abrir_zip(second) as package:
        second_pseudo = filas_csv(package, "solicitudes.csv")[0][
            "estudiante_pseudonimo"
        ]
    assert first_pseudo == second_pseudo
    assert first_pseudo.startswith("EST-")
    assert first_pseudo in {
        row["estudiante_pseudonimo"] for row in estudiantes
    }

    export_id = int(first.headers["x-export-id"])
    log = db.get(ExportacionReporte, export_id)
    assert log.estado == EstadoExportacion.COMPLETADA
    assert log.sha256 == first.headers["x-content-sha256"]
    assert log.filas["solicitudes.csv"] == 1
    assert log.nombre_archivo.endswith(".zip")


def test_auditoria_e_identidades_requieren_permisos_separados(
    client,
    db: Session,
) -> None:
    _, analyst = preparar_exportacion(db)
    login(client, analyst.email, "clave-analista")
    denied_audit = client.post(
        "/api/analitica/exportaciones",
        json={"tipo": "AUDITORIA", "filtros": {}},
    )
    assert denied_audit.status_code == 404

    conceder(db, analyst, PermisoGlobal.EXPORTAR_AUDITORIA)
    audit = client.post(
        "/api/analitica/exportaciones",
        json={"tipo": "AUDITORIA", "filtros": {}},
    )
    assert audit.status_code == 200, audit.text
    with abrir_zip(audit) as package:
        eventos = filas_csv(package, "eventos.csv")
        usuarios = filas_csv(package, "usuarios.csv")
        assert len(eventos) == 2
        assert "detalle" in eventos[0]
        assert any(
            row["detalle"] == "NOTA_INTERNA_ULTRASECRETA" for row in eventos
        )
        assert "email" not in usuarios[0]
        assert "permisos_globales.csv" in package.namelist()

    denied_identity = client.post(
        "/api/analitica/exportaciones",
        json={
            "tipo": "AUDITORIA",
            "incluir_identidades": True,
            "filtros": {},
        },
    )
    assert denied_identity.status_code == 404

    conceder(db, analyst, PermisoGlobal.VER_IDENTIDADES)
    identified = client.post(
        "/api/analitica/exportaciones",
        json={
            "tipo": "AUDITORIA",
            "incluir_identidades": True,
            "filtros": {},
        },
    )
    assert identified.status_code == 200, identified.text
    with abrir_zip(identified) as package:
        usuarios = filas_csv(package, "usuarios.csv")
        estudiantes = filas_csv(package, "estudiantes.csv")
        assert "email" in usuarios[0]
        assert "banner_student_id" in estudiantes[0]
        assert any(row["email"] == "estudiante1@example.com" for row in usuarios)
        raw = b"".join(package.read(name) for name in package.namelist())
        assert b"password_hash" not in raw
        assert b"clave-analista" not in raw
