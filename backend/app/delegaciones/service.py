from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from math import floor

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.auth.models import Estudiante, Usuario
from app.catalogo.models import CoordinadorUnidad, Curso, UnidadAcademica
from app.delegaciones.models import (
    DelegacionUnidad,
    PlanAsignacionUnidad,
    ReglaAsignacionUnidad,
)
from app.delegaciones.schemas import (
    AlcanceAplicacionPlan,
    MovimientoAsignacionOut,
    PlanAsignacionUpdate,
    Potestad,
    PrevisualizacionDistribucionOut,
    ReglaAsignacionIn,
)
from app.solicitudes.models import (
    EstadoSolicitud,
    EventoSolicitud,
    Solicitud,
    VisibilidadEvento,
)


TODAS_LAS_POTESTADES = frozenset(Potestad)

ETIQUETAS_POTESTADES: dict[Potestad, tuple[str, str]] = {
    Potestad.VER_CASOS: (
        "Ver casos",
        "Consultar la bandeja, el detalle y el historial interno de la unidad.",
    ),
    Potestad.TOMAR_CASO: (
        "Tomar casos",
        "Asignarse un caso que todavía no tiene responsable.",
    ),
    Potestad.PEDIR_ACLARACION: (
        "Pedir aclaraciones",
        "Solicitar información adicional al estudiante responsable del caso.",
    ),
    Potestad.REGISTRAR_GESTION: (
        "Registrar gestiones",
        "Añadir una gestión interna y dejar el caso en espera de coordinación.",
    ),
    Potestad.SOLICITAR_INSCRIPCION: (
        "Solicitar intento de inscripción",
        "Indicar al estudiante que intente inscribirse y reporte el resultado.",
    ),
    Potestad.PROPONER_ALTERNATIVA: (
        "Proponer alternativas",
        "Preparar y publicar alternativas académicas cuando estén habilitadas.",
    ),
    Potestad.CERRAR: (
        "Cerrar casos",
        "Registrar el resultado final y cerrar un caso asignado.",
    ),
    Potestad.REABRIR: (
        "Reabrir casos",
        "Reabrir un caso cerrado con una justificación auditable.",
    ),
    Potestad.ASIGNAR_CASOS: (
        "Asignar casos",
        "Asignar, reasignar o retirar la persona responsable de un caso.",
    ),
    Potestad.VER_CONTEXTO_ACADEMICO: (
        "Ver contexto académico",
        "Consultar el horario y la cobertura de datos académicos del estudiante.",
    ),
}


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


def unidades_coordinadas(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(CoordinadorUnidad.unidad_id).where(
                CoordinadorUnidad.usuario_id == user_id,
                CoordinadorUnidad.activo.is_(True),
            )
        )
    )


def coordina_unidad(db: Session, user_id: int, unidad_id: int) -> bool:
    return unidad_id in unidades_coordinadas(db, user_id)


def _delegacion_activa(
    db: Session,
    user_id: int,
    unidad_id: int,
) -> DelegacionUnidad | None:
    return db.scalar(
        select(DelegacionUnidad).where(
            DelegacionUnidad.asistente_id == user_id,
            DelegacionUnidad.unidad_id == unidad_id,
            DelegacionUnidad.activa.is_(True),
        )
    )


def potestades_en_unidad(
    db: Session,
    user_id: int,
    unidad_id: int,
) -> set[Potestad]:
    if coordina_unidad(db, user_id, unidad_id):
        return set(TODAS_LAS_POTESTADES)
    delegacion = _delegacion_activa(db, user_id, unidad_id)
    if delegacion is None:
        return set()
    return {
        Potestad(codigo)
        for codigo in delegacion.permisos
        if codigo in Potestad._value2member_map_
    }


def tiene_potestad(
    db: Session,
    user_id: int,
    unidad_id: int,
    potestad: Potestad,
) -> bool:
    return potestad in potestades_en_unidad(db, user_id, unidad_id)


def exigir_potestad(
    db: Session,
    user_id: int,
    unidad_id: int,
    potestad: Potestad,
) -> None:
    if not tiene_potestad(db, user_id, unidad_id, potestad):
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")


