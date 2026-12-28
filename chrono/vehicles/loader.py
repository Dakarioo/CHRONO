"""Loading of the vehicles from their configuration files."""

from __future__ import annotations

from pathlib import Path

from chrono.core.config import list_bundled, read_config, resolve_resource
from chrono.core.errors import ConfigurationError
from chrono.vehicles.model import Vehicle


def list_vehicles() -> list[str]:
    """Identifiers of the vehicles delivered with CHRONO."""
    return list_bundled("vehicles")


def load_vehicle(reference: str | Path) -> Vehicle:
    """Load a vehicle from a bundled identifier or from a YAML or JSON file."""
    path = resolve_resource(reference, "vehicles")
    data = read_config(path)
    try:
        return Vehicle.from_dict(data)
    except ConfigurationError as error:
        raise ConfigurationError(f"{path.name} : {error}") from error
