"""Thresholds below which a difference is not reported.

A perfect driver, compared with the engine on the nine bundled combinations of cars and tracks, is
the noise floor of the measures: nothing real separates the two laps. The thresholds are 5 to 20
times above the largest difference found there (``docs/DIAGNOSTICS.md``), and high enough to matter
to a driver.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chrono.core.checks import check_number
from chrono.core.config import check_keys, read_config
from chrono.core.errors import ConfigurationError


@dataclass(frozen=True, slots=True)
class DiagnosticThresholds:
    """Smallest differences that count. All of them can be set from a file."""

    #: Time (s) lost in one corner and one lap. Noise: 0.002.
    time_loss_s: float = 0.02
    #: Shift (m) of the braking point. Noise: 0.5.
    braking_shift_m: float = 3.0
    #: Longer braking (s). Noise: 0.012.
    braking_duration_s: float = 0.2
    #: Speed (m/s). Noise: 0.05.
    speed_mps: float = 0.5
    #: Share of the grip used in the middle of the corner. Noise: below 0.001.
    grip_usage: float = 0.01
    #: Relative difference of the curvature of the path. Noise: below 0.001.
    curvature: float = 0.03
    #: Lateral distance (m) at the apex. Noise: below 0.001.
    apex_offset_m: float = 0.3
    #: Shift (m) of the reacceleration point. Noise: 1.
    acceleration_shift_m: float = 5.0
    #: Lap-to-lap standard deviations, in a corner, of the braking point (m), of the share of the
    #: grip used and of the position at the apex (m). Zero for a perfect driver.
    braking_spread_m: float = 1.5
    grip_spread: float = 0.01
    apex_spread_m: float = 0.15
    #: Share of the time limited by the engine, or by the tyres, that explains an acceleration.
    limited_share: float = 0.5
    #: Share of the laps in which a problem must appear to be reported for a session.
    frequency: float = 0.2
    #: Fewest laps for a statistical statement.
    minimum_laps: int = 5

    def __post_init__(self) -> None:
        for field in dataclasses.fields(self):
            check_number(field.name, getattr(self, field.name), gt=0)
        for name in ("limited_share", "frequency"):
            check_number(name, getattr(self, name), le=1)
        if not isinstance(self.minimum_laps, int) or self.minimum_laps < 2:
            raise ConfigurationError(
                f"minimum_laps : entier supérieur ou égal à 2 attendu, reçu {self.minimum_laps!r}"
            )

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> DiagnosticThresholds:
        """Read thresholds. Those left out keep their default value."""
        names = {field.name for field in dataclasses.fields(cls)}
        check_keys(data, "seuils", required=(), optional=names)
        return cls(**data)

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)


def load_thresholds(path: str | Path) -> DiagnosticThresholds:
    """Read thresholds from a YAML or JSON file."""
    try:
        return DiagnosticThresholds.from_dict(read_config(Path(path)))
    except ConfigurationError as error:
        raise ConfigurationError(f"{path} : {error}") from error
