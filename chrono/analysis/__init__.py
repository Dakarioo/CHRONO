"""Analysis of the laps: comparisons, statistics, losses and their causes."""

from chrono.analysis.corners import (
    CornerCriteria,
    CornerMetrics,
    Decomposition,
    Phase,
    PhaseDelta,
    corner_metrics,
    decompose,
    phase_partition,
)
from chrono.analysis.counterfactual import (
    DIMENSIONS,
    CounterfactualAnalysis,
    CounterfactualEffect,
    explain_session,
    paired_gain,
    restore_session,
)
from chrono.analysis.laps import MultiComparison, compare_many, pick_lap
from chrono.analysis.session import (
    SessionAnalysis,
    SessionData,
    SessionGap,
    TheoreticalBest,
    analyze_session,
    compare_sessions,
    session_data,
)
from chrono.analysis.statistics import (
    Distribution,
    Interval,
    describe,
    difference_interval,
    mean_interval,
    median_interval,
)

__all__ = [
    "DIMENSIONS",
    "CornerCriteria",
    "CornerMetrics",
    "CounterfactualAnalysis",
    "CounterfactualEffect",
    "Decomposition",
    "Distribution",
    "Interval",
    "MultiComparison",
    "Phase",
    "PhaseDelta",
    "SessionAnalysis",
    "SessionData",
    "SessionGap",
    "TheoreticalBest",
    "analyze_session",
    "compare_many",
    "compare_sessions",
    "corner_metrics",
    "decompose",
    "describe",
    "difference_interval",
    "explain_session",
    "mean_interval",
    "median_interval",
    "paired_gain",
    "phase_partition",
    "pick_lap",
    "restore_session",
    "session_data",
]
