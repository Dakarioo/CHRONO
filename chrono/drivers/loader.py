"""Loading of the drivers from their configuration files."""

from __future__ import annotations

from pathlib import Path

from chrono.core.config import list_bundled, read_config, resolve_resource
from chrono.core.errors import ConfigurationError
from chrono.drivers.model import Driver


def list_drivers() -> list[str]:
    """Identifiers of the drivers delivered with CHRONO."""
    return list_bundled("drivers")


def load_driver(reference: str | Path) -> Driver:
    """Load a driver from a bundled identifier or from a YAML or JSON file."""
    path = resolve_resource(reference, "drivers")
    data = read_config(path)
    try:
        return Driver.from_dict(data)
    except ConfigurationError as error:
        raise ConfigurationError(f"{path.name} : {error}") from error
