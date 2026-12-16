from __future__ import annotations

import hashlib
import json
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Iterable

from fastapi import HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.generator import (
    _overlap,
    generation_lock,
    load_current_manifest,
    recalculate_section_capacity,
    reset_demo_runs,
)
from app.models import (
    AcademicTerm,
    Course,
    Enrollment,
    Permit,
    RegistrationAttempt,
    Restriction,
    ScenarioTransition,
    Section,
    SimulationDataset,
    StudentRecord,
)
from app.schemas import (
    AcademicContextOut,
    AcademicSummaryOut,
    CourseOut,
    DatasetOut,
    EligibilityIn,
    EligibilityOut,
    EligibilityReason,
    EnrollmentOut,
    MeetingOut,
    PermitOut,
    RegistrationAttemptIn,
    RegistrationAttemptOut,
    RestrictionOut,
    ScenarioAdvanceIn,
    ScenarioAdvanceOut,
    SectionOut,
    StudentOut,
    SyntheticMeta,
    TermOut,
)


ATTEMPT_NAMESPACE = uuid.UUID("ea04002f-c80e-44c0-a8b9-51a052bc1500")
TRANSITION_NAMESPACE = uuid.UUID("79334593-73c6-454f-bf1a-dcdffdc85e68")


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def current_dataset(db: Session) -> SimulationDataset:
    dataset = db.scalar(
        select(SimulationDataset)
        .where(SimulationDataset.status == "READY")
        .order_by(SimulationDataset.generated_at.desc())
        .limit(1)
    )
    if dataset is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SIMULATOR_UNAVAILABLE", "message": "Dataset no disponible"},
        )
    return dataset


def meta_for(db: Session, dataset: SimulationDataset | None = None) -> SyntheticMeta:
    dataset = dataset or current_dataset(db)
    return SyntheticMeta(
        simulationId=dataset.id,
        seed=dataset.seed,
        manifestVersion=dataset.manifest_version,
        generatedAt=dataset.generated_at,
        lastVerifiedAt=now_utc(),
    )


def dataset_out(db: Session, dataset: SimulationDataset | None = None) -> DatasetOut:
    dataset = dataset or current_dataset(db)
    return DatasetOut(
        id=dataset.id,
        seed=dataset.seed,
        manifest_version=dataset.manifest_version,
        generated_at=dataset.generated_at,
        student_count=dataset.student_count,
        section_count=dataset.section_count,
        enrollment_count=dataset.enrollment_count,
        status=dataset.status,
        meta=meta_for(db, dataset),
    )


def course_out(course: Course) -> CourseOut:
    return CourseOut(
        id=course.id,
        code=course.code,
        prefix=course.prefix,
        number=course.number,
        title=course.title,
        credits=course.credits,
        provenance=course.provenance,
        prerequisites=list(course.prerequisites or []),
        corequisites=list(course.corequisites or []),
    )


def section_out(section: Section) -> SectionOut:
    return SectionOut(
        id=section.id,
        term_id=section.term_id,
        course_id=section.course_id,
        section_number=section.section_number,
        nrc=section.nrc,
        component=section.component,
        component_index=section.component_index,
        gradable=section.gradable,
        own_credits=section.own_credits,
        room=section.room,
        physical_capacity=section.physical_capacity,
        operational_capacity=section.operational_capacity,
        enrolled=section.enrolled,
        available=section.available,
        waitlist=section.waitlist,
        link_group=section.link_group,
        required_link_group=section.required_link_group,
        starts_on=section.starts_on,
        ends_on=section.ends_on,
        course=course_out(section.course),
        meetings=[
            MeetingOut(
                day_of_week=item.day_of_week,
                starts_at=item.starts_at,
                ends_at=item.ends_at,
            )
            for item in section.meetings
        ],
    )


def list_terms(db: Session) -> list[TermOut]:
    dataset = current_dataset(db)
    return [
        TermOut(
            id=item.id,
            code=item.code,
            name=item.name,
            part_of_term=item.part_of_term,
            starts_on=item.starts_on,
            ends_on=item.ends_on,
            active=item.active,
        )
        for item in db.scalars(
            select(AcademicTerm)
            .where(AcademicTerm.simulation_dataset_id == dataset.id)
            .order_by(AcademicTerm.starts_on)
        )
    ]


def list_courses(db: Session, term_id: str) -> list[CourseOut]:
    _require_term(db, term_id)
    return [course_out(item) for item in db.scalars(select(Course).order_by(Course.code))]


