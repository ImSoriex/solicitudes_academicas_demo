"""Delegaciones revocables y trazabilidad de asignaciones.

Revision ID: 0006
Revises: 0005
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "delegacion_unidad",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "unidad_id",
            sa.Integer(),
            sa.ForeignKey("unidad_academica.id"),
            nullable=False,
        ),
        sa.Column(
            "coordinador_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column(
            "asistente_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column("permisos", postgresql.JSONB(), nullable=False),
        sa.Column(
            "activa",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column("otorgada_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocada_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_revocacion", sa.String(500), nullable=True),
        sa.CheckConstraint(
            "coordinador_id <> asistente_id",
            name="ck_delegacion_personas_distintas",
        ),
    )
    op.create_index(
        "ix_delegacion_unidad_unidad_id",
        "delegacion_unidad",
        ["unidad_id"],
    )
    op.create_index(
        "ix_delegacion_unidad_coordinador_id",
        "delegacion_unidad",
        ["coordinador_id"],
    )
    op.create_index(
        "ix_delegacion_unidad_asistente_id",
        "delegacion_unidad",
        ["asistente_id"],
    )
    op.create_index(
        "uq_delegacion_activa_unidad_asistente",
        "delegacion_unidad",
        ["unidad_id", "asistente_id"],
        unique=True,
        postgresql_where=sa.text("activa"),
    )

    op.add_column(
        "solicitud",
        sa.Column("asignado_por_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("asignado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_foreign_key(
        "fk_solicitud_asignado_por_usuario",
        "solicitud",
        "usuario",
        ["asignado_por_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_solicitud_asignado_por_usuario",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "asignado_en")
    op.drop_column("solicitud", "asignado_por_id")

    op.drop_index(
        "uq_delegacion_activa_unidad_asistente",
        table_name="delegacion_unidad",
    )
    op.drop_index(
        "ix_delegacion_unidad_asistente_id",
        table_name="delegacion_unidad",
    )
    op.drop_index(
        "ix_delegacion_unidad_coordinador_id",
        table_name="delegacion_unidad",
    )
    op.drop_index(
        "ix_delegacion_unidad_unidad_id",
        table_name="delegacion_unidad",
    )
    op.drop_table("delegacion_unidad")
