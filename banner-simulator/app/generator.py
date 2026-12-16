from __future__ import annotations

import random
from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from threading import Lock
from typing import Any, Iterable

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import Base, SessionLocal, engine
from app.manifest import load_manifest
from app.models import (
    AcademicTerm,
    Course,
    Enrollment,
    Permit,
    RegistrationAttempt,
    Restriction,
    ScenarioTransition,
    Section,
    SectionMeeting,
    SimulationDataset,
    StudentRecord,
)


generation_lock = Lock()
DAY_CODES = {"M": 1, "T": 2, "W": 3, "R": 4, "F": 5}


def utc(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def parsed_time(value: str) -> time:
    return time.fromisoformat(value)


def end_time(starts_at: time, minutes: int) -> time:
    value = datetime.combine(date(2000, 1, 1), starts_at) + timedelta(
        minutes=minutes
    )
    return value.time()


def section_key(course_code: str, component: str, index: int) -> tuple[str, str, int]:
    return course_code, component, index


def load_current_manifest() -> dict[str, Any]:
    return load_manifest(settings.manifest_path)


def ensure_dataset() -> None:
    manifest = load_current_manifest()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        current = db.get(SimulationDataset, manifest["simulation_id"])
        if (
            current is not None
            and current.seed == int(manifest["seed"])
            and current.manifest_version == manifest["manifest_version"]
            and current.status == "READY"
        ):
            return
    regenerate_dataset(manifest)


def regenerate_dataset(manifest: dict[str, Any] | None = None) -> SimulationDataset:
    manifest = manifest or load_current_manifest()
    with generation_lock:
        Base.metadata.drop_all(engine)
        Base.metadata.create_all(engine)
        with SessionLocal() as db:
            dataset = _generate(db, manifest)
            db.commit()
            db.refresh(dataset)
            return dataset


def _meeting_rows(
    *,
    dataset_id: str,
    section_id: str,
    pattern: str,
    starts_at: time,
    duration_minutes: int,
) -> list[SectionMeeting]:
    return [
        SectionMeeting(
            simulation_dataset_id=dataset_id,
            section_id=section_id,
            day_of_week=DAY_CODES[day],
            starts_at=starts_at,
            ends_at=end_time(starts_at, duration_minutes),
        )
        for day in pattern
    ]


def _assign_linkage(
    section: Section,
    linkage: dict[str, Any] | None,
) -> None:
    if linkage is None:
        return
    if linkage["kind"] == "GROUP":
        if section.component == "T":
            section.link_group = linkage["theory_group"]
            section.required_link_group = linkage["related_group"]
        else:
            section.link_group = linkage["related_group"]
            section.required_link_group = linkage["theory_group"]
        return

    pair = linkage["pairs"][section.component_index - 1]
    if section.component == "T":
        section.link_group = pair["theory_group"]
        section.required_link_group = pair["related_group"]
    else:
        section.link_group = pair["related_group"]
        section.required_link_group = pair["theory_group"]


def _set_schedule(
    section: Section,
    *,
    dataset_id: str,
    pattern: str,
    starts_at: str,
    minutes: int,
) -> None:
    section.meetings = _meeting_rows(
        dataset_id=dataset_id,
        section_id=section.id,
        pattern=pattern,
        starts_at=parsed_time(starts_at),
        duration_minutes=minutes,
    )


def _overlap(left: Section, right: Section) -> bool:
    for first in left.meetings:
        for second in right.meetings:
            if first.day_of_week != second.day_of_week:
                continue
            if first.starts_at < second.ends_at and second.starts_at < first.ends_at:
                return True
    return False


def _generate(db: Session, manifest: dict[str, Any]) -> SimulationDataset:
    dataset_id = manifest["simulation_id"]
    generated_at = utc(manifest["generated_at"])
    rng = random.Random(int(manifest["seed"]))
    population = manifest["population"]
    term_spec = manifest["term"]

    dataset = SimulationDataset(
        id=dataset_id,
        seed=int(manifest["seed"]),
        manifest_version=manifest["manifest_version"],
        generated_at=generated_at,
        student_count=int(population["student_count"]),
        section_count=70,
        enrollment_count=0,
        status="GENERATING",
    )
    db.add(dataset)
    # The generated rows use explicit foreign-key identifiers instead of
    # assigning ORM parent relationships.  Flush each root before its
    # dependants so SQLite can enforce foreign keys deterministically.
    db.flush()

    term = AcademicTerm(
        id=term_spec["id"],
        simulation_dataset_id=dataset_id,
        code=term_spec["code"],
        name=term_spec["name"],
        part_of_term=term_spec["part_of_term"],
        starts_on=date.fromisoformat(term_spec["starts_on"]),
        ends_on=date.fromisoformat(term_spec["ends_on"]),
        active=True,
    )
    db.add(term)
    db.flush()

    capacities: list[int] = []
    for value, count in manifest["capacity_distribution"].items():
        capacities.extend([int(value)] * int(count))
    rng.shuffle(capacities)

    schedule = manifest["schedule"]
    patterns = list(schedule["day_patterns"])
    starts_at_values = list(schedule["starts_at"])
    rooms = list(schedule["rooms"])
    linkage_specs = {
        item["course_code"]: item for item in manifest["linkages"]
    }

    sections: list[Section] = []
    sections_by_key: dict[tuple[str, str, int], Section] = {}
    nrc_counter = 12001
    capacity_index = 0
    for course_spec in manifest["courses"]:
        course_code = course_spec["code"]
        prefix, number = course_code.split("-", 1)
        course = Course(
            id=course_code,
            simulation_dataset_id=dataset_id,
            code=course_code,
            prefix=prefix,
            number=number,
            title=course_spec["title"],
            credits=Decimal(str(course_spec["credits"])),
            provenance=course_spec["provenance"],
            prerequisites=list(course_spec.get("prerequisites", [])),
            corequisites=list(course_spec.get("corequisites", [])),
        )
        db.add(course)
        db.flush()
        for component in ("T", "J", "L"):
            for component_index in range(1, int(course_spec.get(component, 0)) + 1):
                nrc = f"SYN-{nrc_counter}"
                nrc_counter += 1
                capacity = capacities[capacity_index]
                capacity_index += 1
                minutes = (
                    int(schedule["laboratory_minutes"])
                    if component == "L"
                    else int(schedule["theory_and_exercise_minutes"])
                )
                section = Section(
                    id=nrc,
                    simulation_dataset_id=dataset_id,
                    term_id=term.id,
                    course_id=course_code,
                    section_number=f"S{component}{component_index:02d}",
                    nrc=nrc,
                    component=component,
                    component_index=component_index,
                    gradable=component == "T",
                    own_credits=(
                        Decimal(str(course_spec["credits"]))
                        if component == "T"
                        else Decimal("0")
                    ),
                    room=rng.choice(rooms),
                    physical_capacity=capacity,
                    operational_capacity=capacity,
                    enrolled=0,
                    available=capacity,
                    waitlist=0,
                    starts_on=term.starts_on,
                    ends_on=term.ends_on,
                )
                _assign_linkage(section, linkage_specs.get(course_code))
                _set_schedule(
                    section,
                    dataset_id=dataset_id,
                    pattern=rng.choice(patterns),
                    starts_at=rng.choice(starts_at_values),
                    minutes=minutes,
                )
                db.add(section)
                sections.append(section)
                sections_by_key[section_key(course_code, component, component_index)] = section

    # Persist the randomly generated baseline first.  Scenario schedules then
    # replace a small controlled subset; flushing here lets delete-orphan
    # remove the old meeting rows before their deterministic replacements are
    # inserted.
    db.flush()
    scenario_sections = _configure_scenarios(
        db,
        manifest,
        dataset_id,
        sections_by_key,
    )
    db.flush()

    students: list[StudentRecord] = []
    for index in range(1, int(population["student_count"]) + 1):
        student_id = f"SYN-STU-{index:04d}"
        student = StudentRecord(
            id=student_id,
            simulation_dataset_id=dataset_id,
            student_id=student_id,
            display_name=f"Estudiante Sintético {index:04d}",
            program=(
                "Ingeniería en Ciencias de la Computación"
                if index % 2
                else "Ingeniería en Matemáticas Aplicadas y Computación"
            ),
            approved_credits=Decimal(str(12 + ((index * 7) % 108))),
        )
        db.add(student)
        students.append(student)
    db.flush()

    enrollment_state = _EnrollmentState(
        db=db,
        dataset_id=dataset_id,
        generated_at=generated_at,
        sections=sections,
    )
    active_students = [student.id for student in students[:260]]
    filler_students = [student.id for student in students[38:260]]

    enrollment_state.fill_group(
        [scenario_sections["single_full"]], 20, filler_students
    )
    enrollment_state.fill_group(
        scenario_sections["linked_requested"], 20, filler_students
    )
    enrollment_state.fill_group(
        scenario_sections["linked_first_alternative"], 19, filler_students
    )
    enrollment_state.fill_group(
        scenario_sections["linked_second_alternative"], 18, filler_students
    )
    enrollment_state.fill_group(
        [scenario_sections["conflict_requested"]], 20, filler_students
    )
    enrollment_state.fill_group(
        [scenario_sections["conflict_alternative"]], 10, filler_students
    )
    profile_schedules = manifest["interactive_base_schedules"]
    interactive_student_ids = set(profile_schedules)
    for student_id in sorted(interactive_student_ids):
        if not enrollment_state.add(
            student_id,
            scenario_sections["conflict_anchor"],
        ):
            raise RuntimeError("No se pudo crear el horario base interactivo")
        for selection in profile_schedules[student_id]:
            section = sections_by_key.get(
                section_key(
                    selection["course_code"],
                    selection["component"],
                    int(selection["index"]),
                )
            )
            if section is None or not enrollment_state.add(student_id, section):
                raise RuntimeError(
                    f"No se pudo completar el horario base de {student_id}"
                )

    uncontrolled = [
        section
        for section in sections
        if section.id not in scenario_sections["controlled_ids"]
        and section.link_group is None
    ]
    for student_id in active_students:
        if enrollment_state.by_student[student_id]:
            continue
        if not enrollment_state.add_first_available(student_id, uncontrolled, rng):
            raise RuntimeError(f"No se pudo inscribir al expediente {student_id}")

    for student_id in active_students:
        if student_id in interactive_student_ids:
            continue
        for _ in range(2):
            enrollment_state.add_first_available(
                student_id,
                uncontrolled,
                rng,
            )

    _seed_restrictions_and_permits(
        db,
        dataset_id=dataset_id,
        active_students=active_students,
    )
    enrollment_state.recalculate()
    db.flush()

    enrolled_students = db.scalar(
        select(func.count(func.distinct(Enrollment.student_id))).where(
            Enrollment.active.is_(True)
        )
    )
    enrollment_count = db.scalar(
        select(func.count(Enrollment.id)).where(Enrollment.active.is_(True))
    )
    if enrolled_students != 260:
        raise RuntimeError(
            f"Se esperaban 260 expedientes con inscripciones; se obtuvo {enrolled_students}"
        )
    if any(
        enrollment_state.by_student[student.id]
        for student in students[260:]
    ):
        raise RuntimeError("Los 40 expedientes vacíos recibieron inscripciones")

    dataset.enrollment_count = int(enrollment_count or 0)
    dataset.status = "READY"
    _validate_generated_dataset(db, dataset_id)
    return dataset


def _configure_scenarios(
    db: Session,
    manifest: dict[str, Any],
    dataset_id: str,
    sections: dict[tuple[str, str, int], Section],
) -> dict[str, Any]:
    scenarios = manifest["scenarios"]

    single_spec = scenarios["single_full"]
    single = sections[
        section_key(single_spec["course_code"], "T", single_spec["requested"]["T"])
    ]

    linked_spec = scenarios["linked_capacity_loss"]
    linked_sets: dict[str, list[Section]] = {}
    for name in ("requested", "first_alternative", "second_alternative"):
        selection = linked_spec[name]
        linked_sets[name] = [
            sections[section_key(linked_spec["course_code"], component, selection[component])]
            for component in ("T", "J")
        ]

    conflict_spec = scenarios["conflict_and_clarification"]
    conflict_requested = sections[
        section_key(
            conflict_spec["course_code"],
            "T",
            conflict_spec["requested"]["T"],
        )
    ]
    conflict_alternative = sections[
        section_key(
            conflict_spec["course_code"],
            "T",
            conflict_spec["conflicting_alternative"]["T"],
        )
    ]
    anchor_spec = conflict_spec["conflict_anchor"]
    conflict_anchor = sections[
        section_key(anchor_spec["course_code"], "T", anchor_spec["T"])
    ]

    controlled = {
        single,
        conflict_requested,
        conflict_alternative,
        conflict_anchor,
        *linked_sets["requested"],
        *linked_sets["first_alternative"],
        *linked_sets["second_alternative"],
    }
    capacity_donors = iter(
        sorted(
            (
                section
                for section in sections.values()
                if section not in controlled and section.operational_capacity == 20
            ),
            key=lambda item: item.id,
        )
    )
    for section in sorted(controlled, key=lambda item: item.id):
        if section.operational_capacity != 20:
            donor = next(capacity_donors, None)
            if donor is None:
                raise RuntimeError(
                    "La distribución no contiene suficientes cupos 20 para los escenarios"
                )
            original_capacity = section.operational_capacity
            donor.physical_capacity = original_capacity
            donor.operational_capacity = original_capacity
            donor.available = original_capacity
        section.physical_capacity = 20
        section.operational_capacity = 20
        section.available = 20
        section.room = "SIM-A101"
        section.meetings.clear()
    single.physical_capacity = single.operational_capacity + 1
    conflict_requested.physical_capacity = (
        conflict_requested.operational_capacity + 1
    )
    db.flush()

    _set_schedule(
        single,
        dataset_id=dataset_id,
        pattern="F",
        starts_at="08:00",
        minutes=170,
    )
    linked_slots = {
        "requested": ("M", "08:00", "W", "08:00"),
        "first_alternative": ("M", "10:00", "W", "10:00"),
        "second_alternative": ("M", "12:00", "W", "12:00"),
    }
    for name, (t_day, t_start, j_day, j_start) in linked_slots.items():
        theory, exercise = linked_sets[name]
        _set_schedule(
            theory,
            dataset_id=dataset_id,
            pattern=t_day,
            starts_at=t_start,
            minutes=85,
        )
        _set_schedule(
            exercise,
            dataset_id=dataset_id,
            pattern=j_day,
            starts_at=j_start,
            minutes=85,
        )
    _set_schedule(
        conflict_requested,
        dataset_id=dataset_id,
        pattern="TR",
        starts_at="08:00",
        minutes=85,
    )
    _set_schedule(
        conflict_alternative,
        dataset_id=dataset_id,
        pattern="TR",
        starts_at="10:00",
        minutes=85,
    )
    _set_schedule(
        conflict_anchor,
        dataset_id=dataset_id,
        pattern="TR",
        starts_at="10:00",
        minutes=85,
    )

    return {
        "single_full": single,
        "linked_requested": linked_sets["requested"],
        "linked_first_alternative": linked_sets["first_alternative"],
        "linked_second_alternative": linked_sets["second_alternative"],
        "conflict_requested": conflict_requested,
        "conflict_alternative": conflict_alternative,
        "conflict_anchor": conflict_anchor,
        "controlled_ids": {section.id for section in controlled},
    }


class _EnrollmentState:
    def __init__(
        self,
        *,
        db: Session,
        dataset_id: str,
        generated_at: datetime,
        sections: Iterable[Section],
    ) -> None:
        self.db = db
        self.dataset_id = dataset_id
        self.generated_at = generated_at
        self.sections = {section.id: section for section in sections}
        self.by_student: dict[str, list[Section]] = defaultdict(list)
        self.counts: Counter[str] = Counter()
        self.sequence = 0

    def can_add(self, student_id: str, section: Section) -> bool:
        if self.counts[section.id] >= section.operational_capacity:
            return False
        current = self.by_student[student_id]
        if any(item.id == section.id for item in current):
            return False
        if any(
            item.course_id == section.course_id
            and item.component == section.component
            for item in current
        ):
            return False
        return not any(_overlap(item, section) for item in current)

    def add(self, student_id: str, section: Section) -> bool:
        if not self.can_add(student_id, section):
            return False
        self.sequence += 1
        self.db.add(
            Enrollment(
                simulation_dataset_id=self.dataset_id,
                student_id=student_id,
                section_id=section.id,
                status="REGISTERED",
                active=True,
                origin="BASE",
                demo_run_id=None,
                created_at=self.generated_at + timedelta(seconds=self.sequence),
            )
        )
        self.by_student[student_id].append(section)
        self.counts[section.id] += 1
        return True

    def fill_group(
        self,
        sections: list[Section],
        target: int,
        students: list[str],
    ) -> None:
        enrolled = 0
        for student_id in students:
            if all(self.can_add(student_id, section) for section in sections):
                for section in sections:
                    if not self.add(student_id, section):
                        raise RuntimeError("La inscripción ligada dejó de ser válida")
                enrolled += 1
                if enrolled == target:
                    return
        raise RuntimeError(
            f"No se pudo llenar el grupo {[item.id for item in sections]} a {target}"
        )

    def add_first_available(
        self,
        student_id: str,
        sections: list[Section],
        rng: random.Random,
    ) -> bool:
        candidates = list(sections)
        rng.shuffle(candidates)
        for section in candidates:
            if self.add(student_id, section):
                return True
        return False

    def recalculate(self) -> None:
        for section in self.sections.values():
            section.enrolled = self.counts[section.id]
            section.available = section.operational_capacity - section.enrolled
            if section.available < 0:
                raise RuntimeError(f"La sección {section.nrc} excede su cupo")


def _seed_restrictions_and_permits(
    db: Session,
    *,
    dataset_id: str,
    active_students: list[str],
) -> None:
    for index, student_id in enumerate(active_students, start=1):
        if index % 19 == 0:
            db.add(
                Restriction(
                    simulation_dataset_id=dataset_id,
                    student_id=student_id,
                    code=f"SYN-RESTR-{index:04d}",
                    description="Restricción académica sintética de demostración",
                    course_code=None,
                    active=True,
                    origin="BASE",
                )
            )
        if index % 23 == 0 or 17 <= index <= 20:
            db.add(
                Permit(
                    simulation_dataset_id=dataset_id,
                    student_id=student_id,
                    code=f"SYN-PERMIT-{index:04d}",
                    course_code=None,
                    section_nrc=None,
                    active=True,
                    origin="BASE",
                )
            )
    # Evidencia explícita de que un permiso no equivale a una inscripción:
    # este expediente pertenece a los 40 que no tienen matrículas base.
    db.add(
        Permit(
            simulation_dataset_id=dataset_id,
            student_id="SYN-STU-0261",
            code="SYN-PERMIT-NOT-ENROLLED",
            course_code="CMP-1002",
            section_nrc=None,
            active=True,
            origin="BASE",
        )
    )


def _validate_generated_dataset(db: Session, dataset_id: str) -> None:
    sections = list(
        db.scalars(
            select(Section).where(Section.simulation_dataset_id == dataset_id)
        ).unique()
    )
    components = Counter(section.component for section in sections)
    if components != {"T": 54, "J": 14, "L": 2}:
        raise RuntimeError(f"Componentes generados inválidos: {components}")
    if any(not section.nrc.startswith("SYN-") for section in sections):
        raise RuntimeError("Se generó un NRC no sintético")
    if any(
        section.component in {"J", "L"}
        and (not section.link_group or not section.required_link_group)
        for section in sections
    ):
        raise RuntimeError("Se generó un componente ligado huérfano")
    groups_by_course: dict[str, set[str]] = defaultdict(set)
    for section in sections:
        if section.link_group:
            groups_by_course[section.course_id].add(section.link_group)
    for section in sections:
        if (
            section.required_link_group
            and section.required_link_group not in groups_by_course[section.course_id]
        ):
            raise RuntimeError("Una ligadura apunta fuera de su curso")
        if section.link_group and section.required_link_group:
            reciprocal = any(
                candidate.id != section.id
                and candidate.course_id == section.course_id
                and candidate.link_group == section.required_link_group
                and candidate.required_link_group == section.link_group
                for candidate in sections
            )
            if not reciprocal:
                raise RuntimeError("Una ligadura generada no es recíproca")
    linked_courses = {
        section.course_id for section in sections if section.link_group is not None
    }
    if linked_courses != {"CMP-1002", "CMP-1101", "CMP-4005"}:
        raise RuntimeError("Se generaron ligaduras en cursos no autorizados")

    enrollments_by_student: dict[str, list[Section]] = defaultdict(list)
    base_enrollments = db.scalars(
        select(Enrollment).where(
            Enrollment.simulation_dataset_id == dataset_id,
            Enrollment.origin == "BASE",
            Enrollment.active.is_(True),
        )
    ).unique()
    for enrollment in base_enrollments:
        enrollments_by_student[enrollment.student_id].append(enrollment.section)
    for student_id, enrolled_sections in enrollments_by_student.items():
        selected_groups = {
            section.link_group
            for section in enrolled_sections
            if section.link_group is not None
        }
        for section in enrolled_sections:
            if (
                section.required_link_group is not None
                and section.required_link_group not in selected_groups
            ):
                raise RuntimeError(
                    "La inscripción base de "
                    f"{student_id} dejó huérfano el componente {section.nrc}"
                )

    manifest = load_current_manifest()
    sections_by_key = {
        section_key(
            section.course_id,
            section.component,
            section.component_index,
        ): section
        for section in sections
    }
    scenarios = manifest["scenarios"]
    single = scenarios["single_full"]
    single_section = sections_by_key[
        section_key(single["course_code"], "T", single["requested"]["T"])
    ]
    linked = scenarios["linked_capacity_loss"]
    linked_sections = [
        sections_by_key[
            section_key(
                linked["course_code"],
                component,
                linked[selection_name][component],
            )
        ]
        for selection_name in (
            "requested",
            "first_alternative",
            "second_alternative",
        )
        for component in ("T", "J")
    ]
    conflict = scenarios["conflict_and_clarification"]
    conflict_requested = sections_by_key[
        section_key(
            conflict["course_code"],
            "T",
            conflict["requested"]["T"],
        )
    ]
    conflict_alternative = sections_by_key[
        section_key(
            conflict["course_code"],
            "T",
            conflict["conflicting_alternative"]["T"],
        )
    ]
    anchor_spec = conflict["conflict_anchor"]
    conflict_anchor = sections_by_key[
        section_key(
            anchor_spec["course_code"],
            "T",
            anchor_spec["T"],
        )
    ]
    scenario_paths = {
        "caso 1 solicitado": (1, [single_section]),
        "caso 2 solicitado": (
            2,
            [
                sections_by_key[
                    section_key(
                        linked["course_code"],
                        component,
                        linked["requested"][component],
                    )
                ]
                for component in ("T", "J")
            ],
        ),
        "caso 2 primera alternativa": (
            2,
            [
                sections_by_key[
                    section_key(
                        linked["course_code"],
                        component,
                        linked["first_alternative"][component],
                    )
                ]
                for component in ("T", "J")
            ],
        ),
        "caso 2 segunda alternativa": (
            2,
            [
                sections_by_key[
                    section_key(
                        linked["course_code"],
                        component,
                        linked["second_alternative"][component],
                    )
                ]
                for component in ("T", "J")
            ],
        ),
        "caso 3 solicitado": (3, [conflict_requested]),
        "caso 3 alternativa": (3, [conflict_alternative]),
    }
    path_items = list(scenario_paths.items())
    for index, (left_name, (left_case, left_sections)) in enumerate(path_items):
        if any(
            _overlap(left, right)
            for left_index, left in enumerate(left_sections)
            for right in left_sections[left_index + 1 :]
        ):
            raise RuntimeError(f"{left_name} contiene componentes que se cruzan")
        for right_name, (right_case, right_sections) in path_items[index + 1 :]:
            if left_case == right_case:
                continue
            if any(
                _overlap(left, right)
                for left in left_sections
                for right in right_sections
            ):
                raise RuntimeError(
                    f"Los escenarios no están aislados: {left_name} se cruza con "
                    f"{right_name}"
                )
    clean_scenario_sections = [
        single_section,
        *linked_sections,
        conflict_requested,
    ]
    for student_id, selections in manifest["interactive_base_schedules"].items():
        expected_ids = {
            conflict_anchor.id,
            *(
                sections_by_key[
                    section_key(
                        selection["course_code"],
                        selection["component"],
                        int(selection["index"]),
                    )
                ].id
                for selection in selections
            ),
        }
        base_sections = enrollments_by_student[student_id]
        if {section.id for section in base_sections} != expected_ids:
            raise RuntimeError(
                f"El horario base interactivo de {student_id} cambió"
            )
        if any(
            _overlap(base, target)
            for base in base_sections
            for target in clean_scenario_sections
        ):
            raise RuntimeError(
                f"El horario base de {student_id} bloquea un escenario limpio"
            )
        conflicting_base_ids = {
            base.id
            for base in base_sections
            if _overlap(base, conflict_alternative)
        }
        if conflicting_base_ids != {conflict_anchor.id}:
            raise RuntimeError(
                f"El cruce controlado de {student_id} no coincide con el ancla"
            )

    expected_capacities = Counter(
        {
            int(capacity): int(count)
            for capacity, count in manifest["capacity_distribution"].items()
        }
    )
    actual_capacities = Counter(
        section.operational_capacity for section in sections
    )
    if actual_capacities != expected_capacities:
        raise RuntimeError(
            f"Distribución de capacidades inválida: {actual_capacities}"
        )


def recalculate_section_capacity(db: Session, section_ids: Iterable[str] | None = None) -> None:
    query = select(Section)
    if section_ids is not None:
        ids = list(section_ids)
        if not ids:
            return
        query = query.where(Section.id.in_(ids))
    for section in db.scalars(query):
        enrolled = db.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.section_id == section.id,
                Enrollment.active.is_(True),
            )
        ) or 0
        section.enrolled = int(enrolled)
        section.available = section.operational_capacity - section.enrolled
        if section.available < 0:
            raise RuntimeError(f"La sección {section.nrc} excedió su cupo")


