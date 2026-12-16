from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Estudiante, Usuario
from app.catalogo.models import Curso, Periodo, Seccion, UnidadAcademica
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class EstadoSolicitud(str, enum.Enum):
    RECIBIDA = "RECIBIDA"
    EN_REVISION = "EN_REVISION"
    ESPERA_ESTUDIANTE = "ESPERA_ESTUDIANTE"
    ESPERA_GESTION = "ESPERA_GESTION"
    ESPERA_INSCRIPCION = "ESPERA_INSCRIPCION"
    CERRADA = "CERRADA"
    CANCELADA = "CANCELADA"


class AccionPendiente(str, enum.Enum):
    COORDINACION_REVISAR = "COORDINACION_REVISAR"
    ESTUDIANTE_ACLARAR = "ESTUDIANTE_ACLARAR"
    COORDINACION_GESTIONAR = "COORDINACION_GESTIONAR"
    ESTUDIANTE_INSCRIBIR = "ESTUDIANTE_INSCRIBIR"
    ESTUDIANTE_RESPONDER_ALTERNATIVA = "ESTUDIANTE_RESPONDER_ALTERNATIVA"


class ResultadoSolicitud(str, enum.Enum):
    MATERIA_SOLICITADA = "MATERIA_SOLICITADA"
    OTRA_MATERIA = "OTRA_MATERIA"
    NO_RESUELTA = "NO_RESUELTA"
    DESCONOCIDO = "DESCONOCIDO"
    DESISTIMIENTO = "DESISTIMIENTO"


class FuenteResultado(str, enum.Enum):
    ESTUDIANTE = "ESTUDIANTE"
    COORDINADOR_MANUAL = "COORDINADOR_MANUAL"
    BANNER = "BANNER"
    SIN_CONFIRMACION = "SIN_CONFIRMACION"


class VisibilidadEvento(str, enum.Enum):
    ESTUDIANTE = "ESTUDIANTE"
    INTERNA = "INTERNA"


