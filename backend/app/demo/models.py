from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import DateTime, ForeignKey, Index, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Estudiante, Usuario
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class DemoRun(Base):
    __tablename__ = "demo_run"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), index=True)
    estudiante_id: Mapped[int] = mapped_column(ForeignKey("estudiante.id"), index=True)
    estado: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    iniciado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc
    )
    finalizado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    usuario: Mapped[Usuario] = relationship(lazy="joined")
    estudiante: Mapped[Estudiante] = relationship(lazy="joined")


Index(
    "uq_demo_run_activo_estudiante",
    DemoRun.estudiante_id,
    unique=True,
    postgresql_where=text("estado = 'ACTIVE'"),
)
