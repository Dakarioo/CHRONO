"""Versions of the package, of the physical model and of the exported formats."""

__version__ = "0.2.0"

#: Most recent physical model. Changes whenever the same inputs may give different physical results.
#: Each result records the version it was really computed with, which can be an older one.
PHYSICS_MODEL_VERSION = "2.0.0"

#: Version of the exported files (``telemetry.csv`` and ``summary.json``).
EXPORT_SCHEMA_VERSION = "1.1.0"
#: Version of the behaviour of the virtual drivers.
DRIVER_MODEL_VERSION = "1.0.0"
#: Version of the exports of the sessions.
DRIVER_SCHEMA_VERSION = "1.0.0"
