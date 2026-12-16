from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.catalogo.models import Curso, Periodo, UnidadAcademica
from app.core.security import hash_password
from app.delegaciones.models import (
    DelegacionUnidad,
    PlanAsignacionUnidad,
    ReglaAsignacionUnidad,
)
from app.notificaciones.models import Notificacion
from app.solicitudes.models import (
    EstadoSolicitud,
    EventoSolicitud,
    Solicitud,
    VisibilidadEvento,
)
from tests.conftest import login


def crear_colaborador(
    db: Session,
    *,
    email: str = "colaborador@example.com",
    nombre: str = "Colaboración Demo",
) -> Usuario:
    user = Usuario(
        email=email,
        nombre=nombre,
        password_hash=hash_password("clave-colaborador"),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def crear_caso(
    db: Session,
    *,
    codigo: str,
    unidad_codigo: str = "CMP",
    estudiante_email: str = "estudiante1@example.com",
    estado: EstadoSolicitud = EstadoSolicitud.RECIBIDA,
    responsable_id: int | None = None,
) -> Solicitud:
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == unidad_codigo)
    )
    periodo = db.scalar(select(Periodo))
    estudiante_id = db.scalar(
        select(Usuario.id).where(Usuario.email == estudiante_email)
    )
    curso = Curso(
        codigo=f"{unidad_codigo}-{codigo}",
        nombre=f"Curso {codigo}",
        unidad_id=unidad.id,
    )
    db.add(curso)
    db.flush()
    solicitud = Solicitud(
        codigo_publico=codigo,
        estudiante_id=estudiante_id,
        periodo_id=periodo.id,
        curso_id=curso.id,
        unidad_id=unidad.id,
        responsable_id=responsable_id,
        explicacion="Explicación sintética suficientemente extensa para la prueba.",
        estado=estado,
    )
    db.add(solicitud)
    db.commit()
    db.refresh(solicitud)
    return solicitud


