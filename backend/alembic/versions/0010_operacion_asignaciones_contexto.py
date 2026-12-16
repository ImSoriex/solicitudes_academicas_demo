"""Auditoría de asignaciones y confirmación de contexto académico.

Revision ID: 0010
Revises: 0009
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "solicitud",
        sa.Column("regla_asignacion_origen_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_solicitud_regla_asignacion_origen",
        "solicitud",
        "regla_asignacion_unidad",
        ["regla_asignacion_origen_id"],
        ["id"],
    )
    op.create_index(
        "ix_solicitud_regla_asignacion_origen_id",
        "solicitud",
        ["regla_asignacion_origen_id"],
    )
    op.add_column(
        "solicitud",
        sa.Column(
            "asignacion_manual_protegida",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.execute(
        "UPDATE solicitud SET regla_asignacion_origen_id = regla_asignacion_id "
        "WHERE regla_asignacion_id IS NOT NULL"
    )

    op.add_column(
        "plan_asignacion_unidad",
        sa.Column(
            "alcance_aplicacion",
            sa.String(length=30),
            server_default="SOLO_NUEVAS",
            nullable=False,
        ),
    )
    op.add_column(
        "plan_asignacion_unidad",
        sa.Column(
            "incluir_protegidas",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "plan_asignacion_unidad",
        sa.Column(
            "excluir_solicitud_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.add_column(
        "plan_asignacion_unidad",
        sa.Column(
            "casos_considerados",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )
    op.add_column(
        "plan_asignacion_unidad",
        sa.Column(
            "casos_reasignados",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
    )

    op.add_column(
        "alternativa",
        sa.Column(
            "datos_obsoletos_confirmados",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )
    op.add_column(
        "alternativa",
        sa.Column("datos_obsoletos_confirmados_por_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_alternativa_confirmador_datos_obsoletos",
        "alternativa",
        "usuario",
        ["datos_obsoletos_confirmados_por_id"],
        ["id"],
    )
    op.add_column(
        "alternativa",
        sa.Column(
            "datos_obsoletos_confirmados_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("alternativa", "datos_obsoletos_confirmados_en")
    op.drop_constraint(
        "fk_alternativa_confirmador_datos_obsoletos",
        "alternativa",
        type_="foreignkey",
    )
    op.drop_column("alternativa", "datos_obsoletos_confirmados_por_id")
    op.drop_column("alternativa", "datos_obsoletos_confirmados")

    op.drop_column("plan_asignacion_unidad", "casos_reasignados")
    op.drop_column("plan_asignacion_unidad", "casos_considerados")
    op.drop_column("plan_asignacion_unidad", "excluir_solicitud_ids")
    op.drop_column("plan_asignacion_unidad", "incluir_protegidas")
    op.drop_column("plan_asignacion_unidad", "alcance_aplicacion")

    op.drop_column("solicitud", "asignacion_manual_protegida")
    op.drop_index(
        "ix_solicitud_regla_asignacion_origen_id",
        table_name="solicitud",
    )
    op.drop_constraint(
        "fk_solicitud_regla_asignacion_origen",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "regla_asignacion_origen_id")
