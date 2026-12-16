from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Usuario
from app.catalogo.models import Seccion
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class TipoAlternativa(str, enum.Enum):
    MISMO_CURSO = "MISMO_CURSO"
    OTRO_CURSO = "OTRO_CURSO"


class EstadoAlternativa(str, enum.Enum):
    PENDIENTE = "PENDIENTE"
    ACEPTADA = "ACEPTADA"
    RECHAZADA = "RECHAZADA"
    RETIRADA = "RETIRADA"
    SUPERADA = "SUPERADA"


class Alternativa(Base):
    __tablename__ = "alternativa"

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitud.id"),
        index=True,
    )
    propuesta_por: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    tipo: Mapped[TipoAlternativa] = mapped_column(
        Enum(TipoAlternativa, name="tipo_alternativa"),
    )
    explicacion: Mapped[str] = mapped_column(Text)
    estado: Mapped[EstadoAlternativa] = mapped_column(
        Enum(EstadoAlternativa, name="estado_alternativa"),
        default=EstadoAlternativa.PENDIENTE,
    )
    requiere_gestion_previa: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )
    datos_obsoletos_confirmados: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
    )
    datos_obsoletos_confirmados_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    datos_obsoletos_confirmados_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    advertencias: Mapped[list[str]] = mapped_column(JSONB, default=list)
    fuente_contexto: Mapped[str | None] = mapped_column(
        String(80),
        nullable=True,
    )
    corte_contexto_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    cobertura_contexto: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True,
    )
    respuesta_estudiante: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    respondido_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    retirado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    superado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    solicitud = relationship(
        "Solicitud",
        back_populates="alternativas",
        foreign_keys=[solicitud_id],
    )
    proponente: Mapped[Usuario] = relationship(
        foreign_keys=[propuesta_por],
        lazy="joined",
    )
    confirmador_datos_obsoletos: Mapped[Usuario | None] = relationship(
        foreign_keys=[datos_obsoletos_confirmados_por_id],
        lazy="joined",
    )
    componentes: Mapped[list[AlternativaSeccion]] = relationship(
        back_populates="alternativa",
        cascade="all, delete-orphan",
        order_by="AlternativaSeccion.orden",
        lazy="selectin",
    )


Index(
    "uq_alternativa_pendiente_solicitud",
    Alternativa.solicitud_id,
    unique=True,
    postgresql_where=Alternativa.estado == EstadoAlternativa.PENDIENTE,
)


class AlternativaSeccion(Base):
    __tablename__ = "alternativa_seccion"

    alternativa_id: Mapped[int] = mapped_column(
        ForeignKey("alternativa.id"),
        primary_key=True,
    )
    seccion_id: Mapped[int] = mapped_column(
        ForeignKey("seccion.id"),
        primary_key=True,
    )
    orden: Mapped[int] = mapped_column(Integer)

    alternativa: Mapped[Alternativa] = relationship(
        back_populates="componentes",
    )
    seccion: Mapped[Seccion] = relationship(lazy="joined")