def list_sections(
    db: Session,
    term_id: str,
    course_code: str | None = None,
) -> list[SectionOut]:
    _require_term(db, term_id)
    query = select(Section).where(Section.term_id == term_id)
    if course_code:
        query = query.where(Section.course_id == course_code)
    sections = db.scalars(
        query.order_by(Section.course_id, Section.component, Section.component_index)
    ).unique()
    return [section_out(item) for item in sections]


def get_section(db: Session, nrc: str) -> SectionOut:
    section = db.get(Section, nrc)
    if section is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "NRC_NOT_FOUND", "message": "NRC sintético inexistente"},
        )
    return section_out(section)


def _require_term(db: Session, term_id: str) -> AcademicTerm:
    term = db.get(AcademicTerm, term_id)
    if term is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "TERM_NOT_FOUND", "message": "Periodo inexistente"},
        )
    return term


def _require_dataset(db: Session, simulation_id: str) -> SimulationDataset:
    dataset = current_dataset(db)
    if dataset.id != simulation_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DATASET_MISMATCH",
                "message": "La operación pertenece a otro dataset",
            },
        )
    return dataset


def _student(db: Session, student_id: str) -> StudentRecord:
    student = db.get(StudentRecord, student_id)
    if student is None:
        raise HTTPException(
            status_code=404,
            detail={"code": "STUDENT_NOT_FOUND", "message": "Estudiante inexistente"},
        )
    return student


def restriction_out(item: Restriction) -> RestrictionOut:
    return RestrictionOut(
        id=item.id,
        code=item.code,
        description=item.description,
        course_code=item.course_code,
        active=item.active,
    )


def permit_out(item: Permit) -> PermitOut:
    return PermitOut(
        id=item.id,
        code=item.code,
        course_code=item.course_code,
        section_nrc=item.section_nrc,
        active=item.active,
    )


def academic_context(
    db: Session,
    *,
    student_id: str,
    term_id: str,
) -> AcademicContextOut:
    dataset = current_dataset(db)
    _require_term(db, term_id)
    student = _student(db, student_id)
    enrollments = list(
        db.scalars(
            select(Enrollment)
            .join(Section, Section.id == Enrollment.section_id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.active.is_(True),
                Section.term_id == term_id,
            )
            .order_by(Section.course_id, Section.component)
        ).unique()
    )
    restrictions = list(
        db.scalars(
            select(Restriction).where(
                Restriction.student_id == student_id,
                Restriction.active.is_(True),
            )
        )
    )
    permits = list(
        db.scalars(
            select(Permit).where(
                Permit.student_id == student_id,
                Permit.active.is_(True),
            )
        )
    )
    credits = sum(
        (item.section.own_credits for item in enrollments),
        Decimal("0"),
    )
    return AcademicContextOut(
        student=StudentOut(
            student_id=student.student_id,
            display_name=student.display_name,
            program=student.program,
            approved_credits=student.approved_credits,
        ),
        academic_summary=AcademicSummaryOut(
            enrolled_credits=credits,
            enrollment_count=len(enrollments),
        ),
        enrollments=[
            EnrollmentOut(
                id=item.id,
                status=item.status,
                active=item.active,
                origin=item.origin,
                demo_run_id=item.demo_run_id,
                created_at=item.created_at,
                section=section_out(item.section),
            )
            for item in enrollments
        ],
        restrictions=[restriction_out(item) for item in restrictions],
        permits=[permit_out(item) for item in permits],
        meta=meta_for(db, dataset),
    )


def _active_enrollments(db: Session, student_id: str, term_id: str) -> list[Enrollment]:
    return list(
        db.scalars(
            select(Enrollment)
            .join(Section, Section.id == Enrollment.section_id)
            .where(
                Enrollment.student_id == student_id,
                Enrollment.active.is_(True),
                Section.term_id == term_id,
            )
        ).unique()
    )


