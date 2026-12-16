"""Vincula la acción pendiente con el evento que contiene su contexto.

Revision ID: 0003
Revises: 0002
"""

from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "solicitud",
        sa.Column("evento_accion_pendiente_id", sa.Integer(), nullable=True),
    )
    op.create_foreign_key(
        "fk_solicitud_evento_accion_pendiente",
        "solicitud",
        "evento_solicitud",
        ["evento_accion_pendiente_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_solicitud_evento_accion_pendiente_id",
        "solicitud",
        ["evento_accion_pendiente_id"],
    )

    op.execute(
        """
        UPDATE solicitud AS s
        SET evento_accion_pendiente_id = (
            SELECT e.id
            FROM evento_solicitud AS e
            WHERE e.solicitud_id = s.id
              AND (
                (s.accion_pendiente = 'ESTUDIANTE_ACLARAR'
                    AND e.tipo = 'ACLARACION_SOLICITADA')
                OR
                (s.accion_pendiente = 'ESTUDIANTE_INSCRIBIR'
                    AND e.tipo = 'ESPERA_INSCRIPCION')
                OR
                (s.accion_pendiente = 'COORDINACION_GESTIONAR'
                    AND e.tipo = 'GESTION_REGISTRADA')
                OR
                (s.accion_pendiente = 'COORDINACION_REVISAR'
                    AND e.tipo IN (
                        'ACLARACION_RESPONDIDA',
                        'PROBLEMA_INSCRIPCION_REPORTADO',
                        'CASO_REABIERTO'
                    ))
              )
            ORDER BY e.creado_en DESC, e.id DESC
            LIMIT 1
        )
        WHERE s.accion_pendiente IS NOT NULL
        """
    )


def downgrade() -> None:
    op.drop_index(
        "ix_solicitud_evento_accion_pendiente_id",
        table_name="solicitud",
    )
    op.drop_constraint(
        "fk_solicitud_evento_accion_pendiente",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "evento_accion_pendiente_id")
