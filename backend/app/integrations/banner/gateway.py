from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Generic, Protocol, TypeVar

from app.integrations.banner.dto import (
    AcademicContext,
    Course,
    Dataset,
    Eligibility,
    RegistrationAttempt,
    ResetResult,
    ScenarioResult,
    Section,
    Term,
)


T = TypeVar("T")


@dataclass(frozen=True)
class GatewayResult(Generic[T]):
    value: T
    verified_at: datetime
    stale: bool = False


class BannerGateway(Protocol):
    def current_dataset(self, *, force_refresh: bool = False) -> GatewayResult[Dataset]: ...

    def list_terms(self, *, force_refresh: bool = False) -> GatewayResult[list[Term]]: ...

    def list_courses(
        self,
        term_id: str,
        *,
        force_refresh: bool = False,
    ) -> GatewayResult[list[Course]]: ...

    def list_sections(
        self,
        term_id: str,
        *,
        course_code: str | None = None,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[list[Section]]: ...

    def get_section(
        self,
        nrc: str,
        *,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[Section]: ...

    def academic_context(
        self,
        student_id: str,
        term_id: str,
        *,
        force_refresh: bool = False,
        allow_stale: bool = True,
    ) -> GatewayResult[AcademicContext]: ...

    def validate_eligibility(
        self,
        *,
        simulation_id: str,
        student_id: str,
        term_id: str,
        nrcs: list[str],
        demo_run_id: str | None,
    ) -> Eligibility: ...


class RegistrationSimulationPort(Protocol):
    def simulate_registration(
        self,
        *,
        simulation_id: str,
        student_id: str,
        term_id: str,
        nrcs: list[str],
        demo_run_id: str,
        idempotency_key: str,
    ) -> RegistrationAttempt: ...


class ScenarioSimulationPort(Protocol):
    def advance_scenario(
        self,
        *,
        simulation_id: str,
        student_id: str,
        demo_run_id: str,
        transition: str,
        idempotency_key: str,
    ) -> ScenarioResult: ...

    def reset_demo_runs(self, run_ids: list[str]) -> ResetResult: ...

    def reset_all(self) -> ResetResult: ...