def eligibility(db: Session, data: EligibilityIn) -> EligibilityOut:
    dataset = _require_dataset(db, data.simulation_id)
    _require_term(db, data.term_id)
    _student(db, data.student_id)
    reasons: list[EligibilityReason] = []
    if len(data.nrcs) != len(set(data.nrcs)):
        reasons.append(
            EligibilityReason(
                code="DUPLICATE_NRC",
                message="La selección repite un NRC",
            )
        )
    found = list(
        db.scalars(select(Section).where(Section.id.in_(set(data.nrcs)))).unique()
    )
    found_by_id = {item.id: item for item in found}
    missing = [nrc for nrc in data.nrcs if nrc not in found_by_id]
    for nrc in missing:
        reasons.append(
            EligibilityReason(
                code="NRC_NOT_FOUND",
                message=f"No existe el NRC sintético {nrc}",
            )
        )
    sections = [found_by_id[nrc] for nrc in data.nrcs if nrc in found_by_id]
    for section in sections:
        if section.term_id != data.term_id:
            reasons.append(
                EligibilityReason(
                    code="TERM_MISMATCH",
                    message=f"{section.nrc} pertenece a otro periodo",
                )
            )
        if section.available <= 0:
            reasons.append(
                EligibilityReason(
                    code="NO_CAPACITY",
                    message=f"{section.nrc} no tiene cupos disponibles",
                )
            )

    selected_groups = {item.link_group for item in sections if item.link_group}
    for section in sections:
        if (
            section.required_link_group
            and section.required_link_group not in selected_groups
        ):
            reasons.append(
                EligibilityReason(
                    code="INCOMPLETE_LINKAGE",
                    message=(
                        f"{section.nrc} requiere el grupo "
                        f"{section.required_link_group}"
                    ),
                )
            )

    for index, first in enumerate(sections):
        for second in sections[index + 1 :]:
            if _overlap(first, second):
                reasons.append(
                    EligibilityReason(
                        code="SCHEDULE_CONFLICT",
                        message=f"{first.nrc} se cruza con {second.nrc}",
                    )
                )

    current = _active_enrollments(db, data.student_id, data.term_id)
    current_ids = {item.section_id for item in current}
    for section in sections:
        if section.id in current_ids:
            reasons.append(
                EligibilityReason(
                    code="ALREADY_ENROLLED",
                    message=f"El estudiante ya está inscrito en {section.nrc}",
                )
            )
            continue
        for existing in current:
            if (
                section.course_id == existing.section.course_id
                and section.component == existing.section.component
            ):
                reasons.append(
                    EligibilityReason(
                        code="ALREADY_ENROLLED_COMPONENT",
                        message=(
                            "El estudiante ya tiene el componente "
                            f"{section.component} de {section.course_id}"
                        ),
                    )
                )
            if _overlap(section, existing.section):
                reasons.append(
                    EligibilityReason(
                        code="SCHEDULE_CONFLICT",
                        message=(
                            f"{section.nrc} se cruza con la inscripción "
                            f"{existing.section.nrc}"
                        ),
                    )
                )

    restrictions = list(
        db.scalars(
            select(Restriction).where(
                Restriction.student_id == data.student_id,
                Restriction.active.is_(True),
            )
        )
    )
    permits = list(
        db.scalars(
            select(Permit).where(
                Permit.student_id == data.student_id,
                Permit.active.is_(True),
            )
        )
    )
    permitted_courses = {
        item.course_code for item in permits if item.course_code is not None
    }
    for restriction in restrictions:
        if restriction.course_code and restriction.course_code in {
            section.course_id for section in sections
        } and restriction.course_code not in permitted_courses:
            reasons.append(
                EligibilityReason(
                    code="ACADEMIC_RESTRICTION",
                    message=restriction.description,
                )
            )

    unique_reasons: list[EligibilityReason] = []
    seen: set[tuple[str, str]] = set()
    for reason in reasons:
        key = reason.code, reason.message
        if key not in seen:
            seen.add(key)
            unique_reasons.append(reason)
    return EligibilityOut(
        eligible=not any(item.severity == "ERROR" for item in unique_reasons),
        reasons=unique_reasons,
        sections=[section_out(item) for item in sections],
        restrictions=[restriction_out(item) for item in restrictions],
        permits=[permit_out(item) for item in permits],
        meta=meta_for(db, dataset),
    )


def _canonical_payload(data: RegistrationAttemptIn) -> str:
    payload = data.model_dump(mode="json")
    payload["nrcs"] = sorted(payload["nrcs"])
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def _attempt_out(
    db: Session,
    attempt: RegistrationAttempt,
) -> RegistrationAttemptOut:
    return RegistrationAttemptOut(
        id=attempt.id,
        idempotency_key=attempt.idempotency_key,
        student_id=attempt.student_id,
        term_id=attempt.term_id,
        nrcs=list(attempt.nrcs),
        demo_run_id=attempt.demo_run_id,
        status=attempt.status,
        result_code=attempt.result_code,
        reasons=[EligibilityReason.model_validate(item) for item in attempt.reasons],
        created_at=attempt.created_at,
        meta=meta_for(db),
    )


