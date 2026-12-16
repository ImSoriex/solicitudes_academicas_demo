import secrets
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Estudiante, Usuario
from app.alternativas.models import Alternativa, EstadoAlternativa, TipoAlternativa
from app.academico.linkages import ligaduras_faltantes
from app.catalogo.models import CoordinadorUnidad, Curso, Periodo, Seccion
from app.catalogo.schemas import SeccionResumen
from app.catalogo.serialization import serializar_secciones_con_horarios
from app.core.config import settings
from app.core.simulation_manifest import load_simulation_manifest
from app.delegaciones.schemas import Potestad
from app.delegaciones.service import (
    coordina_unidad,
    exigir_potestad,
    seleccionar_regla_asignacion,
    tiene_potestad,
)
from app.notificaciones.service import (
    crear_notificaciones_para_evento,
    despachar_notificaciones,
)
from app.integrations.banner.errors import BannerError
from app.integrations.banner.provider import (
    get_scenario_simulation_port,
    is_demo_simulation_period,
    is_provider_backed_period,
)
from app.integrations.banner.sync import (
    refresh_academic_context,
    refresh_sections,
    save_verification,
)
from app.solicitudes.models import (
    AccionPendiente,
    EstadoSolicitud,
    EventoSolicitud,
    FuenteResultado,
    ResultadoSolicitud,
    Solicitud,
    VisibilidadEvento,
    ahora_utc,
)
from app.solicitudes.schemas import (
    CursoSeccionUnitario,
    ResultadoIntentoInscripcion,
    SeccionSolicitudPublicaResumen,
    SolicitudCoordinacionOut,
    SolicitudOut,
)
from app.solicitudes.transitions import (
    ESTADOS_PARA_ACLARACION,
    ESTADOS_PARA_CIERRE,
    ESTADOS_PARA_ESPERA_INSCRIPCION,
    ESTADOS_PARA_GESTION,
    exigir_estado,
    exigir_no_terminal,
)


def _requested_sections(solicitud: Solicitud) -> list[Seccion]:
    sections = {item.id: item for item in solicitud.secciones_preferidas}
    if solicitud.seccion_preferida is not None:
        sections[solicitud.seccion_preferida.id] = solicitud.seccion_preferida
    return list(sections.values())


def _managed_seat_transition(solicitud: Solicitud) -> str | None:
    if solicitud.demo_run_id is None or not is_demo_simulation_period(
        solicitud.periodo
    ):
        return None
    actual_signature: set[tuple[str, str, int]] = set()
    for section in _requested_sections(solicitud):
        context = section.data_context or {}
        component = context.get("component")
        component_index = context.get("component_index")
        if not isinstance(component, str) or not isinstance(component_index, int):
            return None
        actual_signature.add(
            (section.curso.codigo, component, component_index)
        )

    scenarios = load_simulation_manifest()["scenarios"]
    for scenario_name in ("single_full", "conflict_and_clarification"):
        spec = scenarios[scenario_name]
        expected_signature = {
            (spec["course_code"], component, int(component_index))
            for component, component_index in spec["requested"].items()
        }
        if actual_signature == expected_signature:
            return str(spec["success_transition"])
    return None


def codigo_publico() -> str:
    return f"SOL-{secrets.token_hex(4).upper()}"


def guardar_evento(
    db: Session,
    solicitud: Solicitud,
    autor_id: int,
    tipo: str,
    detalle: str,
    anterior: EstadoSolicitud | None,
    visibilidad: VisibilidadEvento = VisibilidadEvento.ESTUDIANTE,
) -> EventoSolicitud:
    evento = EventoSolicitud(
        solicitud=solicitud,
        autor_id=autor_id,
        tipo=tipo,
        estado_anterior=anterior,
        estado_nuevo=solicitud.estado,
        detalle=detalle,
        visibilidad=visibilidad,
    )
    db.add(evento)
    return evento


