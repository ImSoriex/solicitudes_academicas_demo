"""Esquema inicial del primer incremento.

Revision ID: 0001
Revises:
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

estado = postgresql.ENUM(
    "RECIBIDA", "EN_REVISION", "ESPERA_ESTUDIANTE", "ESPERA_GESTION",
    "ESPERA_INSCRIPCION", "CERRADA", "CANCELADA",
    name="estado_solicitud", create_type=False,
)


def upgrade() -> None:
    estado.create(op.get_bind(), checkfirst=True)
    op.create_table("usuario", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("email", sa.String(255), nullable=False), sa.Column("nombre", sa.String(120), nullable=False), sa.Column("password_hash", sa.String(255), nullable=False), sa.Column("activo", sa.Boolean(), nullable=False), sa.UniqueConstraint("email"))
    op.create_index("ix_usuario_email", "usuario", ["email"])
    op.create_table("unidad_academica", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("codigo", sa.String(20), nullable=False), sa.Column("nombre", sa.String(120), nullable=False), sa.Column("activa", sa.Boolean(), nullable=False), sa.UniqueConstraint("codigo"))
    op.create_table("periodo", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("codigo", sa.String(30), nullable=False), sa.Column("nombre", sa.String(100), nullable=False), sa.Column("fecha_inicio", sa.Date(), nullable=False), sa.Column("fecha_fin", sa.Date(), nullable=False), sa.Column("activo", sa.Boolean(), nullable=False), sa.UniqueConstraint("codigo"))
    op.create_table("estudiante", sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), primary_key=True), sa.Column("codigo_demo", sa.String(40), nullable=False), sa.UniqueConstraint("codigo_demo"))
    op.create_table("coordinador_unidad", sa.Column("usuario_id", sa.Integer(), sa.ForeignKey("usuario.id"), primary_key=True), sa.Column("unidad_id", sa.Integer(), sa.ForeignKey("unidad_academica.id"), primary_key=True), sa.Column("activo", sa.Boolean(), nullable=False))
    op.create_table("curso", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("codigo", sa.String(30), nullable=False), sa.Column("nombre", sa.String(150), nullable=False), sa.Column("unidad_id", sa.Integer(), sa.ForeignKey("unidad_academica.id"), nullable=False), sa.Column("activo", sa.Boolean(), nullable=False), sa.UniqueConstraint("codigo"))
    op.create_index("ix_curso_unidad_id", "curso", ["unidad_id"])
    op.create_table("seccion", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("periodo_id", sa.Integer(), sa.ForeignKey("periodo.id"), nullable=False), sa.Column("curso_id", sa.Integer(), sa.ForeignKey("curso.id"), nullable=False), sa.Column("nrc", sa.String(20), nullable=False), sa.Column("componente", sa.String(40), nullable=False), sa.Column("cupo_publicado", sa.Integer()), sa.Column("inscritos", sa.Integer()), sa.Column("activa", sa.Boolean(), nullable=False), sa.UniqueConstraint("periodo_id", "nrc", name="uq_seccion_periodo_nrc"))
    op.create_index("ix_seccion_periodo_id", "seccion", ["periodo_id"])
    op.create_index("ix_seccion_curso_id", "seccion", ["curso_id"])
    op.create_table("solicitud", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("codigo_publico", sa.String(20), nullable=False), sa.Column("estudiante_id", sa.Integer(), sa.ForeignKey("estudiante.usuario_id"), nullable=False), sa.Column("periodo_id", sa.Integer(), sa.ForeignKey("periodo.id"), nullable=False), sa.Column("curso_id", sa.Integer(), sa.ForeignKey("curso.id"), nullable=False), sa.Column("unidad_id", sa.Integer(), sa.ForeignKey("unidad_academica.id"), nullable=False), sa.Column("seccion_preferida_id", sa.Integer(), sa.ForeignKey("seccion.id")), sa.Column("explicacion", sa.Text(), nullable=False), sa.Column("estado", estado, nullable=False), sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False), sa.Column("actualizado_en", sa.DateTime(timezone=True), nullable=False))
    for name in ("codigo_publico", "estudiante_id", "periodo_id", "curso_id", "unidad_id"):
        op.create_index(f"ix_solicitud_{name}", "solicitud", [name], unique=name == "codigo_publico")
    op.create_index("uq_solicitud_abierta", "solicitud", ["estudiante_id", "curso_id", "periodo_id"], unique=True, postgresql_where=sa.text("estado NOT IN ('CERRADA', 'CANCELADA')"))
    op.create_table("evento_solicitud", sa.Column("id", sa.Integer(), primary_key=True), sa.Column("solicitud_id", sa.Integer(), sa.ForeignKey("solicitud.id"), nullable=False), sa.Column("autor_id", sa.Integer(), sa.ForeignKey("usuario.id"), nullable=False), sa.Column("tipo", sa.String(40), nullable=False), sa.Column("estado_anterior", estado), sa.Column("estado_nuevo", estado, nullable=False), sa.Column("detalle", sa.Text(), nullable=False), sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False))
    op.create_index("ix_evento_solicitud_solicitud_id", "evento_solicitud", ["solicitud_id"])


def downgrade() -> None:
    op.drop_table("evento_solicitud")
    op.drop_table("solicitud")
    op.drop_table("seccion")
    op.drop_table("curso")
    op.drop_table("coordinador_unidad")
    op.drop_table("estudiante")
    op.drop_table("periodo")
    op.drop_table("unidad_academica")
    op.drop_table("usuario")
    estado.drop(op.get_bind(), checkfirst=True)
