from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Usuario
from app.catalogo.models import Curso, UnidadAcademica
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class DelegacionUnidad(Base):
    __tablename__ = "delegacion_unidad"
    __table_args__ = (
        CheckConstraint(
            "coordinador_id <> asistente_id",
            name="ck_delegacion_personas_distintas",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(
        ForeignKey("unidad_academica.id"),
        index=True,
    )
    coordinador_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    asistente_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    permisos: Mapped[list[str]] = mapped_column(JSONB)
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    otorgada_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    revocada_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    motivo_revocacion: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    unidad: Mapped[UnidadAcademica] = relationship(lazy="joined")
    coordinador: Mapped[Usuario] = relationship(
        foreign_keys=[coordinador_id],
        lazy="joined",
    )
    asistente: Mapped[Usuario] = relationship(
        foreign_keys=[asistente_id],
        lazy="joined",
    )


Index(
    "uq_delegacion_activa_unidad_asistente",
    DelegacionUnidad.unidad_id,
    DelegacionUnidad.asistente_id,
    unique=True,
    postgresql_where=DelegacionUnidad.activa.is_(True),
)


class PlanAsignacionUnidad(Base):
    __tablename__ = "plan_asignacion_unidad"

    id: Mapped[int] = mapped_column(primary_key=True)
    unidad_id: Mapped[int] = mapped_column(
        ForeignKey("unidad_academica.id"),
        index=True,
    )
    creado_por_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=ahora_utc,
    )
    reemplazado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    alcance_aplicacion: Mapped[str] = mapped_column(
        String(30),
        default="SOLO_NUEVAS",
    )
    incluir_protegidas: Mapped[bool] = mapped_column(Boolean, default=False)
    excluir_solicitud_ids: Mapped[list[int]] = mapped_column(JSONB, default=list)
    casos_considerados: Mapped[int] = mapped_column(Integer, default=0)
    casos_reasignados: Mapped[int] = mapped_column(Integer, default=0)

    unidad: Mapped[UnidadAcademica] = relationship(lazy="joined")
    creado_por: Mapped[Usuario] = relationship(lazy="joined")
    reglas: Mapped[list[ReglaAsignacionUnidad]] = relationship(
        back_populates="plan",
        lazy="selectin",
        order_by="ReglaAsignacionUnidad.id",
    )


Index(
    "uq_plan_asignacion_activo_unidad",
    PlanAsignacionUnidad.unidad_id,
    unique=True,
    postgresql_where=PlanAsignacionUnidad.activo.is_(True),
)


class ReglaAsignacionUnidad(Base):
    __tablename__ = "regla_asignacion_unidad"
    __table_args__ = (
        CheckConstraint(
            "porcentaje BETWEEN 1 AND 100",
            name="ck_regla_asignacion_porcentaje",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    plan_id: Mapped[int] = mapped_column(
        ForeignKey("plan_asignacion_unidad.id"),
        index=True,
    )
    responsable_id: Mapped[int] = mapped_column(
        ForeignKey("usuario.id"),
        index=True,
    )
    curso_id: Mapped[int | None] = mapped_column(
        ForeignKey("curso.id"),
        index=True,
        nullable=True,
    )
    porcentaje: Mapped[int] = mapped_column(Integer)

    plan: Mapped[PlanAsignacionUnidad] = relationship(back_populates="reglas")
    responsable: Mapped[Usuario] = relationship(lazy="joined")
    curso: Mapped[Curso | None] = relationship(lazy="joined")


Index(
    "uq_regla_asignacion_general",
    ReglaAsignacionUnidad.plan_id,
    ReglaAsignacionUnidad.responsable_id,
    unique=True,
    postgresql_where=ReglaAsignacionUnidad.curso_id.is_(None),
)
Index(
    "uq_regla_asignacion_curso",
    ReglaAsignacionUnidad.plan_id,
    ReglaAsignacionUnidad.responsable_id,
    ReglaAsignacionUnidad.curso_id,
    unique=True,
    postgresql_where=ReglaAsignacionUnidad.curso_id.is_not(None),
)
