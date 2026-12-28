"""Choice of the physical model."""

from __future__ import annotations

from chrono.core.errors import ConfigurationError
from chrono.physics.axles import AxleDynamics
from chrono.physics.dynamics import VehicleDynamics
from chrono.physics.environment import Environment
from chrono.vehicles.model import Vehicle

AUTO = "auto"
#: Every model that can be requested, by version.
PHYSICS_MODELS: dict[str, type[VehicleDynamics]] = {
    model.model_version: model for model in (VehicleDynamics, AxleDynamics)
}


def create_dynamics(
    vehicle: Vehicle, environment: Environment | None = None, model: str = AUTO
) -> VehicleDynamics:
    """Limits of a vehicle with the requested model.

    ``auto`` uses the model 2.x for the vehicles that have a ``chassis`` section and the model 1.0
    for the others, so that a file written for the model 1.0 keeps its results.
    """
    if model == AUTO:
        model = AxleDynamics.model_version if vehicle.chassis else VehicleDynamics.model_version
    if model not in PHYSICS_MODELS:
        raise ConfigurationError(
            f"modèle physique inconnu : {model}. Disponibles : {AUTO}, {', '.join(PHYSICS_MODELS)}"
        )
    return PHYSICS_MODELS[model](vehicle, environment)