def _confirmar_accion(
    db: Session,
    solicitud: Solicitud,
    autor_id: int,
    tipo: str,
    detalle: str,
    anterior: EstadoSolicitud,
    visibilidad: VisibilidadEvento = VisibilidadEvento.ESTUDIANTE,
    establecer_contexto: bool = False,
) -> Solicitud:
    notificacion_ids: list[int] = []
    try:
        solicitud.version += 1
        db.add(solicitud)
        evento = guardar_evento(
            db,
            solicitud,
            autor_id,
            tipo,
            detalle,
            anterior,
            visibilidad,
        )
        db.flush()
        notificaciones = crear_notificaciones_para_evento(db, solicitud, evento)
        notificacion_ids = [item.id for item in notificaciones]
        if establecer_contexto:
            solicitud.evento_accion_pendiente_id = evento.id
        elif solicitud.accion_pendiente is None:
            solicitud.evento_accion_pendiente_id = None
        db.flush()
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(solicitud)
    despachar_notificaciones(db, notificacion_ids)
    return solicitud


def _bloquear_solicitud(db: Session, solicitud_id: int) -> Solicitud:
    solicitud = db.scalar(
        select(Solicitud)
        .where(Solicitud.id == solicitud_id)
        .with_for_update(of=Solicitud)
    )
    if not solicitud:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    return solicitud


def _exigir_version(solicitud: Solicitud, version: int) -> None:
    if solicitud.version != version:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "La solicitud fue modificada por otra operación. "
                "Recarga el caso antes de continuar"
            ),
        )


def _exigir_estudiante_propietario(
    db: Session,
    solicitud: Solicitud,
    user_id: int,
) -> None:
    estudiante_id = db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == user_id)
    )
    if estudiante_id is None or solicitud.estudiante_id != estudiante_id:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")


def _exigir_potestad_unidad(
    db: Session,
    solicitud: Solicitud,
    user_id: int,
    potestad: Potestad,
) -> None:
    exigir_potestad(db, user_id, solicitud.unidad_id, potestad)


def _exigir_responsable(solicitud: Solicitud, user_id: int) -> None:
    if solicitud.responsable_id is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Debes tomar el caso antes de realizar esta acción",
        )
    if solicitud.responsable_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="El caso está asignado a otra persona",
        )


def _superar_intento_alternativa(
    db: Session,
    solicitud: Solicitud,
    momento: datetime,
) -> Alternativa | None:
    if solicitud.alternativa_inscripcion_id is None:
        return None
    alternativa = db.get(Alternativa, solicitud.alternativa_inscripcion_id)
    if alternativa and alternativa.estado == EstadoAlternativa.ACEPTADA:
        alternativa.estado = EstadoAlternativa.SUPERADA
        alternativa.superado_en = momento
    solicitud.alternativa_inscripcion_id = None
    return alternativa


def _resolver_pendientes_al_terminar(
    db: Session,
    solicitud: Solicitud,
    momento: datetime,
    *,
    cancelacion: bool,
) -> None:
    pendientes = db.scalars(
        select(Alternativa).where(
            Alternativa.solicitud_id == solicitud.id,
            Alternativa.estado == EstadoAlternativa.PENDIENTE,
        )
    )
    for alternativa in pendientes:
        alternativa.estado = (
            EstadoAlternativa.RETIRADA
            if cancelacion
            else EstadoAlternativa.SUPERADA
        )
        if cancelacion:
            alternativa.retirado_en = momento
        else:
            alternativa.superado_en = momento
    if cancelacion:
        _superar_intento_alternativa(db, solicitud, momento)
    else:
        # La aceptación es un hecho histórico distinto del resultado final de
        # inscripción. Al cerrar normalmente se desvincula el intento activo,
        # pero se conserva ACEPTADA para no reescribir la respuesta dada por
        # el estudiante.
        solicitud.alternativa_inscripcion_id = None

