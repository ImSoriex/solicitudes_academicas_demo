"""Ligaduras, horarios, inscripciones y contexto académico temporal.

Revision ID: 0005
Revises: 0004
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "seccion",
        sa.Column("cupos_disponibles", sa.Integer(), nullable=True),
    )
    op.add_column(
        "seccion",
        sa.Column("liga_nrc", sa.String(20), nullable=True),
    )
    op.add_column(
        "seccion",
        sa.Column("liga_rel", sa.String(20), nullable=True),
    )
    op.add_column(
        "seccion",
        sa.Column("fuente", sa.String(80), nullable=True),
    )
    op.add_column(
        "seccion",
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_seccion_periodo_curso_liga_nrc",
        "seccion",
        ["periodo_id", "curso_id", "liga_nrc"],
    )

    op.create_table(
        "horario_seccion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "seccion_id",
            sa.Integer(),
            sa.ForeignKey("seccion.id"),
            nullable=False,
        ),
        sa.Column("dia_semana", sa.Integer(), nullable=False),
        sa.Column("hora_inicio", sa.Time(), nullable=False),
        sa.Column("hora_fin", sa.Time(), nullable=False),
        sa.Column("fecha_desde", sa.Date(), nullable=False),
        sa.Column("fecha_hasta", sa.Date(), nullable=False),
        sa.Column("fuente", sa.String(80), nullable=False),
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "dia_semana BETWEEN 1 AND 7",
            name="ck_horario_seccion_dia",
        ),
        sa.CheckConstraint(
            "hora_fin > hora_inicio",
            name="ck_horario_seccion_horas",
        ),
        sa.CheckConstraint(
            "fecha_hasta >= fecha_desde",
            name="ck_horario_seccion_fechas",
        ),
        sa.UniqueConstraint(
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
    op.create_index(
        "ix_horario_seccion_seccion_id",
        "horario_seccion",
        ["seccion_id"],
    )
    op.create_index(
        "ix_horario_seccion_consultado_en",
        "horario_seccion",
        ["consultado_en"],
    )

    op.create_table(
        "inscripcion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "estudiante_id",
            sa.Integer(),
            sa.ForeignKey("estudiante.usuario_id"),
            nullable=False,
        ),
        sa.Column(
            "seccion_id",
            sa.Integer(),
            sa.ForeignKey("seccion.id"),
            nullable=False,
        ),
        sa.Column("estado_banner", sa.String(40), nullable=False),
        sa.Column("es_activa", sa.Boolean(), nullable=False),
        sa.Column("fuente", sa.String(80), nullable=False),
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "estudiante_id",
            "seccion_id",
            "consultado_en",
            name="uq_inscripcion_estudiante_seccion_corte",
        ),
    )
    op.create_index(
        "ix_inscripcion_estudiante_id",
        "inscripcion",
        ["estudiante_id"],
    )
    op.create_index(
        "ix_inscripcion_seccion_id",
        "inscripcion",
        ["seccion_id"],
    )
    op.create_index(
        "ix_inscripcion_consultado_en",
        "inscripcion",
        ["consultado_en"],
    )

    op.create_table(
        "contexto_academico",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "estudiante_id",
            sa.Integer(),
            sa.ForeignKey("estudiante.usuario_id"),
            nullable=False,
        ),
        sa.Column(
            "periodo_id",
            sa.Integer(),
            sa.ForeignKey("periodo.id"),
            nullable=False,
        ),
        sa.Column("programas", postgresql.JSONB(), nullable=True),
        sa.Column("creditos_aprobados", sa.Numeric(7, 2), nullable=True),
        sa.Column("creditos_inscritos", sa.Numeric(7, 2), nullable=True),
        sa.Column("resumen_avance", sa.Text(), nullable=True),
        sa.Column("fuente", sa.String(80), nullable=False),
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("inscripciones_completas", sa.Boolean(), nullable=False),
        sa.UniqueConstraint(
            "estudiante_id",
            "periodo_id",
            "consultado_en",
            name="uq_contexto_estudiante_periodo_corte",
        ),
    )
    op.create_index(
        "ix_contexto_academico_estudiante_id",
        "contexto_academico",
        ["estudiante_id"],
    )
    op.create_index(
        "ix_contexto_academico_periodo_id",
        "contexto_academico",
        ["periodo_id"],
    )
    op.create_index(
        "ix_contexto_academico_consultado_en",
        "contexto_academico",
        ["consultado_en"],
    )

    op.create_table(
        "observacion_seccion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "seccion_id",
            sa.Integer(),
            sa.ForeignKey("seccion.id"),
            nullable=False,
        ),
        sa.Column("cupo_publicado", sa.Integer(), nullable=True),
        sa.Column("inscritos", sa.Integer(), nullable=True),
        sa.Column("cupos_disponibles", sa.Integer(), nullable=True),
        sa.Column("disponible", sa.Boolean(), nullable=True),
        sa.Column("fuente", sa.String(80), nullable=False),
        sa.Column("consultado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "seccion_id",
            "consultado_en",
            name="uq_observacion_seccion_corte",
        ),
    )
    op.create_index(
        "ix_observacion_seccion_seccion_id",
        "observacion_seccion",
        ["seccion_id"],
    )
    op.create_index(
        "ix_observacion_seccion_consultado_en",
        "observacion_seccion",
        ["consultado_en"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_observacion_seccion_consultado_en",
        table_name="observacion_seccion",
    )
    op.drop_index(
        "ix_observacion_seccion_seccion_id",
        table_name="observacion_seccion",
    )
    op.drop_table("observacion_seccion")

    op.drop_index(
        "ix_contexto_academico_consultado_en",
        table_name="contexto_academico",
    )
    op.drop_index(
        "ix_contexto_academico_periodo_id",
        table_name="contexto_academico",
    )
    op.drop_index(
        "ix_contexto_academico_estudiante_id",
        table_name="contexto_academico",
    )
    op.drop_table("contexto_academico")

    op.drop_index("ix_inscripcion_consultado_en", table_name="inscripcion")
    op.drop_index("ix_inscripcion_seccion_id", table_name="inscripcion")
    op.drop_index("ix_inscripcion_estudiante_id", table_name="inscripcion")
    op.drop_table("inscripcion")

    op.drop_index(
        "ix_horario_seccion_consultado_en",
        table_name="horario_seccion",
    )
    op.drop_index(
        "ix_horario_seccion_seccion_id",
        table_name="horario_seccion",
    )
    op.drop_table("horario_seccion")

    op.drop_index("ix_seccion_periodo_curso_liga_nrc", table_name="seccion")
    op.drop_column("seccion", "consultado_en")
    op.drop_column("seccion", "fuente")
    op.drop_column("seccion", "liga_rel")
    op.drop_column("seccion", "liga_nrc")
    op.drop_column("seccion", "cupos_disponibles")
