from functools import lru_cache

from app.core.config import settings
from app.integrations.banner.errors import BannerCapabilityUnavailable
from app.integrations.banner.gateway import (
    BannerGateway,
    RegistrationSimulationPort,
    ScenarioSimulationPort,
)
from app.integrations.banner.simulator_adapter import BannerSimulatorAdapter


SOURCE_SYSTEM_BY_PROVIDER = {
    "simulator": "BANNER_SIMULATOR",
    "real": "BANNER_REAL",
}


@lru_cache(maxsize=1)
def _simulator_adapter() -> BannerSimulatorAdapter:
    return BannerSimulatorAdapter(
        base_url=settings.banner_simulator_base_url,
        api_key=settings.banner_simulator_api_key,
        admin_key=settings.banner_simulator_admin_key,
        timeout_ms=settings.banner_request_timeout_ms,
        max_get_retries=settings.banner_max_retries,
        cache_ttl_seconds=settings.banner_cache_ttl_seconds,
        stale_fallback_seconds=settings.banner_stale_fallback_seconds,
        circuit_failure_threshold=settings.banner_circuit_failure_threshold,
        circuit_open_seconds=settings.banner_circuit_open_seconds,
    )


def get_banner_gateway() -> BannerGateway:
    if settings.banner_provider == "simulator":
        return _simulator_adapter()
    raise BannerCapabilityUnavailable(
        "BANNER_PROVIDER=real requiere un adaptador institucional no incluido"
    )


def _demo_adapter() -> BannerSimulatorAdapter:
    if not settings.demo_mode or settings.banner_provider != "simulator":
        raise BannerCapabilityUnavailable(
            "La mutación sintética solo está disponible en DEMO_MODE con el simulador"
        )
    return _simulator_adapter()


def get_registration_simulation_port() -> RegistrationSimulationPort:
    return _demo_adapter()


def get_scenario_simulation_port() -> ScenarioSimulationPort:
    return _demo_adapter()


def is_provider_backed_period(period: object) -> bool:
    """Indica si el periodo pertenece al proveedor académico configurado."""

    expected_source = SOURCE_SYSTEM_BY_PROVIDER[settings.banner_provider]
    return (
        getattr(period, "source_system", None) == expected_source
        and bool(getattr(period, "source_id", None))
    )


def is_demo_simulation_period(period: object) -> bool:
    """Acota las mutaciones sintéticas al simulador y a un periodo suyo."""

    return (
        settings.demo_mode
        and settings.banner_provider == "simulator"
        and is_provider_backed_period(period)
        and getattr(period, "simulation_id", None) == settings.simulation_id
    )


def clear_provider_cache() -> None:
    cache_info = _simulator_adapter.cache_info()
    if cache_info.currsize:
        _simulator_adapter().close()
        _simulator_adapter.cache_clear()
