"""Notificaciones persistentes y estado de entrega por correo.

Revision ID: 0004
Revises: 0003
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


estado_entrega = postgresql.ENUM(
    "NO_SOLICITADO",
    "PENDIENTE",
    "ENVIADO",
    "ERROR",
    "BLOQUEADO",
    name="estado_entrega_correo",
    create_type=False,
)


def upgrade() -> None:
    estado_entrega.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "notificacion",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column(
            "solicitud_id",
            sa.Integer(),
            sa.ForeignKey("solicitud.id"),
            nullable=False,
        ),
        sa.Column(
            "evento_id",
            sa.Integer(),
            sa.ForeignKey("evento_solicitud.id"),
            nullable=False,
        ),
        sa.Column("titulo", sa.String(180), nullable=False),
        sa.Column("mensaje", sa.Text(), nullable=False),
        sa.Column("leida_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "email_estado",
            estado_entrega,
            server_default=sa.text("'NO_SOLICITADO'"),
            nullable=False,
        ),
        sa.Column(
            "email_intentos",
            sa.Integer(),
            server_default=sa.text("0"),
            nullable=False,
        ),
        sa.Column(
            "email_enviado_en",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
        sa.Column("email_ultimo_error", sa.String(500), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "usuario_id",
            "evento_id",
            name="uq_notificacion_usuario_evento",
        ),
    )
    op.create_index(
        "ix_notificacion_usuario_id",
        "notificacion",
        ["usuario_id"],
    )
    op.create_index(
        "ix_notificacion_solicitud_id",
        "notificacion",
        ["solicitud_id"],
    )
    op.create_index(
        "ix_notificacion_evento_id",
        "notificacion",
        ["evento_id"],
    )
    op.create_index(
        "ix_notificacion_usuario_lectura_creacion",
        "notificacion",
        ["usuario_id", "leida_en", "creado_en"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_notificacion_usuario_lectura_creacion",
        table_name="notificacion",
    )
    op.drop_index("ix_notificacion_evento_id", table_name="notificacion")
    op.drop_index("ix_notificacion_solicitud_id", table_name="notificacion")
    op.drop_index("ix_notificacion_usuario_id", table_name="notificacion")
    op.drop_table("notificacion")
    estado_entrega.drop(op.get_bind(), checkfirst=True)
