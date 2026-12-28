"""Range checks shared by the parameter classes."""

from __future__ import annotations

import math

from chrono.core.errors import ConfigurationError


def check_number(
    name: str,
    value: float,
    *,
    gt: float | None = None,
    ge: float | None = None,
    lt: float | None = None,
    le: float | None = None,
) -> None:
    """Raise :class:`ConfigurationError` unless ``value`` is a finite number within the bounds."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ConfigurationError(f"{name} : nombre attendu, reçu {value!r}")
    if not math.isfinite(value):
        raise ConfigurationError(f"{name} : valeur finie attendue, reçu {value!r}")
    if gt is not None and not value > gt:
        raise ConfigurationError(f"{name} : doit être > {gt}, reçu {value}")
    if ge is not None and not value >= ge:
        raise ConfigurationError(f"{name} : doit être >= {ge}, reçu {value}")
    if lt is not None and not value < lt:
        raise ConfigurationError(f"{name} : doit être < {lt}, reçu {value}")
    if le is not None and not value <= le:
        raise ConfigurationError(f"{name} : doit être <= {le}, reçu {value}")


def check_identifier(name: str, value: object) -> None:
    """Identifiers appear in file names, so only ``a-z``, ``0-9``, ``_`` and ``-`` are accepted."""
    allowed = set("abcdefghijklmnopqrstuvwxyz0123456789_-")
    if not isinstance(value, str) or not value or not set(value) <= allowed:
        raise ConfigurationError(
            f"{name} : identifiant attendu (minuscules, chiffres, « _ » ou « - »), reçu {value!r}"
        )