def crear_delegacion_api(
    client,
    db: Session,
    colaborador: Usuario,
    permisos: list[str],
    *,
    unidad_codigo: str = "CMP",
) -> dict:
    unidad_id = db.scalar(
        select(UnidadAcademica.id).where(
            UnidadAcademica.codigo == unidad_codigo
        )
    )
    login(client, "coord1@example.com", "clave-coord-1")
    response = client.post(
        "/api/coordinacion/delegaciones",
        json={
            "unidad_id": unidad_id,
            "asistente_id": colaborador.id,
            "permisos": permisos,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def crear_solicitud_api(
    client,
    db: Session,
    *,
    estudiante: int,
    curso_codigo: str,
) -> dict:
    periodo_id = db.scalar(select(Periodo.id))
    curso_id = db.scalar(
        select(Curso.id).where(Curso.codigo == curso_codigo)
    )
    login(
        client,
        f"estudiante{estudiante}@example.com",
        f"clave-demo-{estudiante}",
    )
    response = client.post(
        "/api/solicitudes",
        json={
            "periodo_id": periodo_id,
            "cursos": [
                {
                    "curso_id": curso_id,
                    "seccion_preferida_id": None,
                    "explicacion": (
                        "Necesito esta materia y no encontré una sección disponible."
                    ),
                }
            ],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()[0]


def test_delegacion_no_convierte_al_colaborador_en_coordinador(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    caso = crear_caso(db, codigo="SOL-DELEGADA")
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])

    login(client, colaborador.email, "clave-colaborador")
    me = client.get("/api/auth/me")
    bandeja = client.get("/api/coordinacion/solicitudes")

    assert me.status_code == 200
    assert me.json()["es_coordinador"] is False
    assert me.json()["es_colaborador"] is True
    assert me.json()["puede_acceder_coordinacion"] is True
    assert [item["id"] for item in bandeja.json()["items"]] == [caso.id]


def test_colaborador_solo_puede_ejecutar_potestades_explicitas(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    caso = crear_caso(db, codigo="SOL-SOLO-LECTURA")
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])

    login(client, colaborador.email, "clave-colaborador")
    detalle = client.get(f"/api/coordinacion/solicitudes/{caso.id}")
    tomar = client.post(
        f"/api/solicitudes/{caso.id}/tomar",
        json={"version": caso.version},
    )
    contexto = client.get(
        f"/api/coordinacion/solicitudes/{caso.id}/contexto-academico"
    )

    assert detalle.status_code == 200
    assert detalle.json()["acciones_disponibles"] == []
    assert tomar.status_code == 404
    assert contexto.status_code == 404


def test_aislamiento_de_unidad_aplica_tambien_a_colaboradores(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    visible = crear_caso(db, codigo="SOL-CMP-DELEGADA")
    oculta = crear_caso(
        db,
        codigo="SOL-EXT-OCULTA",
        unidad_codigo="EXT",
        estudiante_email="estudiante2@example.com",
    )
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])

    login(client, colaborador.email, "clave-colaborador")
    bandeja = client.get("/api/coordinacion/solicitudes")
    detalle_externo = client.get(
        f"/api/coordinacion/solicitudes/{oculta.id}"
    )

    assert [item["id"] for item in bandeja.json()["items"]] == [visible.id]
    assert detalle_externo.status_code == 404


def test_actualizar_potestades_conserva_historial_sin_desasignar(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    delegacion = crear_delegacion_api(
        client,
        db,
        colaborador,
        ["VER_CASOS", "TOMAR_CASO"],
    )
    caso = crear_caso(
        db,
        codigo="SOL-HIST-DELEG",
        estado=EstadoSolicitud.EN_REVISION,
        responsable_id=colaborador.id,
    )

    response = client.put(
        f"/api/coordinacion/delegaciones/{delegacion['id']}",
        json={"permisos": ["VER_CASOS", "PEDIR_ACLARACION"]},
    )

    assert response.status_code == 200, response.text
    rows = list(
        db.scalars(
            select(DelegacionUnidad)
            .where(DelegacionUnidad.asistente_id == colaborador.id)
            .order_by(DelegacionUnidad.id)
        )
    )
    db.refresh(caso)
    assert len(rows) == 2
    assert rows[0].activa is False
    assert rows[0].revocada_en is not None
    assert rows[1].activa is True
    assert rows[1].permisos == ["VER_CASOS", "PEDIR_ACLARACION"]
    assert caso.responsable_id == colaborador.id


def test_asignar_y_reasignar_exige_persona_elegible_y_deja_eventos(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    crear_delegacion_api(
        client,
        db,
        colaborador,
        ["VER_CASOS", "PEDIR_ACLARACION"],
    )
    caso = crear_caso(db, codigo="SOL-ASIGNABLE")

    elegibles = client.get(
        f"/api/coordinacion/solicitudes/{caso.id}/responsables-elegibles"
    )
    asignacion = client.post(
        f"/api/solicitudes/{caso.id}/asignacion",
        json={"version": caso.version, "responsable_id": colaborador.id},
    )

    assert elegibles.status_code == 200, elegibles.text
    by_id = {item["id"]: item for item in elegibles.json()}
    assert colaborador.id in by_id
    assert by_id[colaborador.id]["es_coordinador_titular"] is False
    assert asignacion.status_code == 200, asignacion.text
    asignada = asignacion.json()
    assert asignada["estado"] == "EN_REVISION"
    assert asignada["responsable_id"] == colaborador.id
    assert asignada["asignado_por"]["email"] == "coord1@example.com"

    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    reasignacion = client.post(
        f"/api/solicitudes/{caso.id}/asignacion",
        json={
            "version": asignada["version"],
            "responsable_id": coordinador_id,
        },
    )
    assert reasignacion.status_code == 200, reasignacion.text
    assert reasignacion.json()["responsable_id"] == coordinador_id
    tipos = list(
        db.scalars(
            select(EventoSolicitud.tipo)
            .where(EventoSolicitud.solicitud_id == caso.id)
            .order_by(EventoSolicitud.id)
        )
    )
    assert tipos == ["CASO_ASIGNADO", "CASO_REASIGNADO"]


def test_revocacion_desasigna_abiertos_sin_cambiar_estado_y_corta_acceso(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    delegacion = crear_delegacion_api(
        client,
        db,
        colaborador,
        ["VER_CASOS", "TOMAR_CASO"],
    )
    caso = crear_caso(
        db,
        codigo="SOL-REVOCACION",
        estado=EstadoSolicitud.ESPERA_GESTION,
        responsable_id=colaborador.id,
    )
    caso.asignado_por_id = colaborador.id
    caso.asignado_en = caso.creado_en
    db.commit()
    version_anterior = caso.version

    revocacion = client.post(
        f"/api/coordinacion/delegaciones/{delegacion['id']}/revocacion",
        json={"motivo": "Terminó el apoyo temporal de esta persona."},
    )

    assert revocacion.status_code == 200, revocacion.text
    assert revocacion.json()["casos_desasignados"] == 1
    db.refresh(caso)
    assert caso.estado == EstadoSolicitud.ESPERA_GESTION
    assert caso.responsable_id is None
    assert caso.asignado_por_id is None
    assert caso.asignado_en is None
    assert caso.version == version_anterior + 1
    evento = db.scalar(
        select(EventoSolicitud).where(
            EventoSolicitud.solicitud_id == caso.id,
            EventoSolicitud.tipo == "RESPONSABLE_DESASIGNADO_POR_REVOCACION",
        )
    )
    assert evento is not None
    assert evento.estado_anterior == EstadoSolicitud.ESPERA_GESTION
    assert evento.estado_nuevo == EstadoSolicitud.ESPERA_GESTION
    assert evento.visibilidad == VisibilidadEvento.INTERNA

    login(client, colaborador.email, "clave-colaborador")
    me = client.get("/api/auth/me")
    detalle = client.get(f"/api/coordinacion/solicitudes/{caso.id}")
    assert me.json()["es_colaborador"] is False
    assert me.json()["puede_acceder_coordinacion"] is False
    assert detalle.status_code == 404


def test_estudiantes_y_colaboradores_no_pueden_administrar_delegaciones(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    unidad_id = db.scalar(
        select(UnidadAcademica.id).where(UnidadAcademica.codigo == "CMP")
    )

    login(client, "estudiante1@example.com", "clave-demo-1")
    estudiante = client.post(
        "/api/coordinacion/delegaciones",
        json={
            "unidad_id": unidad_id,
            "asistente_id": colaborador.id,
            "permisos": ["VER_CASOS"],
        },
    )
    assert estudiante.status_code == 404

    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    login(client, colaborador.email, "clave-colaborador")
    listado = client.get("/api/coordinacion/delegaciones")
    assert listado.status_code == 200
    assert listado.json() == []


def test_delegacion_rechaza_omitir_permiso_minimo_de_lectura(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    unidad_id = db.scalar(
        select(UnidadAcademica.id).where(UnidadAcademica.codigo == "CMP")
    )
    login(client, "coord1@example.com", "clave-coord-1")

    response = client.post(
        "/api/coordinacion/delegaciones",
        json={
            "unidad_id": unidad_id,
            "asistente_id": colaborador.id,
            "permisos": ["CERRAR"],
        },
    )

    assert response.status_code == 422
    assert "VER_CASOS" in response.json()["detail"]


def test_plan_valida_100_por_ciento_y_prioriza_regla_de_materia(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    curso = db.scalar(select(Curso).where(Curso.codigo == "CMP-1"))
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )

    incompleto = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json={
            "reglas": [
                {
                    "responsable_id": coordinador_id,
                    "curso_id": None,
                    "porcentaje": 40,
                }
            ]
        },
    )
    assert incompleto.status_code == 422
    assert "100%" in incompleto.json()["detail"]

    response = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json={
            "reglas": [
                {
                    "responsable_id": coordinador_id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
                {
                    "responsable_id": colaborador.id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
                {
                    "responsable_id": colaborador.id,
                    "curso_id": curso.id,
                    "porcentaje": 100,
                },
            ]
        },
    )

    assert response.status_code == 200, response.text
    plan = response.json()["plan"]
    assert plan["activo"] is True
    assert len(plan["reglas"]) == 3
    created = crear_solicitud_api(
        client,
        db,
        estudiante=1,
        curso_codigo="CMP-1",
    )
    assert created["responsable_id"] == colaborador.id
    assert created["estado"] == "EN_REVISION"
    assert created["regla_asignacion_id"] is not None
    eventos = list(
        db.scalars(
            select(EventoSolicitud)
            .where(EventoSolicitud.solicitud_id == created["id"])
            .order_by(EventoSolicitud.id)
        )
    )
    assert [item.tipo for item in eventos] == [
        "CREACION",
        "ASIGNACION_AUTOMATICA",
    ]
    assert eventos[-1].visibilidad == VisibilidadEvento.INTERNA
    assert "regla específica" in eventos[-1].detalle


def test_reparto_general_50_50_alterna_y_no_redistribuye_existentes(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    curso = Curso(
        codigo="CMP-GENERAL",
        nombre="Curso de reparto general",
        unidad_id=unidad.id,
    )
    db.add(curso)
    db.commit()
    existente = crear_caso(db, codigo="SOL-ANTES-DEL-PLAN")

    response = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json={
            "reglas": [
                {
                    "responsable_id": coordinador_id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
                {
                    "responsable_id": colaborador.id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
            ]
        },
    )
    assert response.status_code == 200, response.text
    db.refresh(existente)
    assert existente.responsable_id is None
    assert existente.regla_asignacion_id is None

    first = crear_solicitud_api(
        client,
        db,
        estudiante=1,
        curso_codigo=curso.codigo,
    )
    second = crear_solicitud_api(
        client,
        db,
        estudiante=2,
        curso_codigo=curso.codigo,
    )
    assert [first["responsable_id"], second["responsable_id"]] == [
        coordinador_id,
        colaborador.id,
    ]

    login(client, "coord1@example.com", "clave-coord-1")
    manual = client.post(
        f"/api/solicitudes/{first['id']}/asignacion",
        json={
            "version": first["version"],
            "responsable_id": colaborador.id,
        },
    )
    assert manual.status_code == 200, manual.text
    assert manual.json()["regla_asignacion_id"] is None
    assert manual.json()["regla_asignacion_origen_id"] is not None
    assert manual.json()["asignacion_manual_protegida"] is True


def test_previsualiza_y_rebalancea_abiertos_minimizando_movimientos(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    casos = [
        crear_caso(
            db,
            codigo=f"SOL-REPARTO-{index}",
            estudiante_email=(
                "estudiante1@example.com" if index % 2 else "estudiante2@example.com"
            ),
            responsable_id=coordinador_id if index <= 2 else None,
        )
        for index in range(1, 5)
    ]
    casos[2].asignacion_manual_protegida = True
    db.commit()
    payload = {
        "reglas": [
            {
                "responsable_id": coordinador_id,
                "curso_id": None,
                "porcentaje": 50,
            },
            {
                "responsable_id": colaborador.id,
                "curso_id": None,
                "porcentaje": 50,
            },
        ],
        "alcance_aplicacion": "REBALANCEAR_ABIERTAS",
        "incluir_protegidas": False,
        "excluir_solicitud_ids": [],
    }

    preview = client.post(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion/previsualizacion",
        json=payload,
    )

    assert preview.status_code == 200, preview.text
    assert preview.json()["casos_abiertos"] == 4
    assert preview.json()["casos_considerados"] == 3
    assert preview.json()["casos_protegidos_omitidos"] == 1
    assert len(preview.json()["movimientos"]) == 1
    assert preview.json()["movimientos"][0]["solicitud_id"] == casos[3].id

    applied = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json=payload,
    )
    assert applied.status_code == 200, applied.text
    assert applied.json()["plan"]["casos_considerados"] == 3
    assert applied.json()["plan"]["casos_reasignados"] == 1
    for caso in casos:
        db.refresh(caso)
    assert casos[2].responsable_id is None
    assert casos[2].asignacion_manual_protegida is True
    assert casos[3].responsable_id == colaborador.id
    assert casos[3].regla_asignacion_origen_id is not None
    assert casos[3].asignacion_manual_protegida is False


def test_colaborador_devuelve_caso_sin_alterar_estado_y_conserva_origen(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    plan = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json={
            "reglas": [
                {
                    "responsable_id": colaborador.id,
                    "curso_id": None,
                    "porcentaje": 100,
                }
            ]
        },
    )
    assert plan.status_code == 200, plan.text
    caso = crear_solicitud_api(
        client,
        db,
        estudiante=1,
        curso_codigo="CMP-1",
    )
    origen = caso["regla_asignacion_origen_id"]
    estado = caso["estado"]
    pendiente = caso["accion_pendiente"]

    login(client, colaborador.email, "clave-colaborador")
    detalle = client.get(f"/api/coordinacion/solicitudes/{caso['id']}")
    assert "DEVOLVER_COORDINACION" in detalle.json()["acciones_disponibles"]
    returned = client.post(
        f"/api/solicitudes/{caso['id']}/devolucion-coordinacion",
        json={
            "version": caso["version"],
            "detalle": "Este caso requiere una decisión del titular.",
        },
    )

    assert returned.status_code == 200, returned.text
    data = returned.json()
    assert data["responsable_id"] == coordinador_id
    assert data["estado"] == estado
    assert data["accion_pendiente"] == pendiente
    assert data["regla_asignacion_id"] is None
    assert data["regla_asignacion_origen_id"] == origen
    assert data["asignacion_manual_protegida"] is True
    evento = db.scalar(
        select(EventoSolicitud).where(
            EventoSolicitud.solicitud_id == caso["id"],
            EventoSolicitud.tipo == "CASO_DEVUELTO_COORDINACION",
        )
    )
    assert evento is not None
    assert evento.visibilidad == VisibilidadEvento.INTERNA
    assert "requiere una decisión" in evento.detalle
    notificacion = db.scalar(
        select(Notificacion).where(
            Notificacion.solicitud_id == caso["id"],
            Notificacion.usuario_id == coordinador_id,
        )
    )
    assert notificacion is not None


def test_revocar_participante_desactiva_plan_sin_reasignar_otros_casos(
    client,
    db: Session,
) -> None:
    colaborador = crear_colaborador(db)
    delegacion = crear_delegacion_api(client, db, colaborador, ["VER_CASOS"])
    unidad = db.scalar(
        select(UnidadAcademica).where(UnidadAcademica.codigo == "CMP")
    )
    coordinador_id = db.scalar(
        select(Usuario.id).where(Usuario.email == "coord1@example.com")
    )
    plan_response = client.put(
        f"/api/coordinacion/unidades/{unidad.id}/distribucion",
        json={
            "reglas": [
                {
                    "responsable_id": coordinador_id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
                {
                    "responsable_id": colaborador.id,
                    "curso_id": None,
                    "porcentaje": 50,
                },
            ]
        },
    )
    assert plan_response.status_code == 200

    revocation = client.post(
        f"/api/coordinacion/delegaciones/{delegacion['id']}/revocacion",
        json={"motivo": "Terminó el apoyo temporal de esta persona."},
    )

    assert revocation.status_code == 200, revocation.text
    assert revocation.json()["plan_distribucion_desactivado"] is True
    plan = db.scalar(
        select(PlanAsignacionUnidad).where(
            PlanAsignacionUnidad.unidad_id == unidad.id
        )
    )
    assert plan.activo is False
    assert plan.reemplazado_en is not None
    assert db.scalar(
        select(ReglaAsignacionUnidad.id).where(
            ReglaAsignacionUnidad.plan_id == plan.id,
            ReglaAsignacionUnidad.responsable_id == colaborador.id,
        )
    ) is not None
