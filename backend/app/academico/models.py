from __future__ import annotations

from datetime import date, datetime, time, timezone
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    Time,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Estudiante
from app.catalogo.models import Periodo, Seccion
from app.core.db import Base


def ahora_utc() -> datetime:
    return datetime.now(timezone.utc)


class HorarioSeccion(Base):
    __tablename__ = "horario_seccion"
    __table_args__ = (
        CheckConstraint(
            "dia_semana BETWEEN 1 AND 7",
            name="ck_horario_seccion_dia",
        ),
        CheckConstraint(
            "hora_fin > hora_inicio",
            name="ck_horario_seccion_horas",
        ),
        CheckConstraint(
            "fecha_hasta >= fecha_desde",
            name="ck_horario_seccion_fechas",
        ),
        UniqueConstraint(
            "seccion_id",
            "dia_semana",
            "hora_inicio",
            "hora_fin",
            "fecha_desde",
            "fecha_hasta",
            "consultado_en",
            name="uq_horario_seccion_bloque",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seccion_id: Mapped[int] = mapped_column(
        ForeignKey("seccion.id"),
        index=True,
    )
    dia_semana: Mapped[int] = mapped_column(Integer)
    hora_inicio: Mapped[time] = mapped_column(Time)
    hora_fin: Mapped[time] = mapped_column(Time)
    fecha_desde: Mapped[date] = mapped_column(Date)
    fecha_hasta: Mapped[date] = mapped_column(Date)
    fuente: Mapped[str] = mapped_column(String(80))
    consultado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )

    seccion: Mapped[Seccion] = relationship(lazy="joined")


class Inscripcion(Base):
    __tablename__ = "inscripcion"
    __table_args__ = (
        UniqueConstraint(
            "estudiante_id",
            "seccion_id",
            "consultado_en",
            name="uq_inscripcion_estudiante_seccion_corte",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    estudiante_id: Mapped[int] = mapped_column(
        ForeignKey("estudiante.id"),
        index=True,
    )
    seccion_id: Mapped[int] = mapped_column(
        ForeignKey("seccion.id"),
        index=True,
    )
    estado_banner: Mapped[str] = mapped_column(String(40))
    es_activa: Mapped[bool] = mapped_column(Boolean)
    fuente: Mapped[str] = mapped_column(String(80))
    consultado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    demo_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("demo_run.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    estudiante: Mapped[Estudiante] = relationship(lazy="joined")
    seccion: Mapped[Seccion] = relationship(lazy="joined")


class ContextoAcademico(Base):
    __tablename__ = "contexto_academico"
    __table_args__ = (
        UniqueConstraint(
            "estudiante_id",
            "periodo_id",
            "consultado_en",
            name="uq_contexto_estudiante_periodo_corte",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    estudiante_id: Mapped[int] = mapped_column(
        ForeignKey("estudiante.id"),
        index=True,
    )
    periodo_id: Mapped[int] = mapped_column(
        ForeignKey("periodo.id"),
        index=True,
    )
    programas: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    creditos_aprobados: Mapped[Decimal | None] = mapped_column(
        Numeric(7, 2),
        nullable=True,
    )
    creditos_inscritos: Mapped[Decimal | None] = mapped_column(
        Numeric(7, 2),
        nullable=True,
    )
    resumen_avance: Mapped[str | None] = mapped_column(Text, nullable=True)
    fuente: Mapped[str] = mapped_column(String(80))
    consultado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
    )
    inscripciones_completas: Mapped[bool] = mapped_column(Boolean)
    demo_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("demo_run.id", ondelete="SET NULL"), nullable=True, index=True
    )
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    estudiante: Mapped[Estudiante] = relationship(lazy="joined")
    periodo: Mapped[Periodo] = relationship(lazy="joined")


class ObservacionSeccion(Base):
    __tablename__ = "observacion_seccion"
    __table_args__ = (
        UniqueConstraint(
            "seccion_id",
            "consultado_en",
            name="uq_observacion_seccion_corte",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    seccion_id: Mapped[int] = mapped_column(
        ForeignKey("seccion.id"),
        index=True,
    )
    capacidad_fisica: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cupo_publicado: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inscritos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cupos_disponibles: Mapped[int | None] = mapped_column(Integer, nullable=True)
    disponible: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    fuente: Mapped[str] = mapped_column(String(80))
    consultado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        index=True,
        default=ahora_utc,
    )
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    seccion: Mapped[Seccion] = relationship(lazy="joined")


class VerificacionAcademica(Base):
    __tablename__ = "verificacion_academica"

    id: Mapped[int] = mapped_column(primary_key=True)
    solicitud_id: Mapped[int] = mapped_column(
        ForeignKey("solicitud.id", ondelete="CASCADE"), index=True
    )
    evento_id: Mapped[int | None] = mapped_column(
        ForeignKey("evento_solicitud.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    demo_run_id: Mapped[str | None] = mapped_column(
        ForeignKey("demo_run.id", ondelete="SET NULL"), nullable=True, index=True
    )
    purpose: Mapped[str] = mapped_column(String(60))
    source_system: Mapped[str] = mapped_column(String(40))
    simulation_id: Mapped[str] = mapped_column(String(80))
    source_last_verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    data_context: Mapped[dict] = mapped_column(JSONB)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc
    )