def unidades_con_potestad(
    db: Session,
    user_id: int,
    potestad: Potestad,
) -> set[int]:
    unidades = unidades_coordinadas(db, user_id)
    delegaciones = db.scalars(
        select(DelegacionUnidad).where(
            DelegacionUnidad.asistente_id == user_id,
            DelegacionUnidad.activa.is_(True),
        )
    )
    for delegacion in delegaciones:
        if potestad.value in delegacion.permisos:
            unidades.add(delegacion.unidad_id)
    return unidades


def es_colaborador(db: Session, user_id: int) -> bool:
    delegaciones = db.scalars(
        select(DelegacionUnidad).where(
            DelegacionUnidad.asistente_id == user_id,
            DelegacionUnidad.activa.is_(True),
        )
    )
    return any(
        Potestad.VER_CASOS.value in delegacion.permisos
        for delegacion in delegaciones
    )


def usuarios_con_potestad(
    db: Session,
    unidad_id: int,
    potestad: Potestad,
) -> list[Usuario]:
    usuarios: dict[int, Usuario] = {}
    coordinadores = db.scalars(
        select(Usuario)
        .join(
            CoordinadorUnidad,
            CoordinadorUnidad.usuario_id == Usuario.id,
        )
        .where(
            CoordinadorUnidad.unidad_id == unidad_id,
            CoordinadorUnidad.activo.is_(True),
            Usuario.activo.is_(True),
        )
        .order_by(Usuario.id)
    )
    for usuario in coordinadores:
        usuarios[usuario.id] = usuario

    delegaciones = db.scalars(
        select(DelegacionUnidad).where(
            DelegacionUnidad.unidad_id == unidad_id,
            DelegacionUnidad.activa.is_(True),
        )
    )
    for delegacion in delegaciones:
        if (
            potestad.value in delegacion.permisos
            and delegacion.asistente.activo
        ):
            usuarios[delegacion.asistente_id] = delegacion.asistente
    return [usuarios[user_id] for user_id in sorted(usuarios)]


def _validar_permisos(permisos: list[Potestad]) -> list[str]:
    seleccionados = set(permisos)
    if Potestad.VER_CASOS not in seleccionados:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Toda delegación debe incluir la potestad VER_CASOS",
        )
    return [
        permiso.value
        for permiso in Potestad
        if permiso in seleccionados
    ]


def _exigir_coordinador_directo(
    db: Session,
    user_id: int,
    unidad_id: int,
) -> None:
    if not coordina_unidad(db, user_id, unidad_id):
        raise HTTPException(status_code=404, detail="Unidad no encontrada")


def _validar_asistente(
    db: Session,
    asistente_id: int,
    coordinador_id: int,
) -> Usuario:
    asistente = db.get(Usuario, asistente_id)
    if not asistente or not asistente.activo:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="La persona seleccionada no es una usuaria activa",
        )
    if asistente_id == coordinador_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No puedes delegarte potestades a ti mismo",
        )
    if db.scalar(
        select(Estudiante.id).where(Estudiante.usuario_id == asistente_id)
    ) is not None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="No se pueden delegar potestades de coordinación a un estudiante",
        )
    return asistente


def listar_delegaciones(
    db: Session,
    coordinador_id: int,
    *,
    unidad_id: int | None,
    incluir_inactivas: bool,
) -> list[DelegacionUnidad]:
    unidades = unidades_coordinadas(db, coordinador_id)
    if unidad_id is not None:
        _exigir_coordinador_directo(db, coordinador_id, unidad_id)
        unidades = {unidad_id}
    if not unidades:
        return []
    filtros = [DelegacionUnidad.unidad_id.in_(unidades)]
    if not incluir_inactivas:
        filtros.append(DelegacionUnidad.activa.is_(True))
    return list(
        db.scalars(
            select(DelegacionUnidad)
            .where(*filtros)
            .order_by(
                DelegacionUnidad.activa.desc(),
                DelegacionUnidad.otorgada_en.desc(),
                DelegacionUnidad.id.desc(),
            )
        ).unique()
    )


def listar_unidades_coordinadas(
    db: Session,
    coordinador_id: int,
) -> list[UnidadAcademica]:
    ids = unidades_coordinadas(db, coordinador_id)
    if not ids:
        return []
    return list(
        db.scalars(
            select(UnidadAcademica)
            .where(
                UnidadAcademica.id.in_(ids),
                UnidadAcademica.activa.is_(True),
            )
            .order_by(UnidadAcademica.codigo)
        )
    )


