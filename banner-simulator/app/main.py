from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, Header, Query
from sqlalchemy.orm import Session

from app.db import get_db
from app.generator import ensure_dataset, regenerate_dataset
from app.schemas import (
    AcademicContextOut,
    CourseOut,
    DatasetOut,
    DemoRunsResetIn,
    EligibilityIn,
    EligibilityOut,
    HealthOut,
    RegistrationAttemptIn,
    RegistrationAttemptOut,
    ResetOut,
    ScenarioAdvanceIn,
    ScenarioAdvanceOut,
    SectionOut,
    TermOut,
)
from app.security import require_admin_key, require_service_key
from app.service import (
    academic_context,
    advance_scenario,
    current_dataset,
    dataset_out,
    eligibility,
    get_attempt,
    get_section,
    list_courses,
    list_sections,
    list_terms,
    meta_for,
    register,
    reset_runs,
)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_dataset()
    yield


app = FastAPI(
    title="Banner Simulator",
    version="1.0.0",
    lifespan=lifespan,
)


@app.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    return HealthOut(status="ok")


@app.get("/ready", response_model=HealthOut)
def ready(db: Session = Depends(get_db)) -> HealthOut:
    current_dataset(db)
    return HealthOut(status="ready")


@app.get(
    "/api/v1/datasets/current",
    response_model=DatasetOut,
    dependencies=[Depends(require_service_key)],
)
def get_current_dataset(db: Session = Depends(get_db)) -> DatasetOut:
    return dataset_out(db)


@app.get(
    "/api/v1/terms",
    response_model=list[TermOut],
    dependencies=[Depends(require_service_key)],
)
def get_terms(db: Session = Depends(get_db)) -> list[TermOut]:
    return list_terms(db)


@app.get(
    "/api/v1/terms/{term_id}/courses",
    response_model=list[CourseOut],
    dependencies=[Depends(require_service_key)],
)
def get_courses(term_id: str, db: Session = Depends(get_db)) -> list[CourseOut]:
    return list_courses(db, term_id)


@app.get(
    "/api/v1/terms/{term_id}/sections",
    response_model=list[SectionOut],
    dependencies=[Depends(require_service_key)],
)
def get_sections(
    term_id: str,
    course_code: Annotated[str | None, Query(alias="courseCode")] = None,
    db: Session = Depends(get_db),
) -> list[SectionOut]:
    return list_sections(db, term_id, course_code)


@app.get(
    "/api/v1/sections/{nrc}",
    response_model=SectionOut,
    dependencies=[Depends(require_service_key)],
)
def get_section_by_nrc(nrc: str, db: Session = Depends(get_db)) -> SectionOut:
    return get_section(db, nrc)


@app.get(
    "/api/v1/students/{student_id}/academic-context",
    response_model=AcademicContextOut,
    dependencies=[Depends(require_service_key)],
)
def get_academic_context(
    student_id: str,
    term_id: Annotated[str, Query(alias="termId")],
    db: Session = Depends(get_db),
) -> AcademicContextOut:
    return academic_context(db, student_id=student_id, term_id=term_id)


@app.post(
    "/api/v1/eligibility/validate",
    response_model=EligibilityOut,
    dependencies=[Depends(require_service_key)],
)
def validate_eligibility(
    data: EligibilityIn,
    db: Session = Depends(get_db),
) -> EligibilityOut:
    return eligibility(db, data)


@app.post(
    "/api/v1/registration/attempts",
    response_model=RegistrationAttemptOut,
    dependencies=[Depends(require_service_key)],
)
def create_registration_attempt(
    data: RegistrationAttemptIn,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    db: Session = Depends(get_db),
) -> RegistrationAttemptOut:
    return register(db, data, idempotency_key=idempotency_key)


@app.get(
    "/api/v1/registration/attempts/{attempt_id}",
    response_model=RegistrationAttemptOut,
    dependencies=[Depends(require_service_key)],
)
def read_registration_attempt(
    attempt_id: str,
    db: Session = Depends(get_db),
) -> RegistrationAttemptOut:
    return get_attempt(db, attempt_id)


@app.post(
    "/internal/v1/demo-runs/{demo_run_id}/advance",
    response_model=ScenarioAdvanceOut,
    dependencies=[Depends(require_admin_key)],
)
def advance_demo_run(
    demo_run_id: str,
    data: ScenarioAdvanceIn,
    idempotency_key: Annotated[str, Header(alias="Idempotency-Key")],
    db: Session = Depends(get_db),
) -> ScenarioAdvanceOut:
    return advance_scenario(
        db,
        demo_run_id=demo_run_id,
        data=data,
        idempotency_key=idempotency_key,
    )


@app.post(
    "/internal/v1/demo-runs/reset",
    response_model=ResetOut,
    dependencies=[Depends(require_admin_key)],
)
def reset_demo_run_set(
    data: DemoRunsResetIn,
    db: Session = Depends(get_db),
) -> ResetOut:
    removed, affected_sections = reset_runs(db, data.run_ids)
    return ResetOut(
        scope="DEMO_RUNS",
        removed_enrollments=removed,
        run_ids=data.run_ids,
        affected_sections=affected_sections,
        dataset=dataset_out(db),
    )


@app.post(
    "/internal/v1/reset",
    response_model=ResetOut,
    dependencies=[Depends(require_admin_key)],
)
def reset_full_dataset() -> ResetOut:
    dataset = regenerate_dataset()
    from app.db import SessionLocal

    with SessionLocal() as db:
        return ResetOut(
            scope="FULL",
            dataset=dataset_out(db, dataset),
        )

