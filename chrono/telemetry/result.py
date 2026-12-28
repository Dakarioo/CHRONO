"""Result of a simulated lap."""

from __future__ import annotations

import dataclasses
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from chrono._version import EXPORT_SCHEMA_VERSION, __version__
from chrono.physics.environment import Environment
from chrono.telemetry.schema import CHANNELS, Telemetry
from chrono.tracks.model import Track
from chrono.vehicles.model import Vehicle

if TYPE_CHECKING:
    from chrono.simulation.settings import SimulationSettings
    from chrono.simulation.speed_profile import SpeedProfile


@dataclass(frozen=True, slots=True, eq=False)
class LapResult:
    """Inputs, speed profile and telemetry of one flying lap."""

    vehicle: Vehicle
    track: Track
    environment: Environment
    settings: SimulationSettings
    profile: SpeedProfile
    telemetry: Telemetry
    #: Version of the physical model that computed the lap.
    physics_model_version: str
    warnings: tuple[str, ...]
    #: Wall-clock duration of the computation. The only value that changes between identical runs.
    compute_time_s: float

    @property
    def simulation_id(self) -> str:
        """Hash of the inputs and of the model version: same inputs, same identifier."""
        track: dict[str, Any] = dict(self.track.source) or {
            "id": self.track.id,
            "curvature_sha256": hashlib.sha256(self.profile.curvature_1pm.tobytes()).hexdigest(),
        }
        settings = dataclasses.asdict(self.settings)
        # The version really used says more than the requested one, which may be ``auto``.
        del settings["physics_model"]
        inputs = {
            "physics_model_version": self.physics_model_version,
            "vehicle": self.vehicle.to_dict(),
            "track": track,
            "environment": dataclasses.asdict(self.environment),
            "settings": settings,
        }
        text = json.dumps(inputs, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(text.encode()).hexdigest()[:16]

    @property
    def lap_time_s(self) -> float:
        return self.profile.total_time_s

    @property
    def distance_m(self) -> float:
        return float(self.telemetry["distance_m"][-1])

    @property
    def average_speed_mps(self) -> float:
        return self.distance_m / self.lap_time_s

    @property
    def max_speed_mps(self) -> float:
        return float(self.profile.speed_mps.max())

    @property
    def min_speed_mps(self) -> float:
        return float(self.profile.speed_mps.min())

    def summary(self) -> dict[str, Any]:
        """Content of ``summary.json``, without the runtime section added by the export."""
        acceleration = self.telemetry["longitudinal_acceleration_mps2"]
        lateral = self.telemetry["lateral_acceleration_mps2"]
        return {
            "schema_version": EXPORT_SCHEMA_VERSION,
            "chrono_version": __version__,
            "physics_model_version": self.physics_model_version,
            "simulation_id": self.simulation_id,
            "vehicle": self.vehicle.to_dict(),
            "track": {
                "id": self.track.id,
                "name": self.track.name,
                "length_m": self.track.length_m,
            },
            "environment": dataclasses.asdict(self.environment),
            "settings": dataclasses.asdict(self.settings)
            | {"effective_step_m": self.profile.step_m, "segments": len(self.profile.duration_s)},
            "results": {
                "lap_time_s": self.lap_time_s,
                "distance_m": self.distance_m,
                "average_speed_mps": self.average_speed_mps,
                "max_speed_mps": self.max_speed_mps,
                "min_speed_mps": self.min_speed_mps,
                "max_acceleration_mps2": float(acceleration.max()),
                "max_deceleration_mps2": float(-acceleration.min()),
                "max_lateral_acceleration_mps2": float(abs(lateral).max()),
                "duration_by_state_s": self.telemetry.duration_by_state(),
            },
            "diagnostics": dataclasses.asdict(self.profile.diagnostics),
            "warnings": list(self.warnings),
            "telemetry": {
                "rows": len(self.telemetry),
                "columns": [channel._asdict() for channel in CHANNELS],
            },
        }

    def export(self, directory: str | Path) -> tuple[Path, Path]:
        """Write ``telemetry.csv`` and ``summary.json`` and return their paths."""
        from chrono.telemetry.export import export_result

        return export_result(self, Path(directory))
