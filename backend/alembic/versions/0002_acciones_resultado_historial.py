"""Acciones de dominio, resultado, responsable e historial visible.

Revision ID: 0002
Revises: 0001
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


accion_pendiente = postgresql.ENUM(
    "COORDINACION_REVISAR",
    "ESTUDIANTE_ACLARAR",
    "COORDINACION_GESTIONAR",
    "ESTUDIANTE_INSCRIBIR",
    name="accion_pendiente_solicitud",
    create_type=False,
)
resultado = postgresql.ENUM(
    "MATERIA_SOLICITADA",
    "OTRA_MATERIA",
    "NO_RESUELTA",
    "DESCONOCIDO",
    "DESISTIMIENTO",
    name="resultado_solicitud",
    create_type=False,
)
fuente_resultado = postgresql.ENUM(
    "ESTUDIANTE",
    "COORDINADOR_MANUAL",
    "BANNER",
    "SIN_CONFIRMACION",
    name="fuente_resultado",
    create_type=False,
)
visibilidad = postgresql.ENUM(
    "ESTUDIANTE",
    "INTERNA",
    name="visibilidad_evento",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    accion_pendiente.create(bind, checkfirst=True)
    resultado.create(bind, checkfirst=True)
    fuente_resultado.create(bind, checkfirst=True)
    visibilidad.create(bind, checkfirst=True)

    op.add_column(
        "solicitud",
        sa.Column("responsable_id", sa.Integer(), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("accion_pendiente", accion_pendiente, nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("resultado", resultado, nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("fuente_resultado", fuente_resultado, nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("detalle_resultado", sa.Text(), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("registrado_resultado_por", sa.Integer(), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("resultado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column("cerrado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "solicitud",
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_solicitud_responsable_usuario",
        "solicitud",
        "usuario",
        ["responsable_id"],
        ["id"],
    )
    op.create_foreign_key(
        "fk_solicitud_resultado_usuario",
        "solicitud",
        "usuario",
        ["registrado_resultado_por"],
        ["id"],
    )
    op.create_index(
        "ix_solicitud_responsable_id",
        "solicitud",
        ["responsable_id"],
    )

    op.execute(
        """
        UPDATE solicitud
        SET accion_pendiente = CASE
            WHEN estado IN ('RECIBIDA', 'EN_REVISION')
                THEN 'COORDINACION_REVISAR'::accion_pendiente_solicitud
            WHEN estado = 'ESPERA_ESTUDIANTE'
                THEN 'ESTUDIANTE_ACLARAR'::accion_pendiente_solicitud
            WHEN estado = 'ESPERA_GESTION'
                THEN 'COORDINACION_GESTIONAR'::accion_pendiente_solicitud
            WHEN estado = 'ESPERA_INSCRIPCION'
                THEN 'ESTUDIANTE_INSCRIBIR'::accion_pendiente_solicitud
            ELSE NULL
        END
        """
    )
    op.execute(
        """
        UPDATE solicitud
        SET resultado = 'DESCONOCIDO'::resultado_solicitud,
            fuente_resultado = 'SIN_CONFIRMACION'::fuente_resultado,
            detalle_resultado = 'Caso cerrado antes de registrar resultados estructurados',
            resultado_en = actualizado_en,
            cerrado_en = actualizado_en
        WHERE estado = 'CERRADA'
        """
    )
    op.execute(
        """
        UPDATE solicitud
        SET resultado = 'DESISTIMIENTO'::resultado_solicitud,
            fuente_resultado = 'ESTUDIANTE'::fuente_resultado,
            detalle_resultado = 'Solicitud cancelada antes de registrar resultados estructurados',
            registrado_resultado_por = estudiante_id,
            resultado_en = actualizado_en,
            cerrado_en = actualizado_en
        WHERE estado = 'CANCELADA'
        """
    )

    op.add_column(
        "evento_solicitud",
        sa.Column(
            "visibilidad",
            visibilidad,
            server_default=sa.text("'ESTUDIANTE'"),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("evento_solicitud", "visibilidad")
    op.drop_index("ix_solicitud_responsable_id", table_name="solicitud")
    op.drop_constraint(
        "fk_solicitud_resultado_usuario",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_constraint(
        "fk_solicitud_responsable_usuario",
        "solicitud",
        type_="foreignkey",
    )
    op.drop_column("solicitud", "version")
    op.drop_column("solicitud", "cerrado_en")
    op.drop_column("solicitud", "resultado_en")
    op.drop_column("solicitud", "registrado_resultado_por")
    op.drop_column("solicitud", "detalle_resultado")
    op.drop_column("solicitud", "fuente_resultado")
    op.drop_column("solicitud", "resultado")
    op.drop_column("solicitud", "accion_pendiente")
    op.drop_column("solicitud", "responsable_id")

    visibilidad.drop(op.get_bind(), checkfirst=True)
    fuente_resultado.drop(op.get_bind(), checkfirst=True)
    resultado.drop(op.get_bind(), checkfirst=True)
    accion_pendiente.drop(op.get_bind(), checkfirst=True)
