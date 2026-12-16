from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from app.alternativas.service import _es_primera_alternativa_perdida_cupo
from app.integrations.banner.dto import Dataset, SyntheticMeta
from app.integrations.banner.gateway import GatewayResult
from app.integrations.banner.sync import sync_catalog
from app.solicitudes.service import _managed_seat_transition


def _section(course: str, component: str, index: int):
    return SimpleNamespace(
        curso=SimpleNamespace(codigo=course),
        data_context={
            "component": component,
            "component_index": index,
        },
    )


def _request(*sections):
    return SimpleNamespace(
        secciones_preferidas=list(sections),
        seccion_preferida=None,
    )


def _alternative(*sections):
    return SimpleNamespace(
        componentes=[SimpleNamespace(seccion=item) for item in sections]
    )


def test_capacity_loss_transition_is_limited_to_the_approved_pair() -> None:
    requested = _request(
        _section("CMP-1002", "T", 1),
        _section("CMP-1002", "J", 1),
    )
    first_alternative = _alternative(
        _section("CMP-1002", "T", 2),
        _section("CMP-1002", "J", 2),
    )
    second_alternative = _alternative(
        _section("CMP-1002", "T", 3),
        _section("CMP-1002", "J", 3),
    )
    other_request = _request(
        _section("CMP-1002", "T", 4),
        _section("CMP-1002", "J", 4),
    )

    assert _es_primera_alternativa_perdida_cupo(
        requested,
        first_alternative,
    )
    assert not _es_primera_alternativa_perdida_cupo(
        requested,
        second_alternative,
    )
    assert not _es_primera_alternativa_perdida_cupo(
        other_request,
        first_alternative,
    )


def test_catalog_sync_rejects_an_outdated_simulator_before_writing() -> None:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    dataset = Dataset(
        id="tesis-demo-2026",
        seed=2026,
        manifest_version="outdated-version",
        generated_at=now,
        student_count=300,
        section_count=70,
        enrollment_count=780,
        status="READY",
        meta=SyntheticMeta(
            syntheticData=True,
            simulationId="tesis-demo-2026",
            seed=2026,
            manifestVersion="outdated-version",
            generatedAt=now,
            lastVerifiedAt=now,
        ),
    )
    gateway = SimpleNamespace(
        current_dataset=lambda **_kwargs: GatewayResult(
            value=dataset,
            verified_at=now,
        )
    )

    with pytest.raises(RuntimeError, match="versión activa del simulador"):
        sync_catalog(None, gateway=gateway)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("course_code", "expected_transition"),
    [
        ("MAC-1001", "OPEN_SINGLE_FULL_SEAT"),
        ("CMP-2102", "OPEN_CLARIFIED_REQUESTED_SEAT"),
        ("CMP-5001", None),
    ],
)
def test_demo_request_selects_only_its_declared_positive_transition(
    course_code: str,
    expected_transition: str | None,
) -> None:
    section = SimpleNamespace(
        id=1,
        curso=SimpleNamespace(codigo=course_code),
        data_context={"component": "T", "component_index": 1},
    )
    request = SimpleNamespace(
        demo_run_id="RUN-POSITIVE-OUTCOME",
        periodo=SimpleNamespace(
            source_system="BANNER_SIMULATOR",
            source_id="SIM-2026-1",
            simulation_id="tesis-demo-2026",
        ),
        secciones_preferidas=[section],
        seccion_preferida=section,
    )

    assert _managed_seat_transition(request) == expected_transition
