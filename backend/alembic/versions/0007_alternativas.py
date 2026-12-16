"""Alternativas, secciones y referencia del intento de inscripción.

Revision ID: 0007
Revises: 0006
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


tipo_alternativa = postgresql.ENUM(
    "MISMO_CURSO",
    "OTRO_CURSO",
    name="tipo_alternativa",
    create_type=False,
)
estado_alternativa = postgresql.ENUM(
    "PENDIENTE",
    "ACEPTADA",
    "RECHAZADA",
    "RETIRADA",
    "SUPERADA",
    name="estado_alternativa",
    create_type=False,
)


def upgrade() -> None:
    op.execute(
        "ALTER TYPE accion_pendiente_solicitud "
        "ADD VALUE IF NOT EXISTS 'ESTUDIANTE_RESPONDER_ALTERNATIVA'"
    )
    tipo_alternativa.create(op.get_bind(), checkfirst=True)
    estado_alternativa.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "alternativa",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "solicitud_id",
            sa.Integer(),
            sa.ForeignKey("solicitud.id"),
            nullable=False,
        ),
        sa.Column(
            "propuesta_por",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column("tipo", tipo_alternativa, nullable=False),
        sa.Column("explicacion", sa.Text(), nullable=False),
        sa.Column("estado", estado_alternativa, nullable=False),
        sa.Column(
            "requiere_gestion_previa",
            sa.Boolean(),
            nullable=False,
        ),
        sa.Column("advertencias", postgresql.JSONB(), nullable=False),
        sa.Column("fuente_contexto", sa.String(80), nullable=True),
        sa.Column(
            "corte_contexto_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("cobertura_contexto", sa.String(20), nullable=True),
        sa.Column("respuesta_estudiante", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("respondido_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("retirado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("superado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_alternativa_solicitud_id",
        "alternativa",
        ["solicitud_id"],
    )
    op.create_index(
        "ix_alternativa_propuesta_por",
        "alternativa",
        ["propuesta_por"],
    )
    op.create_index(
        "uq_alternativa_pendiente_solicitud",
        "alternativa",
        ["solicitud_id"],
        unique=True,
        postgresql_where=sa.text("estado = 'PENDIENTE'"),
    )
    op.create_table(
        "alternativa_seccion",
        sa.Column(
            "alternativa_id",
            sa.Integer(),
            sa.ForeignKey("alternativa.id"),
            primary_key=True,
        ),
        sa.Column(
            "seccion_id",
            sa.Integer(),
            sa.ForeignKey("seccion.id"),
            primary_key=True,
        ),
        sa.Column("orden", sa.Integer(), nullable=False),
    )
    op.add_column(
        "solicitud",
        sa.Column("alternativa_inscripcion_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_solicitud_alternativa_inscripcion",
        "solicitud",
        "alternativa",
        ["alternativa_inscripcion_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_solicitud_alternativa_inscripcion_id",
        "solicitud",
        ["alternativa_inscripcion_id"],
    )


def downgrade() -> None:
    op.execute(
        "UPDATE solicitud SET accion_pendiente = 'COORDINACION_REVISAR' "
        "WHERE accion_pendiente = 'ESTUDIANTE_RESPONDER_ALTERNATIVA'"
    )
    op.drop_index(
        "ix_solicitud_alternativa_inscripcion_id",
        table_name="solicitud",
    )
    op.drop_constraint(
        "fk_solicitud_alternativa_inscripcion",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "alternativa_inscripcion_id")
    op.drop_table("alternativa_seccion")
    op.drop_index(
        "uq_alternativa_pendiente_solicitud",
        table_name="alternativa",
    )
    op.drop_index("ix_alternativa_propuesta_por", table_name="alternativa")
    op.drop_index("ix_alternativa_solicitud_id", table_name="alternativa")
    op.drop_table("alternativa")
    estado_alternativa.drop(op.get_bind(), checkfirst=True)
    tipo_alternativa.drop(op.get_bind(), checkfirst=True)
    op.execute(
        "ALTER TYPE accion_pendiente_solicitud RENAME TO "
        "accion_pendiente_solicitud_con_alternativa"
    )
    op.execute(
        "CREATE TYPE accion_pendiente_solicitud AS ENUM "
        "('COORDINACION_REVISAR', 'ESTUDIANTE_ACLARAR', "
        "'COORDINACION_GESTIONAR', 'ESTUDIANTE_INSCRIBIR')"
    )
    op.execute(
        "ALTER TABLE solicitud ALTER COLUMN accion_pendiente TYPE "
        "accion_pendiente_solicitud USING "
        "accion_pendiente::text::accion_pendiente_solicitud"
    )
    op.execute("DROP TYPE accion_pendiente_solicitud_con_alternativa")
