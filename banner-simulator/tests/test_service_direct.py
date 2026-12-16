import pytest
from fastapi import HTTPException
from sqlalchemy import func, select

from app.generator import _overlap, load_current_manifest, regenerate_dataset
from app.models import Enrollment, ScenarioTransition, Section, SimulationDataset
from app.schemas import RegistrationAttemptIn, ScenarioAdvanceIn
from app.service import advance_scenario, register, reset_runs


def test_registration_is_idempotent_and_resettable(db) -> None:
    section = db.scalar(
        select(Section)
        .where(
            Section.link_group.is_(None),
            Section.available > 0,
            Section.course_id != "CMP-1002",
        )
        .order_by(Section.id)
    )
    before = section.available
    payload = RegistrationAttemptIn(
        simulation_id=section.simulation_dataset_id,
        student_id="SYN-STU-0261",
        term_id=section.term_id,
        nrcs=[section.nrc],
        demo_run_id="DIRECT-REGISTRATION-RUN",
    )

    first = register(db, payload, idempotency_key="direct-registration-key")
    repeated = register(db, payload, idempotency_key="direct-registration-key")

    assert first.status == "SUCCEEDED"
    assert repeated.id == first.id
    assert db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.demo_run_id == "DIRECT-REGISTRATION-RUN"
        )
    ) == 1
    db.refresh(section)
    assert section.available == before - 1

    removed, affected_sections = reset_runs(db, ["DIRECT-REGISTRATION-RUN"])
    assert removed == 1
    assert [item.nrc for item in affected_sections] == [section.nrc]
    db.refresh(section)
    assert section.available == before
    assert db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.demo_run_id == "DIRECT-REGISTRATION-RUN"
        )
    ) == 0


def test_full_regeneration_removes_demo_mutations(db) -> None:
    section = db.scalar(
        select(Section)
        .where(
            Section.link_group.is_(None),
            Section.available > 0,
            Section.course_id != "CMP-1002",
        )
        .order_by(Section.id)
    )
    payload = RegistrationAttemptIn(
        simulation_id=section.simulation_dataset_id,
        student_id="SYN-STU-0261",
        term_id=section.term_id,
        nrcs=[section.nrc],
        demo_run_id="FULL-RESET-RUN",
    )
    assert register(
        db,
        payload,
        idempotency_key="full-reset-registration-key",
    ).status == "SUCCEEDED"
    assert db.scalar(
        select(func.count(Enrollment.id)).where(
            Enrollment.demo_run_id == "FULL-RESET-RUN"
        )
    ) == 1

    db.close()
    regenerate_dataset()

    from app.db import SessionLocal

    with SessionLocal() as restored:
        dataset = restored.scalar(select(SimulationDataset))
        assert dataset.manifest_version == "1.4.0"
        assert restored.scalar(
            select(func.count(Enrollment.id)).where(
                Enrollment.demo_run_id == "FULL-RESET-RUN"
            )
        ) == 0


