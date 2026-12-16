from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.auth.models import Usuario
from app.core.db import Base


class Colegio(Base):
    __tablename__ = "colegio"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(150))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    unidades: Mapped[list[UnidadAcademica]] = relationship(
        back_populates="colegio",
    )


class UnidadAcademica(Base):
    __tablename__ = "unidad_academica"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    colegio_id: Mapped[int] = mapped_column(
        ForeignKey("colegio.id"),
        index=True,
    )
    activa: Mapped[bool] = mapped_column(Boolean, default=True)

    colegio: Mapped[Colegio] = relationship(
        back_populates="unidades",
        lazy="joined",
    )


class CoordinadorUnidad(Base):
    __tablename__ = "coordinador_unidad"

    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuario.id"), primary_key=True)
    unidad_id: Mapped[int] = mapped_column(
        ForeignKey("unidad_academica.id"),
        primary_key=True,
    )
    activo: Mapped[bool] = mapped_column(Boolean, default=True)

    usuario: Mapped[Usuario] = relationship(lazy="joined")
    unidad: Mapped[UnidadAcademica] = relationship(lazy="joined")


class Periodo(Base):
    __tablename__ = "periodo"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(100))
    fecha_inicio: Mapped[date] = mapped_column(Date)
    fecha_fin: Mapped[date] = mapped_column(Date)
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class Curso(Base):
    __tablename__ = "curso"

    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(30), unique=True)
    nombre: Mapped[str] = mapped_column(String(150))
    unidad_id: Mapped[int] = mapped_column(
        ForeignKey("unidad_academica.id"),
        index=True,
    )
    activo: Mapped[bool] = mapped_column(Boolean, default=True)
    creditos: Mapped[float | None] = mapped_column(nullable=True)
    procedencia_catalogo: Mapped[str | None] = mapped_column(String(30), nullable=True)
    prerrequisitos: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    correquisitos: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    unidad: Mapped[UnidadAcademica] = relationship(lazy="joined")


class Seccion(Base):
    __tablename__ = "seccion"
    __table_args__ = (
        UniqueConstraint(
            "periodo_id",
            "nrc",
            name="uq_seccion_periodo_nrc",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    periodo_id: Mapped[int] = mapped_column(ForeignKey("periodo.id"), index=True)
    curso_id: Mapped[int] = mapped_column(ForeignKey("curso.id"), index=True)
    nrc: Mapped[str] = mapped_column(String(20))
    componente: Mapped[str] = mapped_column(String(40), default="TEORIA")
    capacidad_fisica: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cupo_publicado: Mapped[int | None] = mapped_column(Integer, nullable=True)
    inscritos: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cupos_disponibles: Mapped[int | None] = mapped_column(Integer, nullable=True)
    liga_nrc: Mapped[str | None] = mapped_column(String(20), nullable=True)
    liga_rel: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fuente: Mapped[str | None] = mapped_column(String(80), nullable=True)
    consultado_en: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    activa: Mapped[bool] = mapped_column(Boolean, default=True)
    source_system: Mapped[str | None] = mapped_column(String(40), nullable=True)
    simulation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)
    source_last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    data_context: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    numero_seccion: Mapped[str | None] = mapped_column(String(20), nullable=True)
    aula: Mapped[str | None] = mapped_column(String(40), nullable=True)
    lista_espera: Mapped[int | None] = mapped_column(Integer, nullable=True)
    calificable: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    periodo: Mapped[Periodo] = relationship(lazy="joined")
    curso: Mapped[Curso] = relationship(lazy="joined")


Index(
    "ix_seccion_periodo_curso_liga_nrc",
    Seccion.periodo_id,
    Seccion.curso_id,
    Seccion.liga_nrc,
)
