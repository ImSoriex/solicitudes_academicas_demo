from collections import Counter
from copy import deepcopy
from datetime import time

import pytest
from sqlalchemy import func, select

from app.generator import (
    _overlap,
    _validate_generated_dataset,
    load_current_manifest,
    regenerate_dataset,
)
from app.manifest import ManifestError, validate_manifest
from app.models import (
    Course,
    Enrollment,
    Permit,
    Section,
    SimulationDataset,
    StudentRecord,
)


def test_manifest_has_exact_closed_structure(db) -> None:
    sections = list(db.scalars(select(Section)).unique())
    assert db.scalar(select(func.count(Course.id))) == 31
    assert len(sections) == 70
    assert Counter(item.component for item in sections) == {
        "T": 54,
        "J": 14,
        "L": 2,
    }
    assert {
        item.course_id for item in sections if item.component == "J"
    } == {"CMP-1002", "CMP-1101"}
    assert {
        item.course_id for item in sections if item.component == "L"
    } == {"CMP-4005"}
    assert all(
        item.component == "T"
        for item in sections
        if item.course_id.startswith("MAC-")
    )
    manifest = load_current_manifest()
    expected = {
        course["code"]: {
            component: int(course.get(component, 0))
            for component in ("T", "J", "L")
        }
        for course in manifest["courses"]
    }
    actual = {
        code: {
            component: sum(
                item.course_id == code and item.component == component
                for item in sections
            )
            for component in ("T", "J", "L")
        }
        for code in expected
    }
    assert actual == expected


def test_capacity_distribution_is_preserved_after_scenario_setup(db) -> None:
    manifest = load_current_manifest()
    expected = Counter(
        {
            int(capacity): int(count)
            for capacity, count in manifest["capacity_distribution"].items()
        }
    )
    assert Counter(
        db.scalars(select(Section.operational_capacity)).all()
    ) == expected


def test_linkages_are_synthetic_reciprocal_and_not_orphaned(db) -> None:
    sections = list(db.scalars(select(Section)).unique())
    groups_by_course = {}
    for section in sections:
        groups_by_course.setdefault(section.course_id, set())
        if section.link_group:
            groups_by_course[section.course_id].add(section.link_group)
            assert section.link_group.startswith("SYN-GRP-")
            assert section.required_link_group.startswith("SYN-GRP-")
    for section in sections:
        if section.required_link_group:
            assert section.required_link_group in groups_by_course[section.course_id]
    cmp_4005 = [item for item in sections if item.course_id == "CMP-4005"]
    assert len({item.link_group for item in cmp_4005}) == 4
    assert len(
        {
            tuple(sorted((item.link_group, item.required_link_group)))
            for item in cmp_4005
        }
    ) == 2


def test_base_enrollments_never_leave_a_linked_component_orphaned(db) -> None:
    enrollments = list(
        db.scalars(
            select(Enrollment).where(
                Enrollment.origin == "BASE",
                Enrollment.active.is_(True),
            )
        ).unique()
    )
    sections_by_student: dict[str, list[Section]] = {}
    for enrollment in enrollments:
        sections_by_student.setdefault(enrollment.student_id, []).append(
            enrollment.section
        )

    for sections in sections_by_student.values():
        selected_groups = {
            section.link_group for section in sections if section.link_group
        }
        assert all(
            not section.required_link_group
            or section.required_link_group in selected_groups
            for section in sections
        )


def test_population_and_occupancy_are_coherent(db) -> None:
    assert db.scalar(select(func.count(StudentRecord.id))) == 300
    assert db.scalar(
        select(func.count(func.distinct(Enrollment.student_id))).where(
            Enrollment.active.is_(True)
        )
    ) == 260
    assert db.scalar(
        select(func.count(StudentRecord.id)).where(
            ~StudentRecord.id.in_(select(Enrollment.student_id))
        )
    ) == 40
    for section in db.scalars(select(Section)):
        enrolled = db.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.section_id == section.id,
                Enrollment.active.is_(True),
            )
        )
        assert section.enrolled == enrolled
        assert section.available == section.operational_capacity - enrolled
        assert section.available >= 0


