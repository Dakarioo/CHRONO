"""Structured results of a simulation and their export."""

from chrono.telemetry.comparison import LapComparison, LapTrace, compare_laps, lap_trace
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import CHANNELS, Channel, DrivingState, Telemetry

__all__ = [
    "CHANNELS",
    "Channel",
    "DrivingState",
    "LapComparison",
    "LapResult",
    "LapTrace",
    "Telemetry",
    "compare_laps",
    "lap_trace",
]
