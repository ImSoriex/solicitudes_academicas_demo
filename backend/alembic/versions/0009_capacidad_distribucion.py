"""Capacidad física y distribución automática versionada.

Revision ID: 0009
Revises: 0008
"""

from alembic import op
import sqlalchemy as sa


revision = "0009"
down_revision = "0008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "seccion",
        sa.Column("capacidad_fisica", sa.Integer(), nullable=True),
    )
    op.add_column(
        "observacion_seccion",
        sa.Column("capacidad_fisica", sa.Integer(), nullable=True),
    )

    op.create_table(
        "plan_asignacion_unidad",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "unidad_id",
            sa.Integer(),
            sa.ForeignKey("unidad_academica.id"),
            nullable=False,
        ),
        sa.Column(
            "creado_por_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column(
            "activo",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
        ),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reemplazado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_plan_asignacion_unidad_unidad_id",
        "plan_asignacion_unidad",
        ["unidad_id"],
    )
    op.create_index(
        "uq_plan_asignacion_activo_unidad",
        "plan_asignacion_unidad",
        ["unidad_id"],
        unique=True,
        postgresql_where=sa.text("activo"),
    )

    op.create_table(
        "regla_asignacion_unidad",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "plan_id",
            sa.Integer(),
            sa.ForeignKey("plan_asignacion_unidad.id"),
            nullable=False,
        ),
        sa.Column(
            "responsable_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column(
            "curso_id",
            sa.Integer(),
            sa.ForeignKey("curso.id"),
            nullable=True,
        ),
        sa.Column("porcentaje", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "porcentaje BETWEEN 1 AND 100",
            name="ck_regla_asignacion_porcentaje",
        ),
    )
    op.create_index(
        "ix_regla_asignacion_unidad_plan_id",
        "regla_asignacion_unidad",
        ["plan_id"],
    )
    op.create_index(
        "ix_regla_asignacion_unidad_responsable_id",
        "regla_asignacion_unidad",
        ["responsable_id"],
    )
    op.create_index(
        "ix_regla_asignacion_unidad_curso_id",
        "regla_asignacion_unidad",
        ["curso_id"],
    )
    op.create_index(
        "uq_regla_asignacion_general",
        "regla_asignacion_unidad",
        ["plan_id", "responsable_id"],
        unique=True,
        postgresql_where=sa.text("curso_id IS NULL"),
    )
    op.create_index(
        "uq_regla_asignacion_curso",
        "regla_asignacion_unidad",
        ["plan_id", "responsable_id", "curso_id"],
        unique=True,
        postgresql_where=sa.text("curso_id IS NOT NULL"),
    )

    op.add_column(
        "solicitud",
        sa.Column("regla_asignacion_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_solicitud_regla_asignacion",
        "solicitud",
        "regla_asignacion_unidad",
        ["regla_asignacion_id"],
        ["id"],
    )
    op.create_index(
        "ix_solicitud_regla_asignacion_id",
        "solicitud",
        ["regla_asignacion_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_solicitud_regla_asignacion_id", table_name="solicitud")
    op.drop_constraint(
        "fk_solicitud_regla_asignacion",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "regla_asignacion_id")

    op.drop_index(
        "uq_regla_asignacion_curso",
        table_name="regla_asignacion_unidad",
    )
    op.drop_index(
        "uq_regla_asignacion_general",
        table_name="regla_asignacion_unidad",
    )
    op.drop_index(
        "ix_regla_asignacion_unidad_curso_id",
        table_name="regla_asignacion_unidad",
    )
    op.drop_index(
        "ix_regla_asignacion_unidad_responsable_id",
        table_name="regla_asignacion_unidad",
    )
    op.drop_index(
        "ix_regla_asignacion_unidad_plan_id",
        table_name="regla_asignacion_unidad",
    )
    op.drop_table("regla_asignacion_unidad")

    op.drop_index(
        "uq_plan_asignacion_activo_unidad",
        table_name="plan_asignacion_unidad",
    )
    op.drop_index(
        "ix_plan_asignacion_unidad_unidad_id",
        table_name="plan_asignacion_unidad",
    )
    op.drop_table("plan_asignacion_unidad")

    op.drop_column("observacion_seccion", "capacidad_fisica")
    op.drop_column("seccion", "capacidad_fisica")