def test_interactive_students_have_distinct_base_schedules(db) -> None:
    student_ids = [f"SYN-STU-{index:04d}" for index in range(31, 39)]
    enrollments = list(
        db.scalars(
            select(Enrollment).where(
                Enrollment.student_id.in_(student_ids),
                Enrollment.origin == "BASE",
                Enrollment.active.is_(True),
            )
        ).unique()
    )
    sections_by_student: dict[str, list[Section]] = {
        student_id: [] for student_id in student_ids
    }
    for enrollment in enrollments:
        sections_by_student[enrollment.student_id].append(enrollment.section)

    anchor = db.scalar(
        select(Section).where(
            Section.course_id == "CMP-3005",
            Section.component == "T",
            Section.component_index == 1,
        )
    )
    manifest = load_current_manifest()
    sections_by_key = {
        (section.course_id, section.component, section.component_index): section
        for section in db.scalars(select(Section)).unique()
    }
    linked = manifest["scenarios"]["linked_capacity_loss"]
    conflict = manifest["scenarios"]["conflict_and_clarification"]
    clean_targets = [
        sections_by_key[("MAC-1001", "T", 1)],
        *(
            sections_by_key[
                (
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
        ),
        sections_by_key[
            (conflict["course_code"], "T", conflict["requested"]["T"])
        ],
    ]
    conflict_alternative = sections_by_key[
        (
            conflict["course_code"],
            "T",
            conflict["conflicting_alternative"]["T"],
        )
    ]
    signatures = {
        tuple(sorted(section.id for section in base_sections))
        for base_sections in sections_by_student.values()
    }

    assert anchor is not None
    assert all(
        len(base_sections) == 3
        for base_sections in sections_by_student.values()
    )
    assert all(
        anchor in base_sections
        for base_sections in sections_by_student.values()
    )
    assert len(signatures) == 8
    for base_sections in sections_by_student.values():
        assert not any(
            _overlap(base, target)
            for base in base_sections
            for target in clean_targets
        )
        assert {
            base.id
            for base in base_sections
            if _overlap(base, conflict_alternative)
        } == {anchor.id}


def test_demo_cases_are_isolated_from_each_other(db) -> None:
    manifest = load_current_manifest()
    sections_by_key = {
        (section.course_id, section.component, section.component_index): section
        for section in db.scalars(select(Section)).unique()
    }
    single = manifest["scenarios"]["single_full"]
    linked = manifest["scenarios"]["linked_capacity_loss"]
    conflict = manifest["scenarios"]["conflict_and_clarification"]
    case_paths = {
        1: [
            [
                sections_by_key[
                    (single["course_code"], "T", single["requested"]["T"])
                ]
            ]
        ],
        2: [
            [
                sections_by_key[
                    (
                        linked["course_code"],
                        component,
                        linked[selection_name][component],
                    )
                ]
                for component in ("T", "J")
            ]
            for selection_name in (
                "requested",
                "first_alternative",
                "second_alternative",
            )
        ],
        3: [
            [
                sections_by_key[
                    (
                        conflict["course_code"],
                        "T",
                        conflict[selection_name]["T"],
                    )
                ]
            ]
            for selection_name in ("requested", "conflicting_alternative")
        ],
    }

    for paths in case_paths.values():
        assert all(
            not any(
                _overlap(left, right)
                for index, left in enumerate(path)
                for right in path[index + 1 :]
            )
            for path in paths
        )
    case_ids = sorted(case_paths)
    assert not any(
        _overlap(left, right)
        for left_case_index, left_case in enumerate(case_ids)
        for right_case in case_ids[left_case_index + 1 :]
        for left_path in case_paths[left_case]
        for right_path in case_paths[right_case]
        for left in left_path
        for right in right_path
    )

    case_one = case_paths[1][0][0]
    assert [
        (meeting.day_of_week, meeting.starts_at, meeting.ends_at)
        for meeting in case_one.meetings
    ] == [(5, time(8, 0), time(10, 50))]


def test_permit_does_not_imply_enrollment(db) -> None:
    permit = db.scalar(
        select(Permit).where(Permit.student_id == "SYN-STU-0261")
    )
    enrollment_count = db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.student_id == "SYN-STU-0261",
            Enrollment.active.is_(True),
        )
    )

    assert permit is not None
    assert permit.active is True
    assert enrollment_count == 0


