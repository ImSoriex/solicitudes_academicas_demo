from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.academico.conflicts import BloqueComparable, detectar_cruces
from app.academico.linkages import ligaduras_faltantes
from app.academico.schemas import EstadoCobertura
from app.academico.service import (
    horarios_secciones_al_corte,
    obtener_horario_estudiante,
)
from app.alternativas.models import (
    Alternativa,
    AlternativaSeccion,
    EstadoAlternativa,
    TipoAlternativa,
    ahora_utc,
)
from app.alternativas.schemas import (
    AlternativaBaseIn,
    AlternativaComponenteOut,
    AlternativaOut,
    AlternativaPreviewOut,
    AlternativaRespuestaIn,
    DecisionAlternativa,
    SeccionAlternativaOut,
)
from app.auth.models import Usuario
from app.catalogo.models import Seccion
from app.catalogo.serialization import serializar_secciones_con_horarios
from app.core.config import settings
from app.delegaciones.schemas import Potestad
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
    Solicitud,
)
from app.solicitudes.service import (
    _bloquear_solicitud,
    _confirmar_accion,
    _exigir_estudiante_propietario,
    _exigir_potestad_unidad,
    _exigir_responsable,
    _exigir_version,
    obtener_visible,
)
from app.solicitudes.transitions import exigir_no_terminal


DIAS = {
    1: "lunes",
    2: "martes",
    3: "miércoles",
    4: "jueves",
    5: "viernes",
    6: "sábado",
    7: "domingo",
}


def _componentes_escenario(secciones: list[Seccion]) -> set[tuple[str, int | None]]:
    return {
        (
            (item.data_context or {}).get("component"),
            (item.data_context or {}).get("component_index"),
        )
        for item in secciones
    }


def _es_primera_alternativa_perdida_cupo(
    solicitud: Solicitud,
    alternativa: Alternativa,
) -> bool:
    alternative_sections = [item.seccion for item in alternativa.componentes]
    requested_sections = list(solicitud.secciones_preferidas)
    if not requested_sections and solicitud.seccion_preferida is not None:
        requested_sections = [solicitud.seccion_preferida]
    if (
        len(alternative_sections) != 2
        or len(requested_sections) != 2
        or {item.curso.codigo for item in alternative_sections} != {"CMP-1002"}
        or {item.curso.codigo for item in requested_sections} != {"CMP-1002"}
    ):
        return False
    return (
        _componentes_escenario(requested_sections) == {("T", 1), ("J", 1)}
        and _componentes_escenario(alternative_sections) == {("T", 2), ("J", 2)}
    )


@dataclass
class EvaluacionAlternativa:
    secciones: list[Seccion]
    errores: list[str]
    advertencias: list[str]
    fuente_contexto: str | None
    corte_contexto_en: datetime | None
    cobertura_contexto: EstadoCobertura | None
    datos_obsoletos: bool

    def como_preview(self, db: Session) -> AlternativaPreviewOut:
        return AlternativaPreviewOut(
            valida=not self.errores,
            errores=self.errores,
            advertencias=self.advertencias,
            fuente_contexto=self.fuente_contexto,
            corte_contexto_en=self.corte_contexto_en,
            cobertura_contexto=self.cobertura_contexto,
            requiere_confirmacion_datos=self.datos_obsoletos,
            secciones=serializar_secciones_con_horarios(
                db,
                self.secciones,
                SeccionAlternativaOut,
            ),
        )


def serializar_alternativas(
    db: Session,
    alternativas: list[Alternativa],
) -> list[AlternativaOut]:
    secciones = list(
        {
            componente.seccion_id: componente.seccion
            for alternativa in alternativas
            for componente in alternativa.componentes
        }.values()
    )
    secciones_serializadas = serializar_secciones_con_horarios(
        db,
        secciones,
        SeccionAlternativaOut,
    )
    por_id = {
        seccion.id: serializada
        for seccion, serializada in zip(
            secciones,
            secciones_serializadas,
            strict=True,
        )
    }
    resultados: list[AlternativaOut] = []
    for alternativa in alternativas:
        componentes = [
            AlternativaComponenteOut.model_validate(componente).model_copy(
                update={"seccion": por_id[componente.seccion_id]}
            )
            for componente in alternativa.componentes
        ]
        resultados.append(
            AlternativaOut.model_validate(alternativa).model_copy(
                update={"componentes": componentes}
            )
        )
    return resultados


