from __future__ import annotations

from datetime import date, datetime, time
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class SyntheticMeta(BaseModel):
    syntheticData: bool = True
    simulationId: str
    seed: int
    manifestVersion: str
    generatedAt: datetime
    lastVerifiedAt: datetime


class DatasetOut(BaseModel):
    id: str
    seed: int
    manifest_version: str
    generated_at: datetime
    student_count: int
    section_count: int
    enrollment_count: int
    status: str
    meta: SyntheticMeta


class TermOut(BaseModel):
    id: str
    code: str
    name: str
    part_of_term: str
    starts_on: date
    ends_on: date
    active: bool


class CourseOut(BaseModel):
    id: str
    code: str
    prefix: str
    number: str
    title: str
    credits: Decimal
    provenance: str
    prerequisites: list[str]
    corequisites: list[str]


class MeetingOut(BaseModel):
    day_of_week: int
    starts_at: time
    ends_at: time


class SectionOut(BaseModel):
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
    course: CourseOut
    meetings: list[MeetingOut]


class StudentOut(BaseModel):
    student_id: str
    display_name: str
    program: str
    approved_credits: Decimal


class EnrollmentOut(BaseModel):
    id: int
    status: str
    active: bool
    origin: str
    demo_run_id: str | None
    created_at: datetime
    section: SectionOut


class RestrictionOut(BaseModel):
    id: int
    code: str
    description: str
    course_code: str | None
    active: bool


class PermitOut(BaseModel):
    id: int
    code: str
    course_code: str | None
    section_nrc: str | None
    active: bool


class AcademicSummaryOut(BaseModel):
    enrolled_credits: Decimal
    enrollment_count: int
    complete: bool = True


class AcademicContextOut(BaseModel):
    student: StudentOut
    academic_summary: AcademicSummaryOut
    enrollments: list[EnrollmentOut]
    restrictions: list[RestrictionOut]
    permits: list[PermitOut]
    meta: SyntheticMeta


class EligibilityIn(BaseModel):
    simulation_id: str
    student_id: str
    term_id: str
    nrcs: list[str] = Field(min_length=1, max_length=10)
    demo_run_id: str | None = None


class EligibilityReason(BaseModel):
    code: str
    message: str
    severity: str = "ERROR"


class EligibilityOut(BaseModel):
    eligible: bool
    reasons: list[EligibilityReason]
    sections: list[SectionOut]
    restrictions: list[RestrictionOut]
    permits: list[PermitOut]
    meta: SyntheticMeta


class RegistrationAttemptIn(EligibilityIn):
    demo_run_id: str


class RegistrationAttemptOut(BaseModel):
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


class ScenarioAdvanceIn(BaseModel):
    simulation_id: str
    student_id: str
    transition: str


class ScenarioAdvanceOut(BaseModel):
    demo_run_id: str
    transition: str
    applied: bool
    result: dict
    meta: SyntheticMeta


class DemoRunsResetIn(BaseModel):
    run_ids: list[str] = Field(min_length=1, max_length=100)


class ResetOut(BaseModel):
    scope: str
    removed_enrollments: int = 0
    run_ids: list[str] = Field(default_factory=list)
    affected_sections: list[SectionOut] = Field(default_factory=list)
    dataset: DatasetOut


class ListOut(BaseModel):
    items: list
    meta: SyntheticMeta


class HealthOut(BaseModel):
    status: str