def _preparar_solicitud(
    db: Session,
    *,
    estudiante_id: int,
    autor_id: int,
    periodo_id: int,
    curso_data: CursoSeccionUnitario,
    demo_run_id: str | None = None,
) -> tuple[Solicitud, list[int]]:
    curso = db.get(Curso, curso_data.curso_id)

    if not curso or not curso.activo:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Curso inválido",
        )

    secciones: list[Seccion] = []
    if curso_data.seccion_preferida_ids:
        encontradas = list(
            db.scalars(
                select(Seccion).where(
                    Seccion.id.in_(curso_data.seccion_preferida_ids)
                )
            ).unique()
        )
        por_id = {seccion.id: seccion for seccion in encontradas}
        secciones = [
            por_id[item]
            for item in curso_data.seccion_preferida_ids
            if item in por_id
        ]
        if len(secciones) != len(curso_data.seccion_preferida_ids) or any(
            not seccion.activa
            or seccion.curso_id != curso.id
            or seccion.periodo_id != periodo_id
            for seccion in secciones
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "Las secciones no pertenecen al curso y periodo seleccionados"
                ),
            )
        componentes = [
            seccion.componente.strip().upper() for seccion in secciones
        ]
        if len(componentes) != len(set(componentes)):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Solo se admite una sección preferida por componente",
            )
        faltantes = ligaduras_faltantes(secciones)
        if faltantes:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    "La combinación preferida no satisface las ligaduras: "
                    + ", ".join(faltantes)
                ),
            )

    existente = db.scalar(
        select(Solicitud).where(
            Solicitud.estudiante_id == estudiante_id,
            Solicitud.periodo_id == periodo_id,
            Solicitud.curso_id == curso.id,
            Solicitud.estado.notin_(
                [
                    EstadoSolicitud.CERRADA,
                    EstadoSolicitud.CANCELADA,
                ]
            ),
        )
    )

    if existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Ya existe una solicitud abierta para el curso "
                f"{curso.codigo} y este periodo"
            ),
        )

    solicitud = Solicitud(
        codigo_publico=codigo_publico(),
        estudiante_id=estudiante_id,
        periodo_id=periodo_id,
        curso_id=curso.id,
        unidad_id=curso.unidad_id,
        seccion_preferida_id=(secciones[0].id if secciones else None),
        secciones_preferidas=secciones,
        explicacion=curso_data.explicacion,
        demo_run_id=demo_run_id,
        estado=EstadoSolicitud.RECIBIDA,
        accion_pendiente=AccionPendiente.COORDINACION_REVISAR,
        version=1,
    )

    db.add(solicitud)
    db.flush()

    evento = guardar_evento(
        db,
        solicitud,
        autor_id,
        "CREACION",
        "Solicitud recibida",
        None,
    )
    db.flush()
    regla = seleccionar_regla_asignacion(
        db,
        unidad_id=solicitud.unidad_id,
        curso_id=solicitud.curso_id,
    )
    if regla is not None:
        anterior = solicitud.estado
        solicitud.responsable_id = regla.responsable_id
        solicitud.asignado_por_id = regla.plan.creado_por_id
        solicitud.asignado_en = ahora_utc()
        solicitud.regla_asignacion_id = regla.id
        solicitud.regla_asignacion_origen_id = regla.id
        solicitud.asignacion_manual_protegida = False
        solicitud.estado = EstadoSolicitud.EN_REVISION
        solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
        alcance = (
            f"la regla específica de {regla.curso.codigo}"
            if regla.curso is not None
            else "el reparto general"
        )
        guardar_evento(
            db,
            solicitud,
            regla.plan.creado_por_id,
            "ASIGNACION_AUTOMATICA",
            (
                f"El sistema asignó el caso a {regla.responsable.nombre} "
                f"mediante {alcance} ({regla.porcentaje}%)."
            ),
            anterior,
            VisibilidadEvento.INTERNA,
        )
        db.flush()
    notificaciones = crear_notificaciones_para_evento(db, solicitud, evento)

    return solicitud, [item.id for item in notificaciones]


def crear_solicitudes(
    db: Session,
    *,
    estudiante_id: int,
    autor_id: int,
    periodo_id: int,
    cursos: list[CursoSeccionUnitario],
    demo_run_id: str | None = None,
) -> list[Solicitud]:
    periodo = db.get(Periodo, periodo_id)

    if not periodo:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Periodo inválido",
        )

    if not periodo.activo:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El periodo no está activo y no admite nuevas solicitudes",
        )

    curso_ids = [curso.curso_id for curso in cursos]

    if len(curso_ids) != len(set(curso_ids)):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No se puede repetir un curso dentro de la misma solicitud",
        )

    solicitudes: list[Solicitud] = []
    notificacion_ids: list[int] = []

    try:
        for curso_data in cursos:
            solicitud, nuevas_notificaciones = _preparar_solicitud(
                db,
                estudiante_id=estudiante_id,
                autor_id=autor_id,
                periodo_id=periodo_id,
                curso_data=curso_data,
                demo_run_id=demo_run_id,
            )
            solicitudes.append(solicitud)
            notificacion_ids.extend(nuevas_notificaciones)

        # Guarda también todos los eventos pendientes.
        db.flush()
        db.commit()

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "Una de las materias ya tiene una solicitud abierta "
                "para este periodo"
            ),
        )

    except Exception:
        db.rollback()
        raise

    for solicitud in solicitudes:
        db.refresh(solicitud)

    despachar_notificaciones(db, notificacion_ids)

    return solicitudes


