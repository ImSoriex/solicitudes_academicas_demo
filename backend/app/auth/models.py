from sqlalchemy import Boolean, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base


class Usuario(Base):
    __tablename__ = "usuario"
    __table_args__ = (
        UniqueConstraint("email"),
        Index("ix_usuario_email", "email"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255))
    nombre: Mapped[str] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(Boolean, default=True)


class Estudiante(Base):
    __tablename__ = "estudiante"

    id: Mapped[int] = mapped_column(primary_key=True)
    usuario_id: Mapped[int | None] = mapped_column(
        ForeignKey("usuario.id"),
        nullable=True,
        unique=True,
        index=True,
    )
    codigo_demo: Mapped[str] = mapped_column(String(40), unique=True)
    banner_student_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    nombre_demo: Mapped[str] = mapped_column(String(120))
    es_interactivo: Mapped[bool] = mapped_column(Boolean, default=False, index=True)

    usuario: Mapped[Usuario | None] = relationship(lazy="joined")