def reset_demo_runs(db: Session, run_ids: list[str]) -> tuple[int, list[str]]:
    if not run_ids:
        return 0, []
    section_ids = list(
        db.scalars(
            select(Enrollment.section_id).where(
                Enrollment.demo_run_id.in_(run_ids)
            )
        )
    )
    transitions = list(
        db.scalars(
            select(ScenarioTransition).where(
                ScenarioTransition.demo_run_id.in_(run_ids)
            )
        )
    )
    for transition in transitions:
        result = transition.result or {}
        section_id = result.get("sectionId")
        previous_capacity = result.get("previousOperationalCapacity")
        if section_id is None or previous_capacity is None:
            continue
        section = db.get(Section, section_id)
        if section is not None:
            section.operational_capacity = int(previous_capacity)
            section_ids.append(section.id)
    removed = db.execute(
        delete(Enrollment).where(Enrollment.demo_run_id.in_(run_ids))
    ).rowcount or 0
    db.execute(delete(Restriction).where(Restriction.demo_run_id.in_(run_ids)))
    db.execute(delete(Permit).where(Permit.demo_run_id.in_(run_ids)))
    db.execute(
        delete(RegistrationAttempt).where(
            RegistrationAttempt.demo_run_id.in_(run_ids)
        )
    )
    db.execute(
        delete(ScenarioTransition).where(
            ScenarioTransition.demo_run_id.in_(run_ids)
        )
    )
    affected_section_ids = sorted(set(section_ids))
    recalculate_section_capacity(db, affected_section_ids)
    return int(removed), affected_section_ids