def obtener_visible(
    db: Session,
    solicitud_id: int,
    user: Usuario,
) -> Solicitud:
    solicitud = db.get(Solicitud, solicitud_id)
    if not solicitud:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    estudiante_id = db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == user.id)
    )
    if estudiante_id is not None and solicitud.estudiante_id == estudiante_id:
        return solicitud
    if tiene_potestad(
        db,
        user.id,
        solicitud.unidad_id,
        Potestad.VER_CASOS,
    ):
        return solicitud
    raise HTTPException(status_code=404, detail="Solicitud no encontrada")


def listar_propias(db: Session, user_id: int) -> list[Solicitud]:
    estudiante_id = db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == user_id)
    )
    if estudiante_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Solo un estudiante puede consultar sus solicitudes",
        )
    query = (
        select(Solicitud)
        .where(Solicitud.estudiante_id == estudiante_id)
        .order_by(Solicitud.actualizado_en.desc())
    )
    return list(db.scalars(query))


def listar_eventos_visibles(
    db: Session,
    solicitud: Solicitud,
    user: Usuario,
) -> list[EventoSolicitud]:
    query = select(EventoSolicitud).where(
        EventoSolicitud.solicitud_id == solicitud.id
    )
    if not tiene_potestad(
        db,
        user.id,
        solicitud.unidad_id,
        Potestad.VER_CASOS,
    ):
        query = query.where(
            EventoSolicitud.visibilidad == VisibilidadEvento.ESTUDIANTE
        )
    return list(db.scalars(query.order_by(EventoSolicitud.creado_en)))


def acciones_disponibles(
    db: Session,
    solicitud: Solicitud,
    user: Usuario,
) -> list[str]:
    if solicitud.estado == EstadoSolicitud.CANCELADA:
        return []

    if tiene_potestad(
        db,
        user.id,
        solicitud.unidad_id,
        Potestad.VER_CASOS,
    ):
        if solicitud.estado == EstadoSolicitud.CERRADA:
            return (
                ["REABRIR"]
                if tiene_potestad(
                    db,
                    user.id,
                    solicitud.unidad_id,
                    Potestad.REABRIR,
                )
                else []
            )
        if solicitud.responsable_id is None:
            return (
                ["TOMAR"]
                if tiene_potestad(
                    db,
                    user.id,
                    solicitud.unidad_id,
                    Potestad.TOMAR_CASO,
                )
                else []
            )
        if solicitud.responsable_id != user.id:
            return []

        actions: list[str] = []
        if solicitud.estado in ESTADOS_PARA_ACLARACION and tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.PEDIR_ACLARACION,
        ):
            actions.append("PEDIR_ACLARACION")
        if solicitud.estado in ESTADOS_PARA_GESTION and tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.REGISTRAR_GESTION,
        ):
            actions.append("REGISTRAR_GESTION")
        if solicitud.estado in ESTADOS_PARA_ESPERA_INSCRIPCION and tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.SOLICITAR_INSCRIPCION,
        ):
            actions.append("ESPERA_INSCRIPCION")
        if solicitud.estado in ESTADOS_PARA_CIERRE and tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.CERRAR,
        ):
            actions.append("CERRAR")
        puede_proponer = solicitud.estado in {
            EstadoSolicitud.EN_REVISION,
            EstadoSolicitud.ESPERA_GESTION,
            EstadoSolicitud.ESPERA_INSCRIPCION,
        } or (
            solicitud.estado == EstadoSolicitud.ESPERA_ESTUDIANTE
            and solicitud.accion_pendiente
            == AccionPendiente.ESTUDIANTE_RESPONDER_ALTERNATIVA
        )
        if puede_proponer and tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.PROPONER_ALTERNATIVA,
        ):
            actions.append("PROPONER_ALTERNATIVA")
        if not coordina_unidad(db, user.id, solicitud.unidad_id):
            actions.append("DEVOLVER_COORDINACION")
        return actions

    estudiante_id = db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == user.id)
    )
    if estudiante_id is not None and solicitud.estudiante_id == estudiante_id:
        if solicitud.estado == EstadoSolicitud.CERRADA:
            return []
        actions = ["CANCELAR"]
        if (
            solicitud.estado == EstadoSolicitud.ESPERA_ESTUDIANTE
            and solicitud.accion_pendiente == AccionPendiente.ESTUDIANTE_ACLARAR
        ):
            actions.insert(0, "RESPONDER_ACLARACION")
        if (
            solicitud.estado == EstadoSolicitud.ESPERA_INSCRIPCION
            and solicitud.accion_pendiente == AccionPendiente.ESTUDIANTE_INSCRIBIR
        ):
            actions[0:0] = [
                "REPORTAR_INSCRIPCION_LOGRADA",
                "REPORTAR_PROBLEMA_INSCRIPCION",
            ]
        return actions

    return []