def listar_candidatos(
    db: Session,
    coordinador_id: int,
    unidad_id: int,
) -> list[tuple[Usuario, bool]]:
    _exigir_coordinador_directo(db, coordinador_id, unidad_id)
    activos = set(
        db.scalars(
            select(DelegacionUnidad.asistente_id).where(
                DelegacionUnidad.unidad_id == unidad_id,
                DelegacionUnidad.activa.is_(True),
            )
        )
    )
    usuarios = db.scalars(
        select(Usuario)
        .outerjoin(Estudiante, Estudiante.usuario_id == Usuario.id)
        .where(
            Usuario.activo.is_(True),
            Usuario.id != coordinador_id,
            Estudiante.usuario_id.is_(None),
        )
        .order_by(Usuario.nombre, Usuario.id)
    )
    return [(usuario, usuario.id in activos) for usuario in usuarios]


def crear_delegacion(
    db: Session,
    coordinador_id: int,
    *,
    unidad_id: int,
    asistente_id: int,
    permisos: list[Potestad],
) -> DelegacionUnidad:
    _exigir_coordinador_directo(db, coordinador_id, unidad_id)
    unidad = db.get(UnidadAcademica, unidad_id)
    if not unidad or not unidad.activa:
        raise HTTPException(status_code=404, detail="Unidad no encontrada")
    _validar_asistente(db, asistente_id, coordinador_id)
    delegacion = DelegacionUnidad(
        unidad_id=unidad_id,
        coordinador_id=coordinador_id,
        asistente_id=asistente_id,
        permisos=_validar_permisos(permisos),
        activa=True,
    )
    db.add(delegacion)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La persona ya tiene una delegación activa en esta unidad",
        )
    db.refresh(delegacion)
    return delegacion


def actualizar_delegacion(
    db: Session,
    coordinador_id: int,
    delegacion_id: int,
    permisos: list[Potestad],
) -> DelegacionUnidad:
    anterior = db.scalar(
        select(DelegacionUnidad)
        .where(
            DelegacionUnidad.id == delegacion_id,
            DelegacionUnidad.activa.is_(True),
        )
        .with_for_update(of=DelegacionUnidad)
    )
    if anterior is None:
        raise HTTPException(status_code=404, detail="Delegación no encontrada")
    _exigir_coordinador_directo(db, coordinador_id, anterior.unidad_id)
    nuevos_permisos = _validar_permisos(permisos)
    if anterior.permisos == nuevos_permisos:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La delegación ya tiene esas potestades",
        )

    momento = ahora_utc()
    anterior.activa = False
    anterior.revocada_en = momento
    anterior.motivo_revocacion = "Potestades reemplazadas por una nueva versión"
    db.flush()
    nueva = DelegacionUnidad(
        unidad_id=anterior.unidad_id,
        coordinador_id=coordinador_id,
        asistente_id=anterior.asistente_id,
        permisos=nuevos_permisos,
        activa=True,
        otorgada_en=momento,
    )
    db.add(nueva)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No fue posible actualizar la delegación por un cambio concurrente",
        )
    db.refresh(nueva)
    return nueva


def obtener_contexto_distribucion(
    db: Session,
    coordinador_id: int,
    unidad_id: int,
) -> tuple[
    UnidadAcademica,
    list[Usuario],
    list[Curso],
    PlanAsignacionUnidad | None,
]:
    _exigir_coordinador_directo(db, coordinador_id, unidad_id)
    unidad = db.get(UnidadAcademica, unidad_id)
    if unidad is None or not unidad.activa:
        raise HTTPException(status_code=404, detail="Unidad no encontrada")
    participantes = usuarios_con_potestad(
        db,
        unidad_id,
        Potestad.VER_CASOS,
    )
    cursos = list(
        db.scalars(
            select(Curso)
            .where(Curso.unidad_id == unidad_id, Curso.activo.is_(True))
            .order_by(Curso.codigo, Curso.id)
        )
    )
    plan = db.scalar(
        select(PlanAsignacionUnidad).where(
            PlanAsignacionUnidad.unidad_id == unidad_id,
            PlanAsignacionUnidad.activo.is_(True),
        )
    )
    if plan is not None:
        # Fuerza la carga mientras la sesión sigue disponible para que el
        # esquema de salida conserve la fotografía completa del plan.
        list(plan.reglas)
    return unidad, participantes, cursos, plan


