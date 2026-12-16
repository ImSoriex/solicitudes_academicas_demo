"""Permite registrar combinaciones de secciones preferidas en una solicitud.

Revision ID: 0011
Revises: 0010
"""

from alembic import op
import sqlalchemy as sa


revision = "0011"
down_revision = "0010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "solicitud_seccion_preferida",
        sa.Column("solicitud_id", sa.Integer(), nullable=False),
        sa.Column("seccion_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["seccion_id"],
            ["seccion.id"],
        ),
        sa.ForeignKeyConstraint(
            ["solicitud_id"],
            ["solicitud.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("solicitud_id", "seccion_id"),
    )
    op.execute(
        """
        INSERT INTO solicitud_seccion_preferida
            (solicitud_id, seccion_id)
        SELECT id, seccion_preferida_id
        FROM solicitud
        WHERE seccion_preferida_id IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_table("solicitud_seccion_preferida")