def serializar_solicitud(
    db: Session,
    solicitud: Solicitud,
    user: Usuario,
    *,
    coordinacion: bool = False,
    incluir_horarios: bool = True,
) -> SolicitudOut | SolicitudCoordinacionOut:
    schema = SolicitudCoordinacionOut if coordinacion else SolicitudOut
    result = schema.model_validate(solicitud)
    contexto = result.contexto_accion_pendiente
    contexto_id = result.evento_accion_pendiente_id
    if (
        contexto is not None
        and contexto.visibilidad == VisibilidadEvento.INTERNA
        and not tiene_potestad(
            db,
            user.id,
            solicitud.unidad_id,
            Potestad.VER_CASOS,
        )
    ):
        contexto = None
        contexto_id = None
    actions = acciones_disponibles(
        db,
        solicitud,
        user,
    )
    novelty = None
    if coordinacion:
        from app.coordinacion.service import obtener_novedad_solicitud

        novelty = obtener_novedad_solicitud(
            db,
            solicitud_id=solicitud.id,
            user_id=user.id,
        )
    seccion_preferida = result.seccion_preferida
    secciones_preferidas = result.secciones_preferidas
    if incluir_horarios:
        originales = list(solicitud.secciones_preferidas)
        if (
            solicitud.seccion_preferida is not None
            and all(
                item.id != solicitud.seccion_preferida.id
                for item in originales
            )
        ):
            originales.append(solicitud.seccion_preferida)
        schema_seccion = (
            SeccionResumen if coordinacion else SeccionSolicitudPublicaResumen
        )
        serializadas = serializar_secciones_con_horarios(
            db,
            originales,
            schema_seccion,
        )
        por_id = {
            original.id: serializada
            for original, serializada in zip(originales, serializadas, strict=True)
        }
        seccion_preferida = (
            por_id.get(solicitud.seccion_preferida_id)
            if solicitud.seccion_preferida_id is not None
            else None
        )
        secciones_preferidas = [
            por_id[item.id]
            for item in solicitud.secciones_preferidas
        ]
    return result.model_copy(
        update={
            "acciones_disponibles": actions,
            "contexto_accion_pendiente": contexto,
            "evento_accion_pendiente_id": contexto_id,
            "seccion_preferida": seccion_preferida,
            "secciones_preferidas": secciones_preferidas,
            **({"novedad": novelty} if coordinacion else {}),
        }
    )


def tomar(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.TOMAR_CASO,
    )
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if solicitud.responsable_id is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso ya tiene una persona responsable",
        )

    anterior = solicitud.estado
    solicitud.responsable_id = user.id
    solicitud.asignado_por_id = user.id
    solicitud.asignado_en = ahora_utc()
    solicitud.regla_asignacion_id = None
    solicitud.asignacion_manual_protegida = True
    solicitud.estado = EstadoSolicitud.EN_REVISION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "TOMA_CASO",
        f"{user.nombre} tomó el caso",
        anterior,
    )


