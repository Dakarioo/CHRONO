"""Packages for CHRONO Replay, the viewer of the races.

A package is made from the exported files of a race, never from a running simulation. The engine
does not know this module, and the viewer computes nothing: it draws what is written here.
"""

from chrono.replay.check import ReplayCheck, check_replay
from chrono.replay.package import CHUNK_S, prepare_replay
from chrono.replay.reader import ReplayPackage, read_replay

__all__ = [
    "CHUNK_S",
    "ReplayCheck",
    "ReplayPackage",
    "check_replay",
    "prepare_replay",
    "read_replay",
]