def serializar_alternativa(
    db: Session,
    alternativa: Alternativa,
) -> AlternativaOut:
    return serializar_alternativas(db, [alternativa])[0]


def _unicos(items: list[str]) -> list[str]:
    return list(dict.fromkeys(items))


def _estado_permite_proponer(solicitud: Solicitud) -> bool:
    if solicitud.estado in {
        EstadoSolicitud.EN_REVISION,
        EstadoSolicitud.ESPERA_GESTION,
        EstadoSolicitud.ESPERA_INSCRIPCION,
    }:
        return True
    return (
        solicitud.estado == EstadoSolicitud.ESPERA_ESTUDIANTE
        and solicitud.accion_pendiente
        == AccionPendiente.ESTUDIANTE_RESPONDER_ALTERNATIVA
    )


def _exigir_propuesta_autorizada(
    db: Session,
    solicitud: Solicitud,
    user: Usuario,
    version: int,
) -> None:
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.PROPONER_ALTERNATIVA,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    exigir_no_terminal(solicitud.estado)
    if not _estado_permite_proponer(solicitud):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                "No se puede proponer una alternativa mientras el caso "
                f"está en {solicitud.estado.value} con esa acción pendiente"
            ),
        )


def _bloques_comparables(horarios) -> list[BloqueComparable]:
    return [
        BloqueComparable(
            dia_semana=bloque.dia_semana,
            hora_inicio=bloque.hora_inicio,
            hora_fin=bloque.hora_fin,
            fecha_desde=bloque.fecha_desde,
            fecha_hasta=bloque.fecha_hasta,
            seccion_id=bloque.seccion_id,
        )
        for bloque in horarios
    ]