def asignar_responsable(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    responsable_id: int | None,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.ASIGNAR_CASOS,
    )
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if solicitud.responsable_id == responsable_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso ya tiene esa asignación",
        )

    responsable_anterior = solicitud.responsable
    responsable_nuevo: Usuario | None = None
    if responsable_id is not None:
        responsable_nuevo = db.get(Usuario, responsable_id)
        if (
            responsable_nuevo is None
            or not responsable_nuevo.activo
            or not tiene_potestad(
                db,
                responsable_id,
                solicitud.unidad_id,
                Potestad.VER_CASOS,
            )
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="La persona seleccionada no puede atender casos de esta unidad",
            )

    anterior = solicitud.estado
    solicitud.responsable_id = responsable_id
    solicitud.regla_asignacion_id = None
    solicitud.asignacion_manual_protegida = True
    if responsable_nuevo is None:
        solicitud.asignado_por_id = None
        solicitud.asignado_en = None
        tipo = "RESPONSABLE_DESASIGNADO"
        detalle = (
            f"{user.nombre} retiró la asignación de "
            f"{responsable_anterior.nombre if responsable_anterior else 'la persona responsable'}."
        )
    else:
        solicitud.asignado_por_id = user.id
        solicitud.asignado_en = ahora_utc()
        if responsable_anterior is None:
            tipo = "CASO_ASIGNADO"
            detalle = f"{user.nombre} asignó el caso a {responsable_nuevo.nombre}."
        else:
            tipo = "CASO_REASIGNADO"
            detalle = (
                f"{user.nombre} reasignó el caso de "
                f"{responsable_anterior.nombre} a {responsable_nuevo.nombre}."
            )
        if solicitud.estado == EstadoSolicitud.RECIBIDA:
            solicitud.estado = EstadoSolicitud.EN_REVISION
            solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR

    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        tipo,
        detalle,
        anterior,
    )


def devolver_a_coordinacion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(db, solicitud, user.id, Potestad.VER_CASOS)
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if coordina_unidad(db, user.id, solicitud.unidad_id):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso ya está a cargo de coordinación titular",
        )

    titular = db.scalar(
        select(Usuario)
        .join(
            CoordinadorUnidad,
            CoordinadorUnidad.usuario_id == Usuario.id,
        )
        .where(
            CoordinadorUnidad.unidad_id == solicitud.unidad_id,
            CoordinadorUnidad.activo.is_(True),
            Usuario.activo.is_(True),
        )
        .order_by(Usuario.id)
    )
    if titular is None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La unidad no tiene un coordinador titular activo",
        )

    anterior = solicitud.estado
    solicitud.responsable_id = titular.id
    solicitud.asignado_por_id = user.id
    solicitud.asignado_en = ahora_utc()
    solicitud.regla_asignacion_id = None
    solicitud.asignacion_manual_protegida = True
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "CASO_DEVUELTO_COORDINACION",
        (
            f"{user.nombre} devolvió el caso a {titular.nombre}. "
            f"Motivo: {detalle.strip()}"
        ),
        anterior,
        visibilidad=VisibilidadEvento.INTERNA,
    )


def pedir_aclaracion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.PEDIR_ACLARACION,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    exigir_estado(solicitud.estado, ESTADOS_PARA_ACLARACION, "pedir aclaraciones")

    anterior = solicitud.estado
    solicitud.estado = EstadoSolicitud.ESPERA_ESTUDIANTE
    solicitud.accion_pendiente = AccionPendiente.ESTUDIANTE_ACLARAR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "ACLARACION_SOLICITADA",
        detalle,
        anterior,
        establecer_contexto=True,
    )


def responder_aclaracion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_estudiante_propietario(db, solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if (
        solicitud.estado != EstadoSolicitud.ESPERA_ESTUDIANTE
        or solicitud.accion_pendiente != AccionPendiente.ESTUDIANTE_ACLARAR
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso no está esperando una aclaración del estudiante",
        )

    anterior = solicitud.estado
    solicitud.estado = EstadoSolicitud.EN_REVISION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "ACLARACION_RESPONDIDA",
        detalle,
        anterior,
        establecer_contexto=True,
    )


def registrar_gestion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.REGISTRAR_GESTION,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    exigir_estado(solicitud.estado, ESTADOS_PARA_GESTION, "registrar una gestión")

    anterior = solicitud.estado
    solicitud.estado = EstadoSolicitud.ESPERA_GESTION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_GESTIONAR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "GESTION_REGISTRADA",
        detalle,
        anterior,
        VisibilidadEvento.INTERNA,
        establecer_contexto=True,
    )