def _validar_reglas_asignacion(
    db: Session,
    unidad_id: int,
    reglas: list[ReglaAsignacionIn],
) -> list[ReglaAsignacionIn]:
    participantes = {
        usuario.id
        for usuario in usuarios_con_potestad(
            db,
            unidad_id,
            Potestad.VER_CASOS,
        )
    }
    responsables = {regla.responsable_id for regla in reglas}
    if not responsables.issubset(participantes):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Todas las personas del reparto deben tener acceso vigente "
                "a los casos de la unidad"
            ),
        )

    curso_ids = {regla.curso_id for regla in reglas if regla.curso_id is not None}
    cursos_validos = set(
        db.scalars(
            select(Curso.id).where(
                Curso.id.in_(curso_ids),
                Curso.unidad_id == unidad_id,
                Curso.activo.is_(True),
            )
        )
    ) if curso_ids else set()
    if curso_ids != cursos_validos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Todas las materias del reparto deben pertenecer a la unidad",
        )

    claves: set[tuple[int | None, int]] = set()
    totales: dict[int | None, int] = {}
    for regla in reglas:
        clave = (regla.curso_id, regla.responsable_id)
        if clave in claves:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Una persona no puede repetirse dentro del mismo reparto",
            )
        claves.add(clave)
        totales[regla.curso_id] = (
            totales.get(regla.curso_id, 0) + regla.porcentaje
        )

    if None not in totales:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="El plan debe repartir el 100% de las materias sin regla específica",
        )
    incompletos = [
        curso_id
        for curso_id, total in totales.items()
        if total != 100
    ]
    if incompletos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Cada reparto debe sumar exactamente 100%; revisa el reparto "
                "general y cada materia específica"
            ),
        )
    return sorted(
        reglas,
        key=lambda item: (
            item.curso_id is not None,
            item.curso_id or 0,
            item.responsable_id,
        ),
    )


@dataclass
class _AsignacionPlanificada:
    solicitud: Solicitud
    responsable_id: int
    curso_regla_id: int | None


@dataclass
class _CalculoDistribucion:
    preview: PrevisualizacionDistribucionOut
    asignaciones: list[_AsignacionPlanificada]


def _objetivos_por_porcentaje(
    cantidad: int,
    reglas: list[ReglaAsignacionIn],
) -> dict[int, int]:
    exactos = {
        regla.responsable_id: cantidad * regla.porcentaje / 100
        for regla in reglas
    }
    objetivos = {
        responsable_id: floor(valor)
        for responsable_id, valor in exactos.items()
    }
    faltantes = cantidad - sum(objetivos.values())
    orden = sorted(
        reglas,
        key=lambda regla: (
            -(exactos[regla.responsable_id] - objetivos[regla.responsable_id]),
            regla.responsable_id,
        ),
    )
    for regla in orden[:faltantes]:
        objetivos[regla.responsable_id] += 1
    return objetivos


def _planificar_grupo(
    solicitudes: list[Solicitud],
    reglas: list[ReglaAsignacionIn],
    curso_regla_id: int | None,
) -> list[_AsignacionPlanificada]:
    if not solicitudes:
        return []
    objetivos = _objetivos_por_porcentaje(len(solicitudes), reglas)
    responsables = set(objetivos)
    por_responsable: dict[int, list[Solicitud]] = {
        responsable_id: [] for responsable_id in responsables
    }
    restantes: list[Solicitud] = []
    for solicitud in sorted(
        solicitudes,
        key=lambda item: (item.creado_en, item.id),
    ):
        if solicitud.responsable_id in responsables:
            por_responsable[solicitud.responsable_id].append(solicitud)
        else:
            restantes.append(solicitud)

    resultado: list[_AsignacionPlanificada] = []
    deficit: list[int] = []
    for responsable_id in sorted(responsables):
        actuales = por_responsable[responsable_id]
        conservar = actuales[: objetivos[responsable_id]]
        restantes.extend(actuales[objetivos[responsable_id] :])
        resultado.extend(
            _AsignacionPlanificada(item, responsable_id, curso_regla_id)
            for item in conservar
        )
        deficit.extend(
            [responsable_id] * (objetivos[responsable_id] - len(conservar))
        )

    # Los casos sin responsable se asignan primero; los ya atendidos solo se
    # mueven cuando exceden la cuota necesaria para cumplir el reparto.
    restantes.sort(
        key=lambda item: (
            item.responsable_id is not None,
            item.creado_en,
            item.id,
        )
    )
    for solicitud, responsable_id in zip(restantes, deficit, strict=True):
        resultado.append(
            _AsignacionPlanificada(solicitud, responsable_id, curso_regla_id)
        )
    return resultado


