"""Foundations shared by every module: errors, checks and configuration files."""

from chrono.core.errors import (
    ChronoError,
    ConfigurationError,
    ConvergenceError,
    ExportError,
    ResourceNotFoundError,
    SolverError,
    TrackGeometryError,
)

__all__ = [
    "ChronoError",
    "ConfigurationError",
    "ConvergenceError",
    "ExportError",
    "ResourceNotFoundError",
    "SolverError",
    "TrackGeometryError",
]