def indicar_espera_inscripcion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.SOLICITAR_INSCRIPCION,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    exigir_estado(
        solicitud.estado,
        ESTADOS_PARA_ESPERA_INSCRIPCION,
        "indicar un intento de inscripción",
    )

    transition = _managed_seat_transition(solicitud)
    if transition is not None:
        if solicitud.estado != EstadoSolicitud.ESPERA_GESTION:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    "Registre primero la gestión que habilita el cupo de la "
                    "sección solicitada"
                ),
            )
        student = db.get(Estudiante, solicitud.estudiante_id)
        if student is None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Referencia estudiantil inválida",
            )
        try:
            get_scenario_simulation_port().advance_scenario(
                simulation_id=settings.simulation_id,
                student_id=student.banner_student_id,
                demo_run_id=solicitud.demo_run_id,
                transition=transition,
                idempotency_key=(
                    f"{solicitud.demo_run_id}:request:{solicitud.id}:{transition}"
                ),
            )
            refresh_sections(
                db,
                _requested_sections(solicitud),
                critical=True,
            )
        except BannerError as error:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "No se pudo habilitar el cupo sintético. El caso permanece "
                    "abierto."
                ),
            ) from error

    anterior = solicitud.estado
    solicitud.estado = EstadoSolicitud.ESPERA_INSCRIPCION
    solicitud.accion_pendiente = AccionPendiente.ESTUDIANTE_INSCRIBIR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "ESPERA_INSCRIPCION",
        detalle,
        anterior,
        establecer_contexto=True,
    )


def reportar_intento_inscripcion(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    resultado: ResultadoIntentoInscripcion,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_estudiante_propietario(db, solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if (
        solicitud.estado != EstadoSolicitud.ESPERA_INSCRIPCION
        or solicitud.accion_pendiente != AccionPendiente.ESTUDIANTE_INSCRIBIR
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El caso no está esperando el intento de inscripción del estudiante",
        )

    anterior = solicitud.estado
    if resultado == ResultadoIntentoInscripcion.LOGRADA:
        ahora = ahora_utc()
        alternativa = (
            db.get(Alternativa, solicitud.alternativa_inscripcion_id)
            if solicitud.alternativa_inscripcion_id is not None
            else None
        )
        observacion = detalle or "Sin observación adicional."
        solicitud.estado = EstadoSolicitud.CERRADA
        solicitud.accion_pendiente = None
        solicitud.resultado = (
            ResultadoSolicitud.OTRA_MATERIA
            if alternativa and alternativa.tipo == TipoAlternativa.OTRO_CURSO
            else ResultadoSolicitud.MATERIA_SOLICITADA
        )
        solicitud.fuente_resultado = FuenteResultado.ESTUDIANTE
        solicitud.detalle_resultado = (
            "El estudiante informó que logró inscribirse. "
            "Este registro conserva su declaración y no constituye una "
            "verificación de Banner. "
            + f"Observación: {observacion}"
        )
        solicitud.registrado_resultado_por = user.id
        solicitud.resultado_en = ahora
        solicitud.cerrado_en = ahora
        solicitud.alternativa_inscripcion_id = None
        return _confirmar_accion(
            db,
            solicitud,
            user.id,
            "INSCRIPCION_LOGRADA_REPORTADA",
            (
                "Declaración del estudiante: logró inscribirse. "
                "Este reporte no constituye una verificación de Banner. "
                + f"Observación: {observacion}"
            ),
            anterior,
        )

    active_alternative = (
        db.get(Alternativa, solicitud.alternativa_inscripcion_id)
        if solicitud.alternativa_inscripcion_id is not None
        else None
    )
    if (
        active_alternative is not None
        and is_provider_backed_period(solicitud.periodo)
    ):
        try:
            refresh_sections(
                db,
                [item.seccion for item in active_alternative.componentes],
                critical=False,
            )
            current_context = refresh_academic_context(
                db,
                solicitud,
                critical=False,
            )
            save_verification(
                db,
                solicitud,
                purpose="ENROLLMENT_PROBLEM_REPORTED",
                context=current_context.value,
            )
        except BannerError:
            # El reporte pertenece al estudiante y no se descarta por una
            # caída del proveedor; coordinación verá el último corte local.
            pass
    _superar_intento_alternativa(db, solicitud, ahora_utc())
    solicitud.estado = EstadoSolicitud.EN_REVISION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "PROBLEMA_INSCRIPCION_REPORTADO",
        f"El estudiante informó que el problema continúa. Observación: {detalle}",
        anterior,
        establecer_contexto=True,
    )


def cerrar(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    resultado: ResultadoSolicitud,
    fuente_resultado: FuenteResultado,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.CERRAR,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    exigir_estado(solicitud.estado, ESTADOS_PARA_CIERRE, "cerrar el caso")

    if fuente_resultado == FuenteResultado.BANNER:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "La fuente BANNER está reservada para una integración futura "
                "y no puede registrarse manualmente"
            ),
        )

    if (
        resultado == ResultadoSolicitud.DESCONOCIDO
        and fuente_resultado != FuenteResultado.SIN_CONFIRMACION
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El resultado DESCONOCIDO debe usar la fuente SIN_CONFIRMACION",
        )

    if (
        is_provider_backed_period(solicitud.periodo)
    ):
        try:
            context_result = refresh_academic_context(db, solicitud, critical=True)
            save_verification(
                db,
                solicitud,
                purpose="CASE_CLOSE",
                context=context_result.value,
            )
        except BannerError as error:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "No se pudo revalidar el estado académico vigente. "
                    "El caso no fue cerrado."
                ),
            ) from error

    anterior = solicitud.estado
    ahora = ahora_utc()
    solicitud.estado = EstadoSolicitud.CERRADA
    solicitud.accion_pendiente = None
    solicitud.resultado = resultado
    solicitud.fuente_resultado = fuente_resultado
    solicitud.detalle_resultado = detalle
    solicitud.registrado_resultado_por = user.id
    solicitud.resultado_en = ahora
    solicitud.cerrado_en = ahora
    _resolver_pendientes_al_terminar(
        db,
        solicitud,
        ahora,
        cancelacion=False,
    )
    evento_detalle = (
        f"Resultado: {resultado.value}. Fuente: {fuente_resultado.value}. "
        f"Detalle: {detalle}"
    )
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "CASO_CERRADO",
        evento_detalle,
        anterior,
    )


