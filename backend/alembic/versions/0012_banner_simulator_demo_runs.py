"""Integra referencias Banner, ejecuciones demo y metadatos de procedencia.

Revision ID: 0012
Revises: 0011
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0012"
down_revision = "0011"
branch_labels = None
depends_on = None


def _source_columns(table: str) -> None:
    op.add_column(table, sa.Column("source_system", sa.String(40), nullable=True))
    op.add_column(table, sa.Column("simulation_id", sa.String(80), nullable=True))
    op.add_column(table, sa.Column("source_last_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(table, sa.Column("data_context", postgresql.JSONB(), nullable=True))


def upgrade() -> None:
    # Conserva los identificadores previos como nuevos ids para que las FKs
    # existentes puedan cambiar de destino sin reescribir sus valores.
    op.add_column("estudiante", sa.Column("id", sa.Integer(), nullable=True))
    op.add_column("estudiante", sa.Column("banner_student_id", sa.String(40), nullable=True))
    op.add_column("estudiante", sa.Column("nombre_demo", sa.String(120), nullable=True))
    op.add_column(
        "estudiante",
        sa.Column("es_interactivo", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.execute("UPDATE estudiante SET id = usuario_id")
    op.execute(
        """
        UPDATE estudiante AS e
        SET banner_student_id = 'LEGACY-' || e.usuario_id::text,
            nombre_demo = u.nombre
        FROM usuario AS u
        WHERE u.id = e.usuario_id
        """
    )

    for table in ("solicitud", "inscripcion", "contexto_academico"):
        op.drop_constraint(f"{table}_estudiante_id_fkey", table, type_="foreignkey")
    op.drop_constraint("estudiante_pkey", "estudiante", type_="primary")
    op.create_primary_key("estudiante_pkey", "estudiante", ["id"])
    op.alter_column("estudiante", "id", nullable=False)
    op.alter_column("estudiante", "usuario_id", nullable=True)
    op.alter_column("estudiante", "banner_student_id", nullable=False)
    op.alter_column("estudiante", "nombre_demo", nullable=False)
    op.create_index(
        "ix_estudiante_usuario_id", "estudiante", ["usuario_id"], unique=True
    )
    op.create_index(
        "ix_estudiante_banner_student_id",
        "estudiante",
        ["banner_student_id"],
        unique=True,
    )
    op.create_index("ix_estudiante_es_interactivo", "estudiante", ["es_interactivo"])
    op.alter_column("estudiante", "es_interactivo", server_default=None)
    op.execute("CREATE SEQUENCE estudiante_id_seq OWNED BY estudiante.id")
    op.execute(
        "SELECT setval('estudiante_id_seq', COALESCE((SELECT MAX(id) FROM estudiante), 0) + 1, false)"
    )
    op.execute(
        "ALTER TABLE estudiante ALTER COLUMN id SET DEFAULT nextval('estudiante_id_seq')"
    )
    for table in ("solicitud", "inscripcion", "contexto_academico"):
        op.create_foreign_key(
            f"{table}_estudiante_id_fkey",
            table,
            "estudiante",
            ["estudiante_id"],
            ["id"],
        )

    op.create_table(
        "demo_run",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("usuario_id", sa.Integer(), nullable=False),
        sa.Column("estudiante_id", sa.Integer(), nullable=False),
        sa.Column("estado", sa.String(20), nullable=False),
        sa.Column("iniciado_en", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finalizado_en", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["usuario_id"], ["usuario.id"]),
        sa.ForeignKeyConstraint(["estudiante_id"], ["estudiante.id"]),
    )
    op.create_index("ix_demo_run_usuario_id", "demo_run", ["usuario_id"])
    op.create_index("ix_demo_run_estudiante_id", "demo_run", ["estudiante_id"])
    op.create_index("ix_demo_run_estado", "demo_run", ["estado"])
    op.create_index(
        "uq_demo_run_activo_estudiante",
        "demo_run",
        ["estudiante_id"],
        unique=True,
        postgresql_where=sa.text("estado = 'ACTIVE'"),
    )

    op.add_column("solicitud", sa.Column("demo_run_id", sa.String(80), nullable=True))
    op.create_index("ix_solicitud_demo_run_id", "solicitud", ["demo_run_id"])
    op.create_foreign_key(
        "fk_solicitud_demo_run",
        "solicitud",
        "demo_run",
        ["demo_run_id"],
        ["id"],
        ondelete="SET NULL",
    )

    for table in ("inscripcion", "contexto_academico"):
        op.add_column(table, sa.Column("demo_run_id", sa.String(80), nullable=True))
        op.create_index(f"ix_{table}_demo_run_id", table, ["demo_run_id"])
        op.create_foreign_key(
            f"fk_{table}_demo_run",
            table,
            "demo_run",
            ["demo_run_id"],
            ["id"],
            ondelete="SET NULL",
        )
        _source_columns(table)

    _source_columns("observacion_seccion")

    for table in ("periodo", "curso", "seccion"):
        _source_columns(table)
        op.add_column(table, sa.Column("source_id", sa.String(120), nullable=True))
        op.create_index(f"ix_{table}_source_id", table, ["source_id"])

    op.add_column("curso", sa.Column("creditos", sa.Float(), nullable=True))
    op.add_column("curso", sa.Column("procedencia_catalogo", sa.String(30), nullable=True))
    op.add_column("curso", sa.Column("prerrequisitos", postgresql.JSONB(), nullable=True))
    op.add_column("curso", sa.Column("correquisitos", postgresql.JSONB(), nullable=True))

    op.add_column("seccion", sa.Column("numero_seccion", sa.String(20), nullable=True))
    op.add_column("seccion", sa.Column("aula", sa.String(40), nullable=True))
    op.add_column("seccion", sa.Column("lista_espera", sa.Integer(), nullable=True))
    op.add_column("seccion", sa.Column("calificable", sa.Boolean(), nullable=True))

    op.create_table(
        "verificacion_academica",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("solicitud_id", sa.Integer(), nullable=False),
        sa.Column("evento_id", sa.Integer(), nullable=True),
        sa.Column("demo_run_id", sa.String(80), nullable=True),
        sa.Column("purpose", sa.String(60), nullable=False),
        sa.Column("source_system", sa.String(40), nullable=False),
        sa.Column("simulation_id", sa.String(80), nullable=False),
        sa.Column("source_last_verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("data_context", postgresql.JSONB(), nullable=False),
        sa.Column("creado_en", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["solicitud_id"], ["solicitud.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["evento_id"], ["evento_solicitud.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["demo_run_id"], ["demo_run.id"], ondelete="SET NULL"),
    )
    for column in ("solicitud_id", "evento_id", "demo_run_id"):
        op.create_index(
            f"ix_verificacion_academica_{column}",
            "verificacion_academica",
            [column],
        )


def downgrade() -> None:
    op.drop_table("verificacion_academica")

    for column in ("calificable", "lista_espera", "aula", "numero_seccion"):
        op.drop_column("seccion", column)
    for column in ("correquisitos", "prerrequisitos", "procedencia_catalogo", "creditos"):
        op.drop_column("curso", column)
    for table in ("seccion", "curso", "periodo"):
        op.drop_index(f"ix_{table}_source_id", table_name=table)
        for column in (
            "source_id",
            "data_context",
            "source_last_verified_at",
            "simulation_id",
            "source_system",
        ):
            op.drop_column(table, column)

    for column in (
        "data_context",
        "source_last_verified_at",
        "simulation_id",
        "source_system",
    ):
        op.drop_column("observacion_seccion", column)

    for table in ("contexto_academico", "inscripcion"):
        for column in (
            "data_context",
            "source_last_verified_at",
            "simulation_id",
            "source_system",
        ):
            op.drop_column(table, column)
        op.drop_constraint(f"fk_{table}_demo_run", table, type_="foreignkey")
        op.drop_index(f"ix_{table}_demo_run_id", table_name=table)
        op.drop_column(table, "demo_run_id")

    op.drop_constraint("fk_solicitud_demo_run", "solicitud", type_="foreignkey")
    op.drop_index("ix_solicitud_demo_run_id", table_name="solicitud")
    op.drop_column("solicitud", "demo_run_id")
    op.drop_table("demo_run")

    # El esquema anterior no puede representar referencias sin usuario. Los
    # casos de volumen sintético se retiran antes de restaurar esa restricción.
    op.execute(
        """
        UPDATE solicitud SET evento_accion_pendiente_id = NULL,
                             alternativa_inscripcion_id = NULL
        WHERE estudiante_id IN (
            SELECT id FROM estudiante WHERE usuario_id IS NULL
        )
        """
    )
    op.execute(
        """
        DELETE FROM notificacion WHERE solicitud_id IN (
            SELECT id FROM solicitud WHERE estudiante_id IN (
                SELECT id FROM estudiante WHERE usuario_id IS NULL
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM alternativa_seccion WHERE alternativa_id IN (
            SELECT id FROM alternativa WHERE solicitud_id IN (
                SELECT id FROM solicitud WHERE estudiante_id IN (
                    SELECT id FROM estudiante WHERE usuario_id IS NULL
                )
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM alternativa WHERE solicitud_id IN (
            SELECT id FROM solicitud WHERE estudiante_id IN (
                SELECT id FROM estudiante WHERE usuario_id IS NULL
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM evento_solicitud WHERE solicitud_id IN (
            SELECT id FROM solicitud WHERE estudiante_id IN (
                SELECT id FROM estudiante WHERE usuario_id IS NULL
            )
        )
        """
    )
    op.execute(
        """
        DELETE FROM solicitud WHERE estudiante_id IN (
            SELECT id FROM estudiante WHERE usuario_id IS NULL
        )
        """
    )
    op.execute(
        "DELETE FROM inscripcion WHERE estudiante_id IN "
        "(SELECT id FROM estudiante WHERE usuario_id IS NULL)"
    )
    op.execute(
        "DELETE FROM contexto_academico WHERE estudiante_id IN "
        "(SELECT id FROM estudiante WHERE usuario_id IS NULL)"
    )
    op.execute("DELETE FROM estudiante WHERE usuario_id IS NULL")
    for table in ("solicitud", "inscripcion", "contexto_academico"):
        op.drop_constraint(f"{table}_estudiante_id_fkey", table, type_="foreignkey")
        op.execute(
            f"""
            UPDATE {table} AS target
            SET estudiante_id = e.usuario_id
            FROM estudiante AS e
            WHERE target.estudiante_id = e.id
              AND e.usuario_id IS NOT NULL
            """
        )
    op.drop_constraint("estudiante_pkey", "estudiante", type_="primary")
    op.execute("ALTER TABLE estudiante ALTER COLUMN id DROP DEFAULT")
    op.execute("DROP SEQUENCE estudiante_id_seq")
    op.drop_index("ix_estudiante_es_interactivo", table_name="estudiante")
    op.drop_index("ix_estudiante_banner_student_id", table_name="estudiante")
    op.drop_index("ix_estudiante_usuario_id", table_name="estudiante")
    op.alter_column("estudiante", "usuario_id", nullable=False)
    op.create_primary_key("estudiante_pkey", "estudiante", ["usuario_id"])
    for table in ("solicitud", "inscripcion", "contexto_academico"):
        op.create_foreign_key(
            f"{table}_estudiante_id_fkey",
            table,
            "estudiante",
            ["estudiante_id"],
            ["usuario_id"],
        )
    for column in ("es_interactivo", "nombre_demo", "banner_student_id", "id"):
        op.drop_column("estudiante", column)