def register(
    db: Session,
    data: RegistrationAttemptIn,
    *,
    idempotency_key: str,
) -> RegistrationAttemptOut:
    canonical = _canonical_payload(data)
    payload_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    with generation_lock:
        existing = db.scalar(
            select(RegistrationAttempt).where(
                RegistrationAttempt.idempotency_key == idempotency_key
            )
        )
        if existing:
            if existing.payload_hash != payload_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "IDEMPOTENCY_CONFLICT",
                        "message": "La clave ya fue utilizada con otro payload",
                    },
                )
            return _attempt_out(db, existing)

        evaluation = eligibility(db, data)
        attempt = RegistrationAttempt(
            id=str(uuid.uuid5(ATTEMPT_NAMESPACE, idempotency_key)),
            simulation_dataset_id=data.simulation_id,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            student_id=data.student_id,
            term_id=data.term_id,
            nrcs=sorted(data.nrcs),
            demo_run_id=data.demo_run_id,
            status="REJECTED" if not evaluation.eligible else "SUCCEEDED",
            result_code="NOT_ELIGIBLE" if not evaluation.eligible else "ENROLLED",
            reasons=[item.model_dump() for item in evaluation.reasons],
            created_at=now_utc(),
        )
        db.add(attempt)
        if evaluation.eligible:
            for nrc in sorted(data.nrcs):
                db.add(
                    Enrollment(
                        simulation_dataset_id=data.simulation_id,
                        student_id=data.student_id,
                        section_id=nrc,
                        status="REGISTERED",
                        active=True,
                        origin="DEMO_RUN",
                        demo_run_id=data.demo_run_id,
                        created_at=attempt.created_at,
                    )
                )
            db.flush()
            recalculate_section_capacity(db, data.nrcs)
            dataset = current_dataset(db)
            dataset.enrollment_count = int(
                db.scalar(
                    select(func.count(Enrollment.id)).where(Enrollment.active.is_(True))
                )
                or 0
            )
        db.commit()
        db.refresh(attempt)
        return _attempt_out(db, attempt)