def validar_alternativa(
    db: Session,
    solicitud: Solicitud,
    data: AlternativaBaseIn,
) -> EvaluacionAlternativa:
    errores: list[str] = []
    advertencias: list[str] = []
    ids_unicos = list(dict.fromkeys(data.seccion_ids))
    if len(ids_unicos) != len(data.seccion_ids):
        errores.append("No se puede repetir una sección dentro de la alternativa.")

    encontradas = list(
        db.scalars(select(Seccion).where(Seccion.id.in_(ids_unicos))).unique()
    )
    por_id = {seccion.id: seccion for seccion in encontradas}
    faltantes = [seccion_id for seccion_id in ids_unicos if seccion_id not in por_id]
    if faltantes:
        errores.append(
            "No existen las secciones seleccionadas: "
            + ", ".join(str(item) for item in faltantes)
            + "."
        )
    secciones = [por_id[item] for item in ids_unicos if item in por_id]

    inactivas = [seccion.nrc for seccion in secciones if not seccion.activa]
    if inactivas:
        errores.append(
            "Las siguientes secciones están inactivas: "
            + ", ".join(inactivas)
            + "."
        )
    cursos_inactivos = sorted(
        {seccion.curso.codigo for seccion in secciones if not seccion.curso.activo}
    )
    if cursos_inactivos:
        errores.append(
            "Los siguientes cursos están inactivos: "
            + ", ".join(cursos_inactivos)
            + "."
        )
    fuera_periodo = [
        seccion.nrc
        for seccion in secciones
        if seccion.periodo_id != solicitud.periodo_id
    ]
    if fuera_periodo:
        errores.append(
            "Todas las secciones deben pertenecer al periodo de la solicitud; "
            "revisa NRC " + ", ".join(fuera_periodo) + "."
        )

    cursos = {seccion.curso_id for seccion in secciones}
    if data.tipo == TipoAlternativa.MISMO_CURSO:
        ajenas = [
            seccion.nrc
            for seccion in secciones
            if seccion.curso_id != solicitud.curso_id
        ]
        if ajenas:
            errores.append(
                "Una alternativa del mismo curso solo puede usar secciones de "
                f"{solicitud.curso.codigo}; revisa NRC "
                + ", ".join(ajenas)
                + "."
            )
        preferidas = {
            seccion.id for seccion in solicitud.secciones_preferidas
        }
        if not preferidas and solicitud.seccion_preferida_id is not None:
            preferidas = {solicitud.seccion_preferida_id}
        if preferidas and preferidas == set(ids_unicos):
            errores.append(
                "La alternativa repite exactamente la combinación solicitada; "
                "debe ofrecer al menos una sección diferente."
            )
    else:
        if solicitud.curso_id in cursos:
            errores.append(
                "Una alternativa de otro curso no puede incluir el curso solicitado."
            )
        if len(cursos) > 1:
            errores.append(
                "Todas las secciones de una alternativa deben pertenecer al mismo curso."
            )

    componentes: dict[str, list[str]] = {}
    for seccion in secciones:
        componente = seccion.componente.strip().upper()
        componentes.setdefault(componente, []).append(seccion.nrc)
    repetidos = {
        componente: nrcs
        for componente, nrcs in componentes.items()
        if len(nrcs) > 1
    }
    for componente, nrcs in sorted(repetidos.items()):
        errores.append(
            f"Solo se admite una sección por componente {componente}; "
            f"se seleccionaron NRC {', '.join(nrcs)}."
        )

    ligas = ligaduras_faltantes(secciones)
    if ligas:
        errores.append(
            "La combinación no satisface los códigos de ligadura requeridos: "
            + ", ".join(ligas)
            + "."
        )

    for seccion in secciones:
        if seccion.cupos_disponibles is None:
            advertencias.append(
                f"NRC {seccion.nrc} no tiene disponibilidad conocida."
            )
        elif seccion.cupos_disponibles <= 0:
            advertencias.append(
                f"NRC {seccion.nrc} no muestra cupos disponibles en el último corte."
            )
        if seccion.consultado_en is None or not seccion.fuente:
            advertencias.append(
                f"NRC {seccion.nrc} no tiene fuente y corte completos para su oferta."
            )

    contexto = obtener_horario_estudiante(db, solicitud, refrescar=False)
    advertencias.extend(contexto.advertencias)
    fuente = contexto.contexto.fuente if contexto.contexto else None
    corte = contexto.contexto.consultado_en if contexto.contexto else None
    cobertura = contexto.estado_cobertura

    if contexto.contexto is not None:
        horarios_candidatos = horarios_secciones_al_corte(
            db,
            [seccion.id for seccion in secciones],
            contexto.contexto.consultado_en,
        )
        existentes: list[BloqueComparable] = []
        nrc_existente: dict[int, str] = {}
        inscripciones_ids: set[int] = set()
        for inscripcion in contexto.inscripciones:
            inscripciones_ids.add(inscripcion.seccion.id)
            nrc_existente[inscripcion.seccion.id] = inscripcion.seccion.nrc
            existentes.extend(_bloques_comparables(inscripcion.seccion.horarios))

        for seccion in secciones:
            if seccion.id in inscripciones_ids:
                advertencias.append(
                    f"El corte ya muestra al estudiante inscrito en NRC {seccion.nrc}."
                )
            bloques = horarios_candidatos.get(seccion.id, [])
            if not bloques:
                advertencias.append(
                    f"NRC {seccion.nrc} no tiene horario utilizable al corte; "
                    "su compatibilidad es desconocida."
                )
                continue
            candidatos = _bloques_comparables(bloques)
            cruces = detectar_cruces(candidatos, existentes)
            for candidato, existente in cruces:
                if candidato.seccion_id == existente.seccion_id:
                    continue
                advertencias.append(
                    f"NRC {seccion.nrc} se cruza con NRC "
                    f"{nrc_existente.get(existente.seccion_id, 'desconocido')} el "
                    f"{DIAS.get(candidato.dia_semana, 'día indicado')} de "
                    f"{candidato.hora_inicio.strftime('%H:%M')} a "
                    f"{candidato.hora_fin.strftime('%H:%M')}."
                )

    return EvaluacionAlternativa(
        secciones=secciones,
        errores=_unicos(errores),
        advertencias=_unicos(advertencias),
        fuente_contexto=fuente,
        corte_contexto_en=corte,
        cobertura_contexto=cobertura,
        datos_obsoletos=contexto.datos_obsoletos,
    )


