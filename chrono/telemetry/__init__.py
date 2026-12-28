"""Structured results of a simulation and their export."""

from chrono.telemetry.comparison import LapComparison, compare_laps
from chrono.telemetry.result import LapResult
from chrono.telemetry.schema import CHANNELS, Channel, DrivingState, Telemetry
from chrono.telemetry.trace import LapContext, LapTrace, lap_trace

__all__ = [
    "CHANNELS",
    "Channel",
    "DrivingState",
    "LapComparison",
    "LapContext",
    "LapResult",
    "LapTrace",
    "Telemetry",
    "compare_laps",
    "lap_trace",
]
