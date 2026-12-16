from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from app.core.config import settings


def load_simulation_manifest() -> dict[str, Any]:
    path = Path(settings.simulation_manifest_path)
    with path.open("r", encoding="utf-8") as source:
        manifest = yaml.safe_load(source)
    if not isinstance(manifest, dict):
        raise RuntimeError("El manifiesto de simulación no es un objeto YAML")
    if manifest.get("simulation_id") != settings.simulation_id:
        raise RuntimeError("El manifiesto no coincide con SIMULATION_ID")
    if int(manifest.get("seed", -1)) != settings.synthetic_data_seed:
        raise RuntimeError("El manifiesto no coincide con SYNTHETIC_DATA_SEED")
    if not str(manifest.get("manifest_version", "")).strip():
        raise RuntimeError("El manifiesto no declara una versión")
    return manifest
