from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    Numeric,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class SimulationDataset(Base):
    __tablename__ = "simulation_dataset"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    seed: Mapped[int] = mapped_column(Integer)
    manifest_version: Mapped[str] = mapped_column(String(40))
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    student_count: Mapped[int] = mapped_column(Integer)
    section_count: Mapped[int] = mapped_column(Integer)
    enrollment_count: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), index=True)


class AcademicTerm(Base):
    __tablename__ = "academic_term"
    __table_args__ = (
        UniqueConstraint("simulation_dataset_id", "code"),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(120))
    part_of_term: Mapped[str] = mapped_column(String(40))
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Course(Base):
    __tablename__ = "course"
    __table_args__ = (
        UniqueConstraint("simulation_dataset_id", "code"),
    )

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(30), index=True)
    prefix: Mapped[str] = mapped_column(String(10))
    number: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(180))
    credits: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    provenance: Mapped[str] = mapped_column(String(30))
    prerequisites: Mapped[list[str]] = mapped_column(JSON, default=list)
    corequisites: Mapped[list[str]] = mapped_column(JSON, default=list)


class Section(Base):
    __tablename__ = "section"
    __table_args__ = (
        UniqueConstraint("simulation_dataset_id", "nrc"),
        UniqueConstraint(
            "simulation_dataset_id",
            "term_id",
            "course_id",
            "component",
            "component_index",
        ),
    )

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    term_id: Mapped[str] = mapped_column(ForeignKey("academic_term.id"), index=True)
    course_id: Mapped[str] = mapped_column(ForeignKey("course.id"), index=True)
    section_number: Mapped[str] = mapped_column(String(20))
    nrc: Mapped[str] = mapped_column(String(30), index=True)
    component: Mapped[str] = mapped_column(String(1))
    component_index: Mapped[int] = mapped_column(Integer)
    gradable: Mapped[bool] = mapped_column(Boolean)
    own_credits: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    room: Mapped[str] = mapped_column(String(40))
    physical_capacity: Mapped[int] = mapped_column(Integer)
    operational_capacity: Mapped[int] = mapped_column(Integer)
    enrolled: Mapped[int] = mapped_column(Integer, default=0)
    available: Mapped[int] = mapped_column(Integer, default=0)
    waitlist: Mapped[int] = mapped_column(Integer, default=0)
    link_group: Mapped[str | None] = mapped_column(String(80), nullable=True)
    required_link_group: Mapped[str | None] = mapped_column(
        String(80), nullable=True
    )
    starts_on: Mapped[date] = mapped_column(Date)
    ends_on: Mapped[date] = mapped_column(Date)

    course: Mapped[Course] = relationship(lazy="joined")
    meetings: Mapped[list[SectionMeeting]] = relationship(
        back_populates="section",
        cascade="all, delete-orphan",
        order_by="SectionMeeting.day_of_week, SectionMeeting.starts_at",
        lazy="selectin",
    )


Index("ix_section_term_course", Section.term_id, Section.course_id)


class SectionMeeting(Base):
    __tablename__ = "section_meeting"
    __table_args__ = (
        UniqueConstraint("section_id", "day_of_week", "starts_at", "ends_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    section_id: Mapped[str] = mapped_column(
        ForeignKey("section.id", ondelete="CASCADE"),
        index=True,
    )
    day_of_week: Mapped[int] = mapped_column(Integer)
    starts_at: Mapped[time] = mapped_column(Time)
    ends_at: Mapped[time] = mapped_column(Time)

    section: Mapped[Section] = relationship(back_populates="meetings")


class StudentRecord(Base):
    __tablename__ = "student_record"
    __table_args__ = (
        UniqueConstraint("simulation_dataset_id", "student_id"),
    )

    id: Mapped[str] = mapped_column(String(120), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    student_id: Mapped[str] = mapped_column(String(40), index=True)
    display_name: Mapped[str] = mapped_column(String(120))
    program: Mapped[str] = mapped_column(String(120))
    approved_credits: Mapped[Decimal] = mapped_column(Numeric(7, 2))


class Enrollment(Base):
    __tablename__ = "enrollment"
    __table_args__ = (
        UniqueConstraint("simulation_dataset_id", "student_id", "section_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    student_id: Mapped[str] = mapped_column(
        ForeignKey("student_record.id", ondelete="CASCADE"),
        index=True,
    )
    section_id: Mapped[str] = mapped_column(
        ForeignKey("section.id", ondelete="CASCADE"),
        index=True,
    )
    status: Mapped[str] = mapped_column(String(30), default="REGISTERED")
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    origin: Mapped[str] = mapped_column(String(30), default="BASE")
    demo_run_id: Mapped[str | None] = mapped_column(
        String(80), nullable=True, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    section: Mapped[Section] = relationship(lazy="joined")


class Restriction(Base):
    __tablename__ = "restriction"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    student_id: Mapped[str] = mapped_column(
        ForeignKey("student_record.id", ondelete="CASCADE"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(String(180))
    course_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    origin: Mapped[str] = mapped_column(String(30), default="BASE")
    demo_run_id: Mapped[str | None] = mapped_column(
        String(80), nullable=True, index=True
    )


class Permit(Base):
    __tablename__ = "permit"

    id: Mapped[int] = mapped_column(primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    student_id: Mapped[str] = mapped_column(
        ForeignKey("student_record.id", ondelete="CASCADE"),
        index=True,
    )
    code: Mapped[str] = mapped_column(String(40))
    course_code: Mapped[str | None] = mapped_column(String(30), nullable=True)
    section_nrc: Mapped[str | None] = mapped_column(String(30), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    origin: Mapped[str] = mapped_column(String(30), default="BASE")
    demo_run_id: Mapped[str | None] = mapped_column(
        String(80), nullable=True, index=True
    )


class RegistrationAttempt(Base):
    __tablename__ = "registration_attempt"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    student_id: Mapped[str] = mapped_column(String(120), index=True)
    term_id: Mapped[str] = mapped_column(String(80))
    nrcs: Mapped[list[str]] = mapped_column(JSON)
    demo_run_id: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(30))
    result_code: Mapped[str] = mapped_column(String(50))
    reasons: Mapped[list[dict[str, str]]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ScenarioTransition(Base):
    __tablename__ = "scenario_transition"
    __table_args__ = (
        UniqueConstraint("demo_run_id", "transition"),
    )

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    simulation_dataset_id: Mapped[str] = mapped_column(
        ForeignKey("simulation_dataset.id", ondelete="CASCADE"),
        index=True,
    )
    demo_run_id: Mapped[str] = mapped_column(String(80), index=True)
    transition: Mapped[str] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(120), unique=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    result: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