def test_scenario_transition_is_repeatable_without_duplicate_mutation(db) -> None:
    manifest = load_current_manifest()
    spec = manifest["scenarios"]["linked_capacity_loss"]
    selection = spec["first_alternative"]
    target_sections = [
        db.scalar(
            select(Section).where(
                Section.course_id == spec["course_code"],
                Section.component == component,
                Section.component_index == selection[component],
            )
        )
        for component in ("T", "J")
    ]
    assert all(section.available == 1 for section in target_sections)
    payload = ScenarioAdvanceIn(
        simulation_id=target_sections[0].simulation_dataset_id,
        student_id="SYN-STU-0032",
        transition="OCCUPY_LINKED_LAST_SEAT",
    )

    first = advance_scenario(
        db,
        demo_run_id="DIRECT-SCENARIO-RUN",
        data=payload,
        idempotency_key="direct-scenario-key-1",
    )
    same_key = advance_scenario(
        db,
        demo_run_id="DIRECT-SCENARIO-RUN",
        data=payload,
        idempotency_key="direct-scenario-key-1",
    )
    with pytest.raises(HTTPException) as conflict:
        advance_scenario(
            db,
            demo_run_id="DIRECT-SCENARIO-RUN",
            data=payload.model_copy(update={"student_id": "SYN-STU-0033"}),
            idempotency_key="direct-scenario-key-1",
        )
    different_key = advance_scenario(
        db,
        demo_run_id="DIRECT-SCENARIO-RUN",
        data=payload,
        idempotency_key="direct-scenario-key-2",
    )

    assert first.applied is True
    assert same_key.applied is False
    assert conflict.value.status_code == 409
    assert different_key.applied is False
    assert first.result == same_key.result == different_key.result
    assert db.scalar(
        select(func.count(ScenarioTransition.id)).where(
            ScenarioTransition.demo_run_id == "DIRECT-SCENARIO-RUN"
        )
    ) == 1

    filler_id = first.result["occupiedBy"]
    base_sections = [
        enrollment.section
        for enrollment in db.scalars(
            select(Enrollment).where(
                Enrollment.student_id == filler_id,
                Enrollment.origin == "BASE",
                Enrollment.active.is_(True),
            )
        ).unique()
    ]
    assert all(
        not _overlap(existing, target)
        for existing in base_sections
        for target in target_sections
    )
    for section in target_sections:
        db.refresh(section)
        assert section.available == 0

    removed, affected_sections = reset_runs(db, ["DIRECT-SCENARIO-RUN"])
    assert removed == 2
    assert {item.nrc for item in affected_sections} == {
        section.nrc for section in target_sections
    }
    for section in target_sections:
        db.refresh(section)
        assert section.available == 1


@pytest.mark.parametrize(
    ("scenario_name", "transition_name"),
    [
        ("single_full", "OPEN_SINGLE_FULL_SEAT"),
        ("conflict_and_clarification", "OPEN_CLARIFIED_REQUESTED_SEAT"),
    ],
)
def test_managed_seat_transitions_end_in_registration_and_reset(
    db,
    scenario_name: str,
    transition_name: str,
) -> None:
    manifest = load_current_manifest()
    spec = manifest["scenarios"][scenario_name]
    component, component_index = next(iter(spec["requested"].items()))
    section = db.scalar(
        select(Section).where(
            Section.course_id == spec["course_code"],
            Section.component == component,
            Section.component_index == component_index,
        )
    )
    run_id = f"MANAGED-SEAT-{scenario_name}"
    payload = ScenarioAdvanceIn(
        simulation_id=section.simulation_dataset_id,
        student_id="SYN-STU-0031",
        transition=transition_name,
    )

    assert spec["success_transition"] == transition_name
    assert section.available == 0
    assert section.operational_capacity == 20
    assert section.physical_capacity == 21

    opened = advance_scenario(
        db,
        demo_run_id=run_id,
        data=payload,
        idempotency_key=f"{run_id}:open",
    )
    repeated = advance_scenario(
        db,
        demo_run_id=run_id,
        data=payload,
        idempotency_key=f"{run_id}:open",
    )
    db.refresh(section)

    assert opened.applied is True
    assert repeated.applied is False
    assert opened.result["nrcs"] == [section.nrc]
    assert section.operational_capacity == 21
    assert section.available == 1

    with pytest.raises(HTTPException) as concurrent:
        advance_scenario(
            db,
            demo_run_id=f"{run_id}-CONCURRENT",
            data=payload.model_copy(update={"student_id": "SYN-STU-0032"}),
            idempotency_key=f"{run_id}:concurrent",
        )
    assert concurrent.value.status_code == 409

    attempt = register(
        db,
        RegistrationAttemptIn(
            simulation_id=section.simulation_dataset_id,
            student_id="SYN-STU-0031",
            term_id=section.term_id,
            nrcs=[section.nrc],
            demo_run_id=run_id,
        ),
        idempotency_key=f"{run_id}:registration",
    )
    db.refresh(section)
    assert attempt.status == "SUCCEEDED"
    assert section.available == 0

    removed, affected_sections = reset_runs(db, [run_id])
    assert removed == 1
    assert [item.nrc for item in affected_sections] == [section.nrc]
    db.refresh(section)
    assert section.operational_capacity == 20
    assert section.available == 0
    assert db.scalar(
        select(func.count(ScenarioTransition.id)).where(
            ScenarioTransition.demo_run_id == run_id
        )
    ) == 0