def reabrir(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.REABRIR,
    )
    _exigir_version(solicitud, version)
    if solicitud.estado != EstadoSolicitud.CERRADA:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se puede reabrir un caso cerrado",
        )

    anterior = solicitud.estado
    resultado_anterior = solicitud.resultado.value if solicitud.resultado else "SIN_RESULTADO"
    fuente_anterior = (
        solicitud.fuente_resultado.value
        if solicitud.fuente_resultado
        else "SIN_FUENTE"
    )
    detalle_anterior = solicitud.detalle_resultado or "Sin detalle"
    solicitud.estado = EstadoSolicitud.EN_REVISION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
    solicitud.responsable_id = user.id
    solicitud.asignado_por_id = user.id
    solicitud.asignado_en = ahora_utc()
    solicitud.resultado = None
    solicitud.fuente_resultado = None
    solicitud.detalle_resultado = None
    solicitud.registrado_resultado_por = None
    solicitud.resultado_en = None
    solicitud.cerrado_en = None
    solicitud.alternativa_inscripcion_id = None
    evento_detalle = (
        f"Justificación: {detalle}. Resultado anterior: {resultado_anterior}. "
        f"Fuente anterior: {fuente_anterior}. Detalle anterior: {detalle_anterior}"
    )
    try:
        return _confirmar_accion(
            db,
            solicitud,
            user.id,
            "CASO_REABIERTO",
            evento_detalle,
            anterior,
            establecer_contexto=True,
        )
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede reabrir porque ya existe otra solicitud abierta "
                "para el mismo curso y periodo"
            ),
        )


def cancelar(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    version: int,
    detalle: str,
) -> Solicitud:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_estudiante_propietario(db, solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)

    anterior = solicitud.estado
    ahora = ahora_utc()
    solicitud.estado = EstadoSolicitud.CANCELADA
    solicitud.accion_pendiente = None
    solicitud.resultado = ResultadoSolicitud.DESISTIMIENTO
    solicitud.fuente_resultado = FuenteResultado.ESTUDIANTE
    solicitud.detalle_resultado = detalle
    solicitud.registrado_resultado_por = user.id
    solicitud.resultado_en = ahora
    solicitud.cerrado_en = ahora
    _resolver_pendientes_al_terminar(
        db,
        solicitud,
        ahora,
        cancelacion=True,
    )
    return _confirmar_accion(
        db,
        solicitud,
        user.id,
        "SOLICITUD_CANCELADA",
        detalle,
        anterior,
    )