def _calcular_distribucion(
    db: Session,
    unidad_id: int,
    data: PlanAsignacionUpdate,
    reglas_validadas: list[ReglaAsignacionIn],
) -> _CalculoDistribucion:
    abiertas = list(
        db.scalars(
            select(Solicitud)
            .where(
                Solicitud.unidad_id == unidad_id,
                Solicitud.estado.notin_(
                    [EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA]
                ),
            )
            .order_by(Solicitud.creado_en, Solicitud.id)
        ).unique()
    )
    exclusiones = set(data.excluir_solicitud_ids)
    excluidas = [item for item in abiertas if item.id in exclusiones]
    elegibles = [item for item in abiertas if item.id not in exclusiones]
    if data.alcance_aplicacion == AlcanceAplicacionPlan.SOLO_NUEVAS:
        elegibles = []
    elif data.alcance_aplicacion == AlcanceAplicacionPlan.SIN_ASIGNAR:
        elegibles = [item for item in elegibles if item.responsable_id is None]

    protegidas_omitidas = [
        item
        for item in elegibles
        if item.asignacion_manual_protegida and not data.incluir_protegidas
    ]
    if not data.incluir_protegidas:
        elegibles = [
            item for item in elegibles if not item.asignacion_manual_protegida
        ]

    cursos_especificos = {
        regla.curso_id
        for regla in reglas_validadas
        if regla.curso_id is not None
    }
    grupos: dict[int | None, list[Solicitud]] = {}
    for solicitud in elegibles:
        clave = (
            solicitud.curso_id
            if solicitud.curso_id in cursos_especificos
            else None
        )
        grupos.setdefault(clave, []).append(solicitud)

    asignaciones: list[_AsignacionPlanificada] = []
    for curso_regla_id, solicitudes in sorted(
        grupos.items(),
        key=lambda item: (item[0] is not None, item[0] or 0),
    ):
        reglas_grupo = [
            regla
            for regla in reglas_validadas
            if regla.curso_id == curso_regla_id
        ]
        asignaciones.extend(
            _planificar_grupo(solicitudes, reglas_grupo, curso_regla_id)
        )

    nombres = {
        usuario.id: usuario.nombre
        for usuario in usuarios_con_potestad(
            db,
            unidad_id,
            Potestad.VER_CASOS,
        )
    }
    movimientos = [
        MovimientoAsignacionOut(
            solicitud_id=item.solicitud.id,
            codigo_publico=item.solicitud.codigo_publico,
            curso_id=item.solicitud.curso_id,
            curso_codigo=item.solicitud.curso.codigo,
            estado=item.solicitud.estado.value,
            responsable_actual_id=item.solicitud.responsable_id,
            responsable_actual_nombre=(
                item.solicitud.responsable.nombre
                if item.solicitud.responsable is not None
                else None
            ),
            responsable_propuesto_id=item.responsable_id,
            responsable_propuesto_nombre=nombres[item.responsable_id],
            protegida=item.solicitud.asignacion_manual_protegida,
        )
        for item in sorted(asignaciones, key=lambda value: value.solicitud.id)
        if item.solicitud.responsable_id != item.responsable_id
    ]
    preview = PrevisualizacionDistribucionOut(
        alcance_aplicacion=data.alcance_aplicacion,
        casos_abiertos=len(abiertas),
        casos_considerados=len(asignaciones),
        casos_sin_cambio=len(asignaciones) - len(movimientos),
        casos_excluidos=len(excluidas),
        casos_protegidos_omitidos=len(protegidas_omitidas),
        movimientos=movimientos,
    )
    return _CalculoDistribucion(preview=preview, asignaciones=asignaciones)


def previsualizar_plan_asignacion(
    db: Session,
    coordinador_id: int,
    unidad_id: int,
    data: PlanAsignacionUpdate,
) -> PrevisualizacionDistribucionOut:
    _exigir_coordinador_directo(db, coordinador_id, unidad_id)
    reglas_validadas = _validar_reglas_asignacion(db, unidad_id, data.reglas)
    return _calcular_distribucion(
        db,
        unidad_id,
        data,
        reglas_validadas,
    ).preview


