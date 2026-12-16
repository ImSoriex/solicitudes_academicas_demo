"""Jerarquía institucional, permisos globales y exportaciones.

Revision ID: 0008
Revises: 0007
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


permiso_global = postgresql.ENUM(
    "VER_DASHBOARD_GLOBAL",
    "EXPORTAR_ANALITICA",
    "EXPORTAR_AUDITORIA",
    "VER_IDENTIDADES",
    name="permiso_global",
    create_type=False,
)
tipo_exportacion = postgresql.ENUM(
    "ANALITICA",
    "AUDITORIA",
    name="tipo_exportacion",
    create_type=False,
)
estado_exportacion = postgresql.ENUM(
    "EN_PROCESO",
    "COMPLETADA",
    "ERROR",
    name="estado_exportacion",
    create_type=False,
)


def upgrade() -> None:
    op.create_table(
        "colegio",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("codigo", sa.String(30), nullable=False, unique=True),
        sa.Column("nombre", sa.String(150), nullable=False),
        sa.Column("activo", sa.Boolean(), nullable=False),
    )
    op.add_column(
        "unidad_academica",
        sa.Column("colegio_id", sa.Integer(), nullable=True),
    )
    op.execute(
        "INSERT INTO colegio (codigo, nombre, activo) "
        "VALUES ('SIN-ASIGNAR', 'Colegio pendiente de clasificación', true) "
        "ON CONFLICT (codigo) DO NOTHING"
    )
    op.execute(
        "UPDATE unidad_academica SET colegio_id = "
        "(SELECT id FROM colegio WHERE codigo = 'SIN-ASIGNAR') "
        "WHERE colegio_id IS NULL"
    )
    op.alter_column("unidad_academica", "colegio_id", nullable=False)
    op.create_foreign_key(
        "fk_unidad_academica_colegio",
        "unidad_academica",
        "colegio",
        ["colegio_id"],
        ["id"],
    )
    op.create_index(
        "ix_unidad_academica_colegio_id",
        "unidad_academica",
        ["colegio_id"],
    )

    permiso_global.create(op.get_bind(), checkfirst=True)
    tipo_exportacion.create(op.get_bind(), checkfirst=True)
    estado_exportacion.create(op.get_bind(), checkfirst=True)
    op.create_table(
        "permiso_global_usuario",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "usuario_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column("permiso", permiso_global, nullable=False),
        sa.Column(
            "concedido_por_id",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=True,
        ),
        sa.Column("activo", sa.Boolean(), nullable=False),
        sa.Column("concedido_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revocado_en", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motivo_revocacion", sa.String(500), nullable=True),
    )
    op.create_index(
        "ix_permiso_global_usuario_usuario_id",
        "permiso_global_usuario",
        ["usuario_id"],
    )
    op.create_index(
        "ix_permiso_global_usuario_permiso",
        "permiso_global_usuario",
        ["permiso"],
    )
    op.create_index(
        "uq_permiso_global_usuario_activo",
        "permiso_global_usuario",
        ["usuario_id", "permiso"],
        unique=True,
        postgresql_where=sa.text("activo = true"),
    )
    op.create_table(
        "exportacion_reporte",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "solicitado_por",
            sa.Integer(),
            sa.ForeignKey("usuario.id"),
            nullable=False,
        ),
        sa.Column("tipo", tipo_exportacion, nullable=False),
        sa.Column("filtros", postgresql.JSONB(), nullable=False),
        sa.Column("incluye_identidades", sa.Boolean(), nullable=False),
        sa.Column("estado", estado_exportacion, nullable=False),
        sa.Column("nombre_archivo", sa.String(255), nullable=True),
        sa.Column("filas", postgresql.JSONB(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completado_en", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_exportacion_reporte_solicitado_por",
        "exportacion_reporte",
        ["solicitado_por"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_exportacion_reporte_solicitado_por",
        table_name="exportacion_reporte",
    )
    op.drop_table("exportacion_reporte")
    op.drop_index(
        "uq_permiso_global_usuario_activo",
        table_name="permiso_global_usuario",
    )
    op.drop_index(
        "ix_permiso_global_usuario_permiso",
        table_name="permiso_global_usuario",
    )
    op.drop_index(
        "ix_permiso_global_usuario_usuario_id",
        table_name="permiso_global_usuario",
    )
    op.drop_table("permiso_global_usuario")
    estado_exportacion.drop(op.get_bind(), checkfirst=True)
    tipo_exportacion.drop(op.get_bind(), checkfirst=True)
    permiso_global.drop(op.get_bind(), checkfirst=True)
    op.drop_index(
        "ix_unidad_academica_colegio_id",
        table_name="unidad_academica",
    )
    op.drop_constraint(
        "fk_unidad_academica_colegio",
        "unidad_academica",
        type_="foreignkey",
    )
    op.drop_column("unidad_academica", "colegio_id")
    op.drop_table("colegio")
