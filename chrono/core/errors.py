"""Exceptions raised by CHRONO. They all derive from :class:`ChronoError`."""

from __future__ import annotations


class ChronoError(Exception):
    """Base class of the errors that CHRONO raises on purpose."""


class ConfigurationError(ChronoError, ValueError):
    """An input (vehicle, track, environment, settings) is missing, unknown or out of range."""


class ResourceNotFoundError(ConfigurationError):
    """A vehicle or a track cannot be found, neither by identifier nor by path."""


class TrackGeometryError(ConfigurationError):
    """The geometry of a track is unusable: open, degenerate or too sharp."""


class SolverError(ChronoError, RuntimeError):
    """The speed profile cannot be computed for a physical or numerical reason."""


class ConvergenceError(SolverError):
    """The periodic iterations did not converge, or their result breaks a constraint."""


class ExportError(ChronoError, OSError):
    """The results cannot be written."""