def guardar_plan_asignacion(
    db: Session,
    coordinador_id: int,
    unidad_id: int,
    data: PlanAsignacionUpdate,
) -> PlanAsignacionUnidad:
    _exigir_coordinador_directo(db, coordinador_id, unidad_id)
    reglas_validadas = _validar_reglas_asignacion(db, unidad_id, data.reglas)
    calculo = _calcular_distribucion(
        db,
        unidad_id,
        data,
        reglas_validadas,
    )
    anterior = db.scalar(
        select(PlanAsignacionUnidad)
        .where(
            PlanAsignacionUnidad.unidad_id == unidad_id,
            PlanAsignacionUnidad.activo.is_(True),
        )
        .with_for_update(of=PlanAsignacionUnidad)
    )
    fotografia = {
        (item.curso_id, item.responsable_id, item.porcentaje)
        for item in reglas_validadas
    }
    if (
        anterior is not None
        and data.alcance_aplicacion == AlcanceAplicacionPlan.SOLO_NUEVAS
        and fotografia == {
            (item.curso_id, item.responsable_id, item.porcentaje)
            for item in anterior.reglas
        }
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="El plan ya utiliza exactamente esa distribución",
        )

    momento = ahora_utc()
    if anterior is not None:
        anterior.activo = False
        anterior.reemplazado_en = momento
        db.flush()

    plan = PlanAsignacionUnidad(
        unidad_id=unidad_id,
        creado_por_id=coordinador_id,
        activo=True,
        creado_en=momento,
        alcance_aplicacion=data.alcance_aplicacion.value,
        incluir_protegidas=data.incluir_protegidas,
        excluir_solicitud_ids=data.excluir_solicitud_ids,
        casos_considerados=calculo.preview.casos_considerados,
        casos_reasignados=len(calculo.preview.movimientos),
    )
    db.add(plan)
    db.flush()
    nuevas_reglas = [
        ReglaAsignacionUnidad(
            plan_id=plan.id,
            responsable_id=regla.responsable_id,
            curso_id=regla.curso_id,
            porcentaje=regla.porcentaje,
        )
        for regla in reglas_validadas
    ]
    db.add_all(nuevas_reglas)
    db.flush()
    reglas_por_clave = {
        (regla.curso_id, regla.responsable_id): regla
        for regla in nuevas_reglas
    }
    for item in calculo.asignaciones:
        solicitud = item.solicitud
        responsable_anterior = solicitud.responsable
        estado_anterior = solicitud.estado
        regla = reglas_por_clave[(item.curso_regla_id, item.responsable_id)]
        cambio_responsable = solicitud.responsable_id != item.responsable_id
        solicitud.responsable_id = item.responsable_id
        solicitud.asignado_por_id = coordinador_id
        solicitud.asignado_en = momento
        solicitud.regla_asignacion_id = regla.id
        solicitud.regla_asignacion_origen_id = regla.id
        solicitud.asignacion_manual_protegida = False
        if solicitud.estado == EstadoSolicitud.RECIBIDA:
            solicitud.estado = EstadoSolicitud.EN_REVISION
        solicitud.version += 1
        responsable_nuevo = regla.responsable
        if cambio_responsable:
            detalle = (
                f"El plan #{plan.id} reasignó el caso de "
                f"{responsable_anterior.nombre if responsable_anterior else 'sin responsable'} "
                f"a {responsable_nuevo.nombre}."
            )
            tipo = "ASIGNACION_POR_PLAN"
        else:
            detalle = (
                f"El caso quedó incorporado al plan de distribución #{plan.id} "
                "sin cambiar de responsable."
            )
            tipo = "CASO_VINCULADO_PLAN"
        db.add(
            EventoSolicitud(
                solicitud=solicitud,
                autor_id=coordinador_id,
                tipo=tipo,
                estado_anterior=estado_anterior,
                estado_nuevo=solicitud.estado,
                detalle=detalle,
                visibilidad=VisibilidadEvento.INTERNA,
                creado_en=momento,
            )
        )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No fue posible guardar el reparto por un cambio concurrente",
        )
    db.refresh(plan)
    list(plan.reglas)
    return plan


