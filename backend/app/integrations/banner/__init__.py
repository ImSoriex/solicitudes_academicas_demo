"""Puerto sustituible para datos académicos tipo Banner."""

from app.integrations.banner.provider import (
    get_banner_gateway,
    get_registration_simulation_port,
    get_scenario_simulation_port,
)

__all__ = [
    "get_banner_gateway",
    "get_registration_simulation_port",
    "get_scenario_simulation_port",
]