def previsualizar_alternativa(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    data: AlternativaBaseIn,
) -> AlternativaPreviewOut:
    solicitud = db.get(Solicitud, solicitud_id)
    if solicitud is None:
        raise HTTPException(status_code=404, detail="Solicitud no encontrada")
    _exigir_propuesta_autorizada(db, solicitud, user, data.version)
    return validar_alternativa(db, solicitud, data).como_preview(db)


def publicar_alternativa(
    db: Session,
    solicitud_id: int,
    user: Usuario,
    data: AlternativaBaseIn,
) -> Alternativa:
    solicitud = _bloquear_solicitud(db, solicitud_id)
    _exigir_propuesta_autorizada(db, solicitud, user, data.version)
    evaluacion = validar_alternativa(db, solicitud, data)
    if evaluacion.errores:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"errores": evaluacion.errores},
        )
    if is_provider_backed_period(solicitud.periodo):
        candidate_sections = list(
            db.scalars(
                select(Seccion).where(Seccion.id.in_(data.seccion_ids))
            ).unique()
        )
        try:
            refresh_sections(db, candidate_sections, critical=True)
            context_result = refresh_academic_context(db, solicitud, critical=True)
            save_verification(
                db,
                solicitud,
                purpose="ALTERNATIVE_PUBLICATION",
                context=context_result.value,
            )
        except BannerError as error:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "No se pudo revalidar el contexto académico vigente. "
                    "La alternativa no fue publicada."
                ),
            ) from error
    evaluacion = validar_alternativa(db, solicitud, data)
    if evaluacion.errores:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "mensaje": "La alternativa contiene errores bloqueantes",
                "errores": evaluacion.errores,
            },
        )
    if evaluacion.datos_obsoletos and not data.confirmo_datos_obsoletos:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=(
                "Revisa el horario mostrado y su fecha de actualización antes "
                "de confirmar la publicación de la alternativa"
            ),
        )

    momento = ahora_utc()
    anteriores = list(
        db.scalars(
            select(Alternativa)
            .where(
                Alternativa.solicitud_id == solicitud.id,
                Alternativa.estado == EstadoAlternativa.PENDIENTE,
            )
            .with_for_update(of=Alternativa)
        ).unique()
    )
    for anterior in anteriores:
        anterior.estado = EstadoAlternativa.SUPERADA
        anterior.superado_en = momento

    if solicitud.alternativa_inscripcion_id is not None:
        vigente = db.scalar(
            select(Alternativa)
            .where(Alternativa.id == solicitud.alternativa_inscripcion_id)
            .with_for_update(of=Alternativa)
        )
        if vigente and vigente.estado == EstadoAlternativa.ACEPTADA:
            vigente.estado = EstadoAlternativa.SUPERADA
            vigente.superado_en = momento
        solicitud.alternativa_inscripcion_id = None
    db.flush()

    alternativa = Alternativa(
        solicitud_id=solicitud.id,
        propuesta_por=user.id,
        tipo=data.tipo,
        explicacion=data.explicacion.strip(),
        estado=EstadoAlternativa.PENDIENTE,
        requiere_gestion_previa=data.requiere_gestion_previa,
        datos_obsoletos_confirmados=(
            evaluacion.datos_obsoletos and data.confirmo_datos_obsoletos
        ),
        datos_obsoletos_confirmados_por_id=(
            user.id
            if evaluacion.datos_obsoletos and data.confirmo_datos_obsoletos
            else None
        ),
        datos_obsoletos_confirmados_en=(
            momento
            if evaluacion.datos_obsoletos and data.confirmo_datos_obsoletos
            else None
        ),
        advertencias=evaluacion.advertencias,
        fuente_contexto=evaluacion.fuente_contexto,
        corte_contexto_en=evaluacion.corte_contexto_en,
        cobertura_contexto=(
            evaluacion.cobertura_contexto.value
            if evaluacion.cobertura_contexto
            else None
        ),
    )
    alternativa.componentes = [
        AlternativaSeccion(seccion_id=seccion.id, orden=orden)
        for orden, seccion in enumerate(evaluacion.secciones, start=1)
    ]
    db.add(alternativa)
    db.flush()

    estado_anterior = solicitud.estado
    solicitud.estado = EstadoSolicitud.ESPERA_ESTUDIANTE
    solicitud.accion_pendiente = (
        AccionPendiente.ESTUDIANTE_RESPONDER_ALTERNATIVA
    )
    reemplazadas = len(anteriores)
    detalle = (
        f"Se propuso la alternativa #{alternativa.id} con "
        f"{len(evaluacion.secciones)} sección(es). "
        f"Explicación: {alternativa.explicacion}"
    )
    if reemplazadas:
        detalle += f" Sustituyó {reemplazadas} propuesta(s) pendiente(s)."
    if alternativa.datos_obsoletos_confirmados:
        detalle += (
            " Coordinación confirmó manualmente la revisión de los datos "
            "académicos obsoletos antes de publicar."
        )
    _confirmar_accion(
        db,
        solicitud,
        user.id,
        "ALTERNATIVA_PROPUESTA",
        detalle,
        estado_anterior,
        establecer_contexto=True,
    )
    db.refresh(alternativa)
    return alternativa


