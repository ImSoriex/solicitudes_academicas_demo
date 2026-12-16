from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Usuario
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class PermisoGlobal(str, enum.Enum):
    VER_DASHBOARD_GLOBAL = "VER_DASHBOARD_GLOBAL"
    EXPORTAR_ANALITICA = "EXPORTAR_ANALITICA"
    EXPORTAR_AUDITORIA = "EXPORTAR_AUDITORIA"
    VER_IDENTIDADES = "VER_IDENTIDADES"


class TipoExportacion(str, enum.Enum):
    ANALITICA = "ANALITICA"
    AUDITORIA = "AUDITORIA"


class EstadoExportacion(str, enum.Enum):
    EN_PROCESO = "EN_PROCESO"
    COMPLETADA = "COMPLETADA"
    ERROR = "ERROR"


class PermisoGlobalUsuario(Base):
    __tablename__ = "permiso_global_usuario"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    permiso: Mapped[PermisoGlobal] = mapped_column(
        Enum(PermisoGlobal, name="permiso_global"),
        index=True,
    )
    concedido_por_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
    )
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    concedido_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    revocado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    motivo_revocacion: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    usuario: Mapped[Usuario] = relationship(
        foreign_keys=[usuario_id],
        lazy="joined",
    )
    concedido_por: Mapped[Usuario | None] = relationship(
        foreign_keys=[concedido_por_id],
        lazy="joined",
    )


Index(
    "uq_permiso_global_usuario_activo",
    PermisoGlobalUsuario.usuario_id,
    PermisoGlobalUsuario.permiso,
    unique=True,
    postgresql_where=PermisoGlobalUsuario.activo.is_(True),
)


class ExportacionReporte(Base):
    __tablename__ = "exportacion_reporte"

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitado_por: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    tipo: Mapped[TipoExportacion] = mapped_column(
        Enum(TipoExportacion, name="tipo_exportacion"),
    )
    filtros: Mapped[dict] = mapped_column(JSONB, default=dict)
    incluye_identidades: Mapped[bool] = mapped_column(Boolean, default=False)
    estado: Mapped[EstadoExportacion] = mapped_column(
        Enum(EstadoExportacion, name="estado_exportacion"),
        default=EstadoExportacion.EN_PROCESO,
    )
    nombre_archivo: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
    )
    filas: Mapped[dict] = mapped_column(JSONB, default=dict)
    sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    completado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    solicitante: Mapped[Usuario] = relationship(lazy="joined")
