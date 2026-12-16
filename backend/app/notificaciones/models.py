from __future__ import annotations

import enum
from datetime import datetime, timezone
from typing import TYPE_CHECKING

from sqlalchemy import (
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base

if TYPE_CHECKING:
    from app.auth.models import Usuario
    from app.solicitudes.models import EventoSolicitud, Solicitud


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class EstadoEntregaCorreo(str, enum.Enum):
    NO_SOLICITADO = "NO_SOLICITADO"
    PENDIENTE = "PENDIENTE"
    ENVIADO = "ENVIADO"
    ERROR = "ERROR"
    BLOQUEADO = "BLOQUEADO"


class Notificacion(Base):
    __tablename__ = "notificacion"
    __table_args__ = (
        UniqueConstraint(
            "usuario_id",
            "evento_id",
            name="uq_notificacion_usuario_evento",
        ),
        Index(
            "ix_notificacion_usuario_lectura_creacion",
            "usuario_id",
            "leida_en",
            "creado_en",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitud.id"),
        index=True,
    )
    evento_id: Mapped[int] = mapped_column(
        ForeignKey("evento_solicitud.id"),
        index=True,
    )
    titulo: Mapped[str] = mapped_column(String(180))
    mensaje: Mapped[str] = mapped_column(Text)
    leida_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    email_estado: Mapped[EstadoEntregaCorreo] = mapped_column(
        Enum(EstadoEntregaCorreo, name="estado_entrega_correo"),
        default=EstadoEntregaCorreo.NO_SOLICITADO,
    )
    email_intentos: Mapped[int] = mapped_column(Integer, default=0)
    email_enviado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    email_ultimo_error: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )

    usuario: Mapped[Usuario] = relationship(lazy="joined")
    solicitud: Mapped[Solicitud] = relationship(lazy="joined")
    evento: Mapped[EventoSolicitud] = relationship(lazy="joined")

    @property
    def codigo_solicitud(self) -> str:
        return self.solicitud.codigo_publico