def get_attempt(db: Session, attempt_id: str) -> RegistrationAttemptOut:
    attempt = db.get(RegistrationAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Intento no encontrado")
    return _attempt_out(db, attempt)


def advance_scenario(
    db: Session,
    *,
    demo_run_id: str,
    data: ScenarioAdvanceIn,
    idempotency_key: str,
) -> ScenarioAdvanceOut:
    dataset = _require_dataset(db, data.simulation_id)
    _student(db, data.student_id)
    manifest = load_current_manifest()
    scenarios = manifest["scenarios"]
    managed_seat_specs = {
        spec["success_transition"]: spec
        for spec in (
            scenarios["single_full"],
            scenarios["conflict_and_clarification"],
        )
    }
    if data.transition not in {
        "OCCUPY_LINKED_LAST_SEAT",
        *managed_seat_specs,
    }:
        raise HTTPException(
            status_code=422,
            detail="Transición de escenario no soportada",
        )
    canonical_payload = json.dumps(
        {
            "demo_run_id": demo_run_id,
            **data.model_dump(mode="json"),
        },
        sort_keys=True,
        separators=(",", ":"),
    )
    payload_hash = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()
    with generation_lock:
        existing = db.scalar(
            select(ScenarioTransition).where(
                ScenarioTransition.idempotency_key == idempotency_key
            )
        )
        if existing:
            if existing.payload_hash != payload_hash:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "IDEMPOTENCY_CONFLICT",
                        "message": "La clave ya fue utilizada para otra transición",
                    },
                )
            return ScenarioAdvanceOut(
                demo_run_id=demo_run_id,
                transition=existing.transition,
                applied=False,
                result=existing.result,
                meta=meta_for(db, dataset),
            )
        existing_transition = db.scalar(
            select(ScenarioTransition).where(
                ScenarioTransition.demo_run_id == demo_run_id,
                ScenarioTransition.transition == data.transition,
            )
        )
        if existing_transition:
            return ScenarioAdvanceOut(
                demo_run_id=demo_run_id,
                transition=existing_transition.transition,
                applied=False,
                result=existing_transition.result,
                meta=meta_for(db, dataset),
            )
        if data.transition in managed_seat_specs:
            managed_spec = managed_seat_specs[data.transition]
            requested = managed_spec["requested"]
            if len(requested) != 1:
                raise HTTPException(
                    status_code=500,
                    detail="El escenario de cupo debe apuntar a una sola sección",
                )
            component, component_index = next(iter(requested.items()))
            section = db.scalar(
                select(Section).where(
                    Section.course_id == managed_spec["course_code"],
                    Section.component == component,
                    Section.component_index == component_index,
                )
            )
            if section is None:
                raise HTTPException(status_code=500, detail="Escenario incompleto")
            if (
                section.available != 0
                or section.operational_capacity >= section.physical_capacity
            ):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail={
                        "code": "SCENARIO_STATE_MISMATCH",
                        "message": (
                            "La sección solicitada no está llena o el cupo gestionado "
                            "ya fue habilitado"
                        ),
                    },
                )
            previous_capacity = section.operational_capacity
            section.operational_capacity += 1
            recalculate_section_capacity(db, [section.id])
            transition = ScenarioTransition(
                id=str(uuid.uuid5(TRANSITION_NAMESPACE, idempotency_key)),
                simulation_dataset_id=dataset.id,
                demo_run_id=demo_run_id,
                transition=data.transition,
                idempotency_key=idempotency_key,
                payload_hash=payload_hash,
                result={
                    "nrcs": [section.nrc],
                    "sectionId": section.id,
                    "previousOperationalCapacity": previous_capacity,
                    "operationalCapacity": section.operational_capacity,
                },
                created_at=now_utc(),
            )
            db.add(transition)
            db.commit()
            return ScenarioAdvanceOut(
                demo_run_id=demo_run_id,
                transition=data.transition,
                applied=True,
                result=transition.result,
                meta=meta_for(db, dataset),
            )

        spec = scenarios["linked_capacity_loss"]
        selection = spec["first_alternative"]
        sections = [
            db.scalar(
                select(Section).where(
                    Section.course_id == spec["course_code"],
                    Section.component == component,
                    Section.component_index == selection[component],
                )
            )
            for component in ("T", "J")
        ]
        if any(section is None for section in sections):
            raise HTTPException(status_code=500, detail="Escenario incompleto")
        concrete_sections: list[Section] = [item for item in sections if item]
        if any(item.available != 1 for item in concrete_sections):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "SCENARIO_STATE_MISMATCH",
                    "message": "La primera alternativa ya no tiene exactamente un cupo",
                },
            )
        candidates = list(
            db.scalars(
                select(StudentRecord)
                .where(StudentRecord.student_id.between("SYN-STU-0039", "SYN-STU-0260"))
                .order_by(StudentRecord.student_id)
            )
        )
        filler: StudentRecord | None = None
        for candidate in candidates:
            existing_enrollments = list(
                db.scalars(
                    select(Enrollment).where(
                        Enrollment.student_id == candidate.id,
                        Enrollment.active.is_(True),
                    )
                ).unique()
            )
            existing_sections = [item.section for item in existing_enrollments]
            existing_courses = {item.course_id for item in existing_sections}
            has_same_course = any(
                item.course_id in existing_courses for item in concrete_sections
            )
            has_schedule_conflict = any(
                _overlap(existing, target)
                for existing in existing_sections
                for target in concrete_sections
            )
            if not has_same_course and not has_schedule_conflict:
                filler = candidate
                break
        if filler is None:
            raise HTTPException(status_code=409, detail="No existe expediente de relleno")
        transition = ScenarioTransition(
            id=str(uuid.uuid5(TRANSITION_NAMESPACE, idempotency_key)),
            simulation_dataset_id=dataset.id,
            demo_run_id=demo_run_id,
            transition=data.transition,
            idempotency_key=idempotency_key,
            payload_hash=payload_hash,
            result={
                "occupiedBy": filler.student_id,
                "nrcs": [item.nrc for item in concrete_sections],
            },
            created_at=now_utc(),
        )
        db.add(transition)
        for section in concrete_sections:
            db.add(
                Enrollment(
                    simulation_dataset_id=dataset.id,
                    student_id=filler.id,
                    section_id=section.id,
                    status="REGISTERED",
                    active=True,
                    origin="DEMO_SCENARIO",
                    demo_run_id=demo_run_id,
                    created_at=transition.created_at,
                )
            )
        db.flush()
        recalculate_section_capacity(db, [item.id for item in concrete_sections])
        dataset.enrollment_count = int(
            db.scalar(select(func.count(Enrollment.id)).where(Enrollment.active.is_(True)))
            or 0
        )
        db.commit()
        return ScenarioAdvanceOut(
            demo_run_id=demo_run_id,
            transition=data.transition,
            applied=True,
            result=transition.result,
            meta=meta_for(db, dataset),
        )


def reset_runs(db: Session, run_ids: list[str]) -> tuple[int, list[SectionOut]]:
    with generation_lock:
        removed, affected_section_ids = reset_demo_runs(db, run_ids)
        dataset = current_dataset(db)
        dataset.enrollment_count = int(
            db.scalar(select(func.count(Enrollment.id)).where(Enrollment.active.is_(True)))
            or 0
        )
        affected_sections = [
            section_out(item)
            for item in db.scalars(
                select(Section)
                .where(Section.id.in_(affected_section_ids))
                .order_by(Section.nrc)
            ).unique()
        ] if affected_section_ids else []
        db.commit()
        return removed, affected_sections

