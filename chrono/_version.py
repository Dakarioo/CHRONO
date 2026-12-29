"""Versions of the package, of the physical model and of the exported formats."""

__version__ = "0.6.0"

#: Most recent physical model. Changes whenever the same inputs may give different physical results.
#: Each result records the version it was really computed with, which can be an older one.
PHYSICS_MODEL_VERSION = "2.0.0"

#: Version of the exported files (``telemetry.csv`` and ``summary.json``). The version 1.3 adds the
#: size of the vehicle.
EXPORT_SCHEMA_VERSION = "1.3.0"
#: Most recent behaviour of the virtual drivers. The version 1.1 adds the systematic shift of the
#: braking points, the version 1.2 the slow drift of the pace. The drivers that do not use them are
#: still described by the version 1.0.0.
DRIVER_MODEL_VERSION = "1.2.0"
#: Version of the exports of the sessions. The version 1.2 adds the slow drift of the pace, the
#: behaviour among other cars and the size of the vehicle.
DRIVER_SCHEMA_VERSION = "1.2.0"
#: Version of the files that describe a track. The version 1.1 adds the sectors and the corners.
TRACK_FORMAT_VERSION = "1.1.0"
#: Version of the analyses, diagnostics and reports of the engineer.
ANALYSIS_FORMAT_VERSION = "1.0.0"
#: Version of the exports of the simulations of several cars. The version 1.1 adds the heading of
#: the cars, and the races. The version 1.2 adds the corner of the track where a driver went wrong.
MULTICAR_FORMAT_VERSION = "1.2.0"
#: Behaviour of the cars in a race: traffic, wakes, manoeuvres, rules. It changes whenever the same
#: race may end differently.
RACE_MODEL_VERSION = "1.0.0"
#: Version of the exports of the races. Since the version 1.1, the corner of an attempt is the one
#: of the map, its former number is ``braking_zone``, and the laps down of a car that has stopped
#: are those of the final classification.
RACE_FORMAT_VERSION = "1.1.0"
#: Version of the packages read by CHRONO Replay, the viewer of the races. The version 1.1 follows
#: the one of the races.
REPLAY_FORMAT_VERSION = "1.1.0"
