from sqlalchemy import select

from app.models import Enrollment, Section


def test_service_requires_api_key(client) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/terms").status_code == 401


def test_catalog_and_context_expose_only_synthetic_data(
    client,
    service_headers,
) -> None:
    terms = client.get("/api/v1/terms", headers=service_headers)
    assert terms.status_code == 200
    assert terms.json()[0]["id"] == "SIM-2026-1"
    sections = client.get(
        "/api/v1/terms/SIM-2026-1/sections",
        headers=service_headers,
    )
    assert sections.status_code == 200
    assert len(sections.json()) == 70
    assert all(item["nrc"].startswith("SYN-") for item in sections.json())

    context = client.get(
        "/api/v1/students/SYN-STU-0031/academic-context",
        params={"termId": "SIM-2026-1"},
        headers=service_headers,
    )
    assert context.status_code == 200
    payload = context.json()
    assert payload["meta"]["syntheticData"] is True
    serialized = str(payload).lower()
    assert "instructor" not in serialized
    assert "@" not in serialized


def _scenario_nrcs(db, name: str) -> list[str]:
    indexes = {
        "first": (2, 2),
        "second": (3, 3),
    }
    theory, exercise = indexes[name]
    return [
        db.scalar(
            select(Section.id).where(
                Section.course_id == "CMP-1002",
                Section.component == component,
                Section.component_index == index,
            )
        )
        for component, index in (("T", theory), ("J", exercise))
    ]


def test_registration_is_idempotent_and_updates_capacity(
    client,
    service_headers,
    db,
) -> None:
    nrcs = _scenario_nrcs(db, "second")
    before = {
        item.id: item.available
        for item in db.scalars(select(Section).where(Section.id.in_(nrcs)))
    }
    payload = {
        "simulation_id": "tesis-demo-2026",
        "student_id": "SYN-STU-0031",
        "term_id": "SIM-2026-1",
        "nrcs": nrcs,
        "demo_run_id": "RUN-TEST-1",
    }
    headers = {**service_headers, "Idempotency-Key": "register-run-test-1"}
    first = client.post(
        "/api/v1/registration/attempts",
        json=payload,
        headers=headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["status"] == "SUCCEEDED"
    second = client.post(
        "/api/v1/registration/attempts",
        json=payload,
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["id"] == first.json()["id"]

    db.expire_all()
    after = {
        item.id: item.available
        for item in db.scalars(select(Section).where(Section.id.in_(nrcs)))
    }
    assert after == {nrc: available - 1 for nrc, available in before.items()}
    assert db.scalar(
        select(Enrollment).where(
            Enrollment.student_id == "SYN-STU-0031",
            Enrollment.demo_run_id == "RUN-TEST-1",
        )
    ) is not None


def test_idempotency_key_rejects_another_payload(
    client,
    service_headers,
    db,
) -> None:
    nrcs = _scenario_nrcs(db, "second")
    payload = {
        "simulation_id": "tesis-demo-2026",
        "student_id": "SYN-STU-0031",
        "term_id": "SIM-2026-1",
        "nrcs": nrcs,
        "demo_run_id": "RUN-TEST-2",
    }
    headers = {**service_headers, "Idempotency-Key": "register-conflict"}
    assert client.post(
        "/api/v1/registration/attempts", json=payload, headers=headers
    ).status_code == 200
    payload["student_id"] = "SYN-STU-0032"
    response = client.post(
        "/api/v1/registration/attempts", json=payload, headers=headers
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "IDEMPOTENCY_CONFLICT"


def test_scenario_transition_occupies_last_seat_and_run_reset_restores_it(
    client,
    service_headers,
    admin_headers,
    db,
) -> None:
    nrcs = _scenario_nrcs(db, "first")
    assert {
        item.available for item in db.scalars(select(Section).where(Section.id.in_(nrcs)))
    } == {1}
    headers = {**admin_headers, "Idempotency-Key": "scenario-run-test"}
    payload = {
        "simulation_id": "tesis-demo-2026",
        "student_id": "SYN-STU-0031",
        "transition": "OCCUPY_LINKED_LAST_SEAT",
    }
    first = client.post(
        "/internal/v1/demo-runs/RUN-SCENARIO/advance",
        json=payload,
        headers=headers,
    )
    assert first.status_code == 200, first.text
    assert first.json()["applied"] is True
    second = client.post(
        "/internal/v1/demo-runs/RUN-SCENARIO/advance",
        json=payload,
        headers=headers,
    )
    assert second.status_code == 200
    assert second.json()["applied"] is False
    db.expire_all()
    assert {
        item.available for item in db.scalars(select(Section).where(Section.id.in_(nrcs)))
    } == {0}

    reset = client.post(
        "/internal/v1/demo-runs/reset",
        json={"run_ids": ["RUN-SCENARIO"]},
        headers=admin_headers,
    )
    assert reset.status_code == 200
    payload = reset.json()
    assert payload["removed_enrollments"] == 2
    assert {item["nrc"] for item in payload["affected_sections"]} == set(nrcs)
    assert {item["available"] for item in payload["affected_sections"]} == {1}
    db.expire_all()
    assert {
        item.available for item in db.scalars(select(Section).where(Section.id.in_(nrcs)))
    } == {1}


def test_admin_endpoints_are_not_available_without_admin_key(client) -> None:
    response = client.post(
        "/internal/v1/reset",
        headers={"X-Admin-Key": "incorrecta"},
    )
    assert response.status_code == 401

