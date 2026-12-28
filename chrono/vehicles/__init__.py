"""Parametric description of the vehicles."""

from chrono.vehicles.loader import list_vehicles, load_vehicle
from chrono.vehicles.model import (
    Aerodynamics,
    Body,
    Brakes,
    Chassis,
    Engine,
    SetupRanges,
    Tires,
    Transmission,
    Vehicle,
)

__all__ = [
    "Aerodynamics",
    "Body",
    "Brakes",
    "Chassis",
    "Engine",
    "SetupRanges",
    "Tires",
    "Transmission",
    "Vehicle",
    "list_vehicles",
    "load_vehicle",
]
