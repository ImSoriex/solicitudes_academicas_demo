from __future__ import annotations

from datetime import datetime, timezone

import httpx
import pytest

from app.integrations.banner.errors import BannerUnavailable
from app.integrations.banner.simulator_adapter import BannerSimulatorAdapter


META = {
    "syntheticData": True,
    "simulationId": "tesis-demo-2026",
    "seed": 2026,
    "manifestVersion": "1.4.0",
    "generatedAt": "2026-01-01T00:00:00Z",
    "lastVerifiedAt": "2026-01-01T00:00:01Z",
}


def adapter(handler, **overrides) -> BannerSimulatorAdapter:
    values = {
        "base_url": "http://simulator.test",
        "api_key": "service-key",
        "admin_key": "admin-key",
        "timeout_ms": 2500,
        "max_get_retries": 1,
        "cache_ttl_seconds": 120,
        "stale_fallback_seconds": 86400,
        "circuit_failure_threshold": 3,
        "circuit_open_seconds": 30,
        "transport": httpx.MockTransport(handler),
    }
    values.update(overrides)
    return BannerSimulatorAdapter(**values)


def test_get_retries_once_and_sends_service_key() -> None:
    attempts = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        assert request.headers["X-API-Key"] == "service-key"
        if attempts == 1:
            raise httpx.ConnectError("fallo transitorio", request=request)
        return httpx.Response(
            200,
            json=[
                {
                    "id": "SIM-2026-1",
                    "code": "SIM-2026-1",
                    "name": "Periodo sintético",
                    "part_of_term": "SIM-FULL",
                    "starts_on": "2026-01-12",
                    "ends_on": "2026-05-16",
                    "active": True,
                }
            ],
        )

    result = adapter(handler).list_terms(force_refresh=True)
    assert attempts == 2
    assert result.value[0].id == "SIM-2026-1"


def test_adapter_configures_a_2500_ms_timeout() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        timeout = request.extensions["timeout"]
        assert timeout == {
            "connect": 2.5,
            "read": 2.5,
            "write": 2.5,
            "pool": 2.5,
        }
        return httpx.Response(200, json=[])

    assert adapter(handler).list_terms(force_refresh=True).value == []


def test_circuit_opens_after_three_failed_operations() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("simulador caído", request=request)

    client = adapter(
        handler,
        max_get_retries=0,
        circuit_failure_threshold=3,
    )
    for _ in range(3):
        with pytest.raises(BannerUnavailable):
            client.list_terms(force_refresh=True)
    with pytest.raises(BannerUnavailable, match="Circuito"):
        client.list_terms(force_refresh=True)

    assert calls == 3


def test_fresh_cache_avoids_second_get_and_stale_cache_is_visual_only() -> None:
    calls = 0
    fail = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if fail:
            raise httpx.ConnectError("sin servicio", request=request)
        return httpx.Response(200, json={"status": "unused"})

    client = adapter(handler, max_get_retries=0)
    first = client._get_json(
        "/cached",
        force_refresh=True,
        allow_stale=True,
    )
    second = client._get_json(
        "/cached",
        force_refresh=False,
        allow_stale=True,
    )
    assert calls == 1
    assert first.value == second.value

    fail = True
    stale = client._get_json(
        "/cached",
        force_refresh=True,
        allow_stale=True,
    )
    assert stale.stale is True
    with pytest.raises(BannerUnavailable):
        client._get_json(
            "/cached",
            force_refresh=True,
            allow_stale=False,
        )


def test_writes_are_not_retried_and_use_idempotency_key() -> None:
    calls = 0

    def failing_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        assert request.headers["Idempotency-Key"] == "attempt-1"
        raise httpx.ConnectError("fallo de escritura", request=request)

    client = adapter(failing_handler, max_get_retries=5)
    with pytest.raises(BannerUnavailable):
        client.simulate_registration(
            simulation_id="tesis-demo-2026",
            student_id="SYN-STU-0031",
            term_id="SIM-2026-1",
            nrcs=["SYN-12001"],
            demo_run_id="RUN-1",
            idempotency_key="attempt-1",
        )
    assert calls == 1


def test_registration_contract_is_parsed() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-API-Key"] == "service-key"
        return httpx.Response(
            200,
            json={
                "id": "ATTEMPT-1",
                "idempotency_key": "attempt-1",
                "student_id": "SYN-STU-0031",
                "term_id": "SIM-2026-1",
                "nrcs": ["SYN-12001"],
                "demo_run_id": "RUN-1",
                "status": "SUCCEEDED",
                "result_code": "ENROLLED",
                "reasons": [],
                "created_at": datetime.now(timezone.utc).isoformat(),
                "meta": META,
            },
        )

    result = adapter(handler).simulate_registration(
        simulation_id="tesis-demo-2026",
        student_id="SYN-STU-0031",
        term_id="SIM-2026-1",
        nrcs=["SYN-12001"],
        demo_run_id="RUN-1",
        idempotency_key="attempt-1",
    )
    assert result.status == "SUCCEEDED"
    assert result.meta.syntheticData is True


def test_reset_contract_includes_restored_section_snapshots() -> None:
    section = {
        "id": "SYN-12023",
        "term_id": "SIM-2026-1",
        "course_id": "CMP-1002",
        "section_number": "03",
        "nrc": "SYN-12023",
        "component": "J",
        "component_index": 3,
        "gradable": False,
        "own_credits": "0",
        "room": "A-101",
        "physical_capacity": 21,
        "operational_capacity": 20,
        "enrolled": 19,
        "available": 1,
        "waitlist": 0,
        "link_group": "CMP1002-J",
        "required_link_group": "CMP1002-T",
        "starts_on": "2026-01-12",
        "ends_on": "2026-05-16",
        "course": {
            "id": "CMP-1002",
            "code": "CMP-1002",
            "prefix": "CMP",
            "number": "1002",
            "title": "Programación en Python +Ej",
            "credits": "3",
            "provenance": "SYNTHETIC",
            "prerequisites": [],
            "corequisites": [],
        },
        "meetings": [{
            "day_of_week": 2,
            "starts_at": "14:00:00",
            "ends_at": "15:25:00",
        }],
    }

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["X-Admin-Key"] == "admin-key"
        return httpx.Response(
            200,
            json={
                "scope": "DEMO_RUNS",
                "removed_enrollments": 1,
                "run_ids": ["RUN-1"],
                "affected_sections": [section],
                "dataset": {
                    "id": "tesis-demo-2026",
                    "seed": 2026,
                    "manifest_version": "1.4.0",
                    "generated_at": "2026-01-01T00:00:00Z",
                    "student_count": 300,
                    "section_count": 70,
                    "enrollment_count": 100,
                    "status": "READY",
                    "meta": META,
                },
            },
        )

    result = adapter(handler).reset_demo_runs(["RUN-1"])

    assert result.removed_enrollments == 1
    assert result.affected_sections[0].nrc == "SYN-12023"
    assert result.affected_sections[0].available == 1
