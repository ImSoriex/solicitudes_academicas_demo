from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class BannerDto(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SyntheticMeta(BannerDto):
    syntheticData: bool
    simulationId: str
    seed: int
    manifestVersion: str
    generatedAt: datetime
    lastVerifiedAt: datetime


class Dataset(BannerDto):
    id: str
    seed: int
    manifest_version: str
    generated_at: datetime
    student_count: int
    section_count: int
    enrollment_count: int
    status: str
    meta: SyntheticMeta


class Term(BannerDto):
    id: str
    code: str
    name: str
    part_of_term: str
    starts_on: date
    ends_on: date
    active: bool


class Course(BannerDto):
    id: str
    code: str
    prefix: str
    number: str
    title: str
    credits: Decimal
    provenance: str
    prerequisites: list[str]
    corequisites: list[str]


class Meeting(BannerDto):
    day_of_week: int
    starts_at: time
    ends_at: time


class Section(BannerDto):
    id: str
    term_id: str
    course_id: str
    section_number: str
    nrc: str
    component: str
    component_index: int
    gradable: bool
    own_credits: Decimal
    room: str
    physical_capacity: int
    operational_capacity: int
    enrolled: int
    available: int
    waitlist: int
    link_group: str | None
    required_link_group: str | None
    starts_on: date
    ends_on: date
    course: Course
    meetings: list[Meeting]


class Student(BannerDto):
    student_id: str
    display_name: str
    program: str
    approved_credits: Decimal


class Enrollment(BannerDto):
    id: int
    status: str
    active: bool
    origin: str
    demo_run_id: str | None
    created_at: datetime
    section: Section


class Restriction(BannerDto):
    id: int
    code: str
    description: str
    course_code: str | None
    active: bool


class Permit(BannerDto):
    id: int
    code: str
    course_code: str | None
    section_nrc: str | None
    active: bool


class AcademicSummary(BannerDto):
    enrolled_credits: Decimal
    enrollment_count: int
    complete: bool


class AcademicContext(BannerDto):
    student: Student
    academic_summary: AcademicSummary
    enrollments: list[Enrollment]
    restrictions: list[Restriction]
    permits: list[Permit]
    meta: SyntheticMeta


class EligibilityReason(BannerDto):
    code: str
    message: str
    severity: str


class Eligibility(BannerDto):
    eligible: bool
    reasons: list[EligibilityReason]
    sections: list[Section]
    restrictions: list[Restriction]
    permits: list[Permit]
    meta: SyntheticMeta


class RegistrationAttempt(BannerDto):
    id: str
    idempotency_key: str
    student_id: str
    term_id: str
    nrcs: list[str]
    demo_run_id: str
    status: str
    result_code: str
    reasons: list[EligibilityReason]
    created_at: datetime
    meta: SyntheticMeta


class ScenarioResult(BannerDto):
    demo_run_id: str
    transition: str
    applied: bool
    result: dict
    meta: SyntheticMeta


class ResetResult(BannerDto):
    scope: str
    removed_enrollments: int = 0
    run_ids: list[str] = Field(default_factory=list)
    affected_sections: list[Section] = Field(default_factory=list)
    dataset: Dataset