def listar_alternativas(
    db: Session,
    solicitud_id: int,
    user: Usuario,
) -> list[Alternativa]:
    solicitud = obtener_visible(db, solicitud_id, user)
    return list(
        db.scalars(
            select(Alternativa)
            .where(Alternativa.solicitud_id == solicitud.id)
            .order_by(Alternativa.creado_en.desc(), Alternativa.id.desc())
        ).unique()
    )


def responder_alternativa(
    db: Session,
    alternativa_id: int,
    user: Usuario,
    data: AlternativaRespuestaIn,
) -> Alternativa:
    referencia = db.get(Alternativa, alternativa_id)
    if referencia is None:
        raise HTTPException(status_code=404, detail="Alternativa no encontrada")
    solicitud = _bloquear_solicitud(db, referencia.solicitud_id)
    _exigir_estudiante_propietario(db, solicitud, user.id)
    _exigir_version(solicitud, data.version)
    exigir_no_terminal(solicitud.estado)
    alternativa = db.scalar(
        select(Alternativa)
        .where(
            Alternativa.id == alternativa_id,
            Alternativa.solicitud_id == solicitud.id,
        )
        .with_for_update(of=Alternativa)
    )
    if alternativa is None:
        raise HTTPException(status_code=404, detail="Alternativa no encontrada")
    if (
        alternativa.estado != EstadoAlternativa.PENDIENTE
        or solicitud.estado != EstadoSolicitud.ESPERA_ESTUDIANTE
        or solicitud.accion_pendiente
        != AccionPendiente.ESTUDIANTE_RESPONDER_ALTERNATIVA
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="La alternativa ya no está pendiente de respuesta",
        )

    momento = ahora_utc()
    estado_anterior = solicitud.estado
    alternativa.respuesta_estudiante = data.explicacion or None
    alternativa.respondido_en = momento
    if data.decision == DecisionAlternativa.ACEPTAR:
        if (
            solicitud.demo_run_id
            and is_demo_simulation_period(solicitud.periodo)
            and _es_primera_alternativa_perdida_cupo(solicitud, alternativa)
        ):
            try:
                get_scenario_simulation_port().advance_scenario(
                    simulation_id=settings.simulation_id,
                    student_id=solicitud.estudiante.banner_student_id,
                    demo_run_id=solicitud.demo_run_id,
                    transition="OCCUPY_LINKED_LAST_SEAT",
                    idempotency_key=(
                        f"{solicitud.demo_run_id}:accepted-alternative:{alternativa.id}"
                    ),
                )
            except BannerError as error:
                db.rollback()
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail=(
                        "No se pudo avanzar el escenario sintético. "
                        "La alternativa permanece pendiente."
                    ),
                ) from error
        alternativa.estado = EstadoAlternativa.ACEPTADA
        solicitud.alternativa_inscripcion_id = alternativa.id
        if alternativa.requiere_gestion_previa:
            solicitud.estado = EstadoSolicitud.ESPERA_GESTION
            solicitud.accion_pendiente = AccionPendiente.COORDINACION_GESTIONAR
            detalle = (
                "El estudiante aceptó la alternativa. Coordinación debe "
                "completar la gestión previa antes del intento de inscripción."
            )
        else:
            solicitud.estado = EstadoSolicitud.ESPERA_INSCRIPCION
            solicitud.accion_pendiente = AccionPendiente.ESTUDIANTE_INSCRIBIR
            detalle = (
                "El estudiante aceptó la alternativa y debe intentar la "
                "inscripción de las secciones propuestas."
            )
        if data.explicacion:
            detalle += f" Observación: {data.explicacion}"
        tipo_evento = "ALTERNATIVA_ACEPTADA"
    else:
        alternativa.estado = EstadoAlternativa.RECHAZADA
        solicitud.alternativa_inscripcion_id = None
        solicitud.estado = EstadoSolicitud.EN_REVISION
        solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
        detalle = (
            "El estudiante rechazó la alternativa. "
            f"Motivo: {data.explicacion}"
        )
        tipo_evento = "ALTERNATIVA_RECHAZADA"

    _confirmar_accion(
        db,
        solicitud,
        user.id,
        tipo_evento,
        detalle,
        estado_anterior,
        establecer_contexto=True,
    )
    db.refresh(alternativa)
    return alternativa