def seleccionar_regla_asignacion(
    db: Session,
    *,
    unidad_id: int,
    curso_id: int,
) -> ReglaAsignacionUnidad | None:
    """Elige la siguiente regla con reparto ponderado y bloqueo del plan.

    Las reglas de materia reemplazan al reparto general. El puntaje representa
    el siguiente turno esperado; así 50/50 alterna y otros porcentajes convergen
    sin depender de un contador mutable separado de las solicitudes auditadas.
    """

    plan = db.scalar(
        select(PlanAsignacionUnidad)
        .where(
            PlanAsignacionUnidad.unidad_id == unidad_id,
            PlanAsignacionUnidad.activo.is_(True),
        )
        .with_for_update(of=PlanAsignacionUnidad)
    )
    if plan is None:
        return None

    especificas = [item for item in plan.reglas if item.curso_id == curso_id]
    candidatas = especificas or [
        item for item in plan.reglas if item.curso_id is None
    ]
    elegibles = {
        usuario.id
        for usuario in usuarios_con_potestad(
            db,
            unidad_id,
            Potestad.VER_CASOS,
        )
        if usuario.activo
    }
    candidatas = [
        item for item in candidatas if item.responsable_id in elegibles
    ]
    if not candidatas:
        return None

    regla_ids = [item.id for item in candidatas]
    conteos = dict(
        db.execute(
            select(
                Solicitud.regla_asignacion_origen_id,
                func.count(Solicitud.id),
            )
            .where(Solicitud.regla_asignacion_origen_id.in_(regla_ids))
            .group_by(Solicitud.regla_asignacion_origen_id)
        ).all()
    )
    return min(
        candidatas,
        key=lambda item: (
            (conteos.get(item.id, 0) + 1) / item.porcentaje,
            item.id,
        ),
    )


def _desactivar_plan_si_incluye(
    db: Session,
    *,
    unidad_id: int,
    responsable_id: int,
    momento: datetime,
) -> bool:
    plan = db.scalar(
        select(PlanAsignacionUnidad)
        .join(ReglaAsignacionUnidad)
        .where(
            PlanAsignacionUnidad.unidad_id == unidad_id,
            PlanAsignacionUnidad.activo.is_(True),
            ReglaAsignacionUnidad.responsable_id == responsable_id,
        )
        .with_for_update(of=PlanAsignacionUnidad)
    )
    if plan is None:
        return False
    plan.activo = False
    plan.reemplazado_en = momento
    return True


def revocar_delegacion(
    db: Session,
    coordinador_id: int,
    delegacion_id: int,
    motivo: str,
) -> tuple[DelegacionUnidad, int, bool]:
    delegacion = db.scalar(
        select(DelegacionUnidad)
        .where(
            DelegacionUnidad.id == delegacion_id,
            DelegacionUnidad.activa.is_(True),
        )
        .with_for_update(of=DelegacionUnidad)
    )
    if delegacion is None:
        raise HTTPException(status_code=404, detail="Delegación no encontrada")
    _exigir_coordinador_directo(db, coordinador_id, delegacion.unidad_id)

    momento = ahora_utc()
    delegacion.activa = False
    delegacion.revocada_en = momento
    delegacion.motivo_revocacion = motivo.strip()
    plan_desactivado = _desactivar_plan_si_incluye(
        db,
        unidad_id=delegacion.unidad_id,
        responsable_id=delegacion.asistente_id,
        momento=momento,
    )
    casos = list(
        db.scalars(
            select(Solicitud)
            .where(
                Solicitud.unidad_id == delegacion.unidad_id,
                Solicitud.responsable_id == delegacion.asistente_id,
                Solicitud.estado.notin_(
                    [EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA]
                ),
            )
            .with_for_update(of=Solicitud)
        )
    )
    for solicitud in casos:
        estado = solicitud.estado
        solicitud.responsable_id = None
        solicitud.asignado_por_id = None
        solicitud.asignado_en = None
        solicitud.regla_asignacion_id = None
        solicitud.asignacion_manual_protegida = True
        solicitud.version += 1
        db.add(
            EventoSolicitud(
                solicitud=solicitud,
                autor_id=coordinador_id,
                tipo="RESPONSABLE_DESASIGNADO_POR_REVOCACION",
                estado_anterior=estado,
                estado_nuevo=estado,
                detalle=(
                    "La persona responsable perdió su delegación activa; "
                    "el caso quedó sin asignar."
                ),
                visibilidad=VisibilidadEvento.INTERNA,
            )
        )
    db.commit()
    db.refresh(delegacion)
    return delegacion, len(casos), plan_desactivado