solicitud_seccion_preferida = Table(
    "solicitud_seccion_preferida",
    Base.metadata,
    Column(
        "solicitud_id",
        ForeignKey("solicitud.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "seccion_id",
        ForeignKey("seccion.id"),
        primary_key=True,
    ),
)


class Solicitud(Base):
    __tablename__ = "solicitud"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo_publico: Mapped[str] = mapped_column(String(20), unique=True, index=True)
    estudiante_id: Mapped[int] = mapped_column(
        ForeignKey("estudiante.id"),
        index=True,
    )
    demo_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("demo_run.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"), index=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id"), index=True)
    unidad_id: Mapped[int] = mapped_column(
        ForeignKey("unidad_academica.id"),
        index=True,
    )
    seccion_preferida_id: Mapped[int | None] = mapped_column(
        ForeignKey("seccion.id"),
        nullable=True,
    )
    responsable_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
        index=True,
    )
    asignado_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    asignado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    regla_asignacion_id: Mapped[int | None] = mapped_column(
        ForeignKey("regla_asignacion_unidad.id"),
        nullable=True,
        index=True,
    )
    regla_asignacion_origen_id: Mapped[int | None] = mapped_column(
        ForeignKey("regla_asignacion_unidad.id"),
        nullable=True,
        index=True,
    )
    asignacion_manual_protegida: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )
    explicacion: Mapped[str] = mapped_column(Text)
    estado: Mapped[EstadoSolicitud] = mapped_column(
        Enum(EstadoSolicitud, name="estado_solicitud"),
        default=EstadoSolicitud.RECIBIDA,
    )
    accion_pendiente: Mapped[AccionPendiente | None] = mapped_column(
        Enum(AccionPendiente, name="accion_pendiente_solicitud"),
        default=AccionPendiente.COORDINACION_REVISAR,
        nullable=True,
    )
    evento_accion_pendiente_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "evento_solicitud.id",
            name="fk_solicitud_evento_accion_pendiente",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
        index=True,
    )
    alternativa_inscripcion_id: Mapped[int | None] = mapped_column(
        ForeignKey(
            "alternativa.id",
            name="fk_solicitud_alternativa_inscripcion",
            ondelete="SET NULL",
            use_alter=True,
        ),
        nullable=True,
        index=True,
    )
    resultado: Mapped[ResultadoSolicitud | None] = mapped_column(
        Enum(ResultadoSolicitud, name="resultado_solicitud"),
        nullable=True,
    )
    fuente_resultado: Mapped[FuenteResultado | None] = mapped_column(
        Enum(FuenteResultado, name="fuente_resultado"),
        nullable=True,
    )
    detalle_resultado: Mapped[str | None] = mapped_column(Text, nullable=True)
    registrado_resultado_por: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    resultado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cerrado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    version: Mapped[int] = mapped_column(Integer, default=1)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
        onupdate=ahora_utc,
    )

    estudiante: Mapped[Estudiante] = relationship(lazy="joined")
    periodo: Mapped[Periodo] = relationship(lazy="joined")
    curso: Mapped[Curso] = relationship(lazy="joined")
    unidad: Mapped[UnidadAcademica] = relationship(lazy="joined")
    seccion_preferida: Mapped[Seccion | None] = relationship(lazy="joined")
    secciones_preferidas: Mapped[list[Seccion]] = relationship(
        secondary=solicitud_seccion_preferida,
        order_by=(Seccion.componente, Seccion.id),
        lazy="selectin",
    )
    responsable: Mapped[Usuario | None] = relationship(
        foreign_keys=[responsable_id],
        lazy="joined",
    )
    asignado_por: Mapped[Usuario | None] = relationship(
        foreign_keys=[asignado_por_id],
        lazy="joined",
    )
    regla_asignacion = relationship(
        "ReglaAsignacionUnidad",
        foreign_keys=[regla_asignacion_id],
        lazy="joined",
    )
    regla_asignacion_origen = relationship(
        "ReglaAsignacionUnidad",
        foreign_keys=[regla_asignacion_origen_id],
        lazy="joined",
    )
    registrado_por: Mapped[Usuario | None] = relationship(
        foreign_keys=[registrado_resultado_por],
        lazy="joined",
    )
    eventos: Mapped[list[EventoSolicitud]] = relationship(
        back_populates="solicitud",
        foreign_keys="EventoSolicitud.solicitud_id",
        order_by="EventoSolicitud.creado_en",
    )
    evento_accion_pendiente: Mapped[EventoSolicitud | None] = relationship(
        foreign_keys=[evento_accion_pendiente_id],
        lazy="joined",
        post_update=True,
    )
    alternativas = relationship(
        "Alternativa",
        back_populates="solicitud",
        foreign_keys="Alternativa.solicitud_id",
        order_by="Alternativa.creado_en",
    )
    alternativa_inscripcion = relationship(
        "Alternativa",
        foreign_keys=[alternativa_inscripcion_id],
        lazy="joined",
        post_update=True,
    )


Index(
    "uq_solicitud_abierta",
    Solicitud.estudiante_id,
    Solicitud.curso_id,
    Solicitud.periodo_id,
    unique=True,
    postgresql_where=Solicitud.estado.notin_(
        [EstadoSolicitud.CERRADA, EstadoSolicitud.CANCELADA]
    ),
)


class EventoSolicitud(Base):
    __tablename__ = "evento_solicitud"

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitud.id"),
        index=True,
    )
    autor_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    tipo: Mapped[str] = mapped_column(String(40))
    estado_anterior: Mapped[EstadoSolicitud | None] = mapped_column(
        Enum(EstadoSolicitud, name="estado_solicitud"),
        nullable=True,
    )
    estado_nuevo: Mapped[EstadoSolicitud] = mapped_column(
        Enum(EstadoSolicitud, name="estado_solicitud"),
    )
    detalle: Mapped[str] = mapped_column(Text)
    visibilidad: Mapped[VisibilidadEvento] = mapped_column(
        Enum(VisibilidadEvento, name="visibilidad_evento"),
        default=VisibilidadEvento.ESTUDIANTE,
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )

    solicitud: Mapped[Solicitud] = relationship(
        back_populates="eventos",
        foreign_keys=[solicitud_id],
    )
    autor: Mapped[Usuario] = relationship(lazy="joined")