def retirar_alternativa(
    db: Session,
    alternativa_id: int,
    user: Usuario,
    *,
    version: int,
    detalle: str,
) -> Alternativa:
    referencia = db.get(Alternativa, alternativa_id)
    if referencia is None:
        raise HTTPException(status_code=404, detail="Alternativa no encontrada")
    solicitud = _bloquear_solicitud(db, referencia.solicitud_id)
    _exigir_potestad_unidad(
        db,
        solicitud,
        user.id,
        Potestad.PROPONER_ALTERNATIVA,
    )
    _exigir_responsable(solicitud, user.id)
    _exigir_version(solicitud, version)
    alternativa = db.scalar(
        select(Alternativa)
        .where(
            Alternativa.id == alternativa_id,
            Alternativa.solicitud_id == solicitud.id,
        )
        .with_for_update(of=Alternativa)
    )
    if alternativa is None:
        raise HTTPException(status_code=404, detail="Alternativa no encontrada")
    if alternativa.estado != EstadoAlternativa.PENDIENTE:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Solo se puede retirar una alternativa pendiente",
        )

    estado_anterior = solicitud.estado
    alternativa.estado = EstadoAlternativa.RETIRADA
    alternativa.retirado_en = ahora_utc()
    solicitud.estado = EstadoSolicitud.EN_REVISION
    solicitud.accion_pendiente = AccionPendiente.COORDINACION_REVISAR
    _confirmar_accion(
        db,
        solicitud,
        user.id,
        "ALTERNATIVA_RETIRADA",
        f"Coordinación retiró la alternativa. Motivo: {detalle}",
        estado_anterior,
        establecer_contexto=True,
    )
    db.refresh(alternativa)
    return alternativa