def _fingerprint(db) -> tuple:
    dataset = db.scalar(select(SimulationDataset))
    sections = tuple(
        (
            item.id,
            item.course_id,
            item.component,
            item.room,
            item.operational_capacity,
            item.enrolled,
            item.link_group,
            item.required_link_group,
            tuple(
                (meeting.day_of_week, meeting.starts_at, meeting.ends_at)
                for meeting in item.meetings
            ),
        )
        for item in db.scalars(
            select(Section).order_by(Section.id)
        ).unique()
    )
    enrollments = tuple(
        db.execute(
            select(Enrollment.student_id, Enrollment.section_id)
            .where(Enrollment.origin == "BASE")
            .order_by(Enrollment.student_id, Enrollment.section_id)
        ).all()
    )
    return dataset.seed, dataset.generated_at, sections, enrollments


def test_same_seed_and_manifest_produce_same_initial_state(db) -> None:
    before = _fingerprint(db)
    db.close()
    regenerate_dataset()
    from app.db import SessionLocal

    with SessionLocal() as second:
        assert _fingerprint(second) == before


@pytest.mark.parametrize(
    "mutation",
    [
        lambda m: m["courses"][10].update({"L": 1}),
        lambda m: m["courses"][12].update({"J": 1}),
        lambda m: m["courses"][0].update({"J": 1}),
        lambda m: m["courses"][14].update({"J": 1}),
        lambda m: m.update({"linkages": m["linkages"][:-1]}),
        lambda m: m["linkages"].append(deepcopy(m["linkages"][0])),
        lambda m: m["linkages"][2]["pairs"][1].update(
            {"related_group": m["linkages"][2]["pairs"][0]["related_group"]}
        ),
        lambda m: m["interactive_base_schedules"].pop("SYN-STU-0038"),
        lambda m: m["interactive_base_schedules"]["SYN-STU-0031"].append(
            {"course_code": "CMP-5001", "component": "T", "index": 1}
        ),
        lambda m: m["interactive_base_schedules"]["SYN-STU-0031"][0].update(
            {"course_code": "MAC-1001"}
        ),
        lambda m: m["interactive_base_schedules"]["SYN-STU-0038"][0].update(
            deepcopy(m["interactive_base_schedules"]["SYN-STU-0037"][0])
        ),
        lambda m: m["scenarios"]["single_full"].pop("success_transition"),
    ],
)
def test_invalid_structural_manifest_fails(mutation) -> None:
    manifest = deepcopy(load_current_manifest())
    mutation(manifest)
    with pytest.raises(ManifestError):
        validate_manifest(manifest)


def test_manifest_rejects_redistribution_that_preserves_global_totals() -> None:
    manifest = deepcopy(load_current_manifest())
    manifest["courses"][0]["T"] -= 1
    manifest["courses"][1]["T"] += 1

    with pytest.raises(ManifestError, match="composición por materia"):
        validate_manifest(manifest)


def test_generated_validator_rejects_orphan_linkage(db) -> None:
    section = db.scalar(
        select(Section).where(Section.component == "J").order_by(Section.id)
    )
    section.required_link_group = "SYN-GRP-ORPHAN"
    db.flush()

    with pytest.raises(RuntimeError, match="apunta fuera"):
        _validate_generated_dataset(db, section.simulation_dataset_id)


def test_generated_validator_rejects_nonreciprocal_linkage(db) -> None:
    section = db.scalar(
        select(Section).where(Section.component == "J").order_by(Section.id)
    )
    section.required_link_group = section.link_group
    db.flush()

    with pytest.raises(RuntimeError, match="no es recíproca"):
        _validate_generated_dataset(db, section.simulation_dataset_id)


def test_schema_does_not_contain_prohibited_personal_fields() -> None:
    from app.db import Base

    forbidden = {
        "instructor",
        "mail",
        "email",
        "contract",
        "responsibility",
        "workload",
    }
    columns = {
        column.name.lower()
        for table in Base.metadata.tables.values()
        for column in table.columns
    }
    assert forbidden.isdisjoint(columns)

