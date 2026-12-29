"""Compact tables of the packages.

Each value is a whole number of a small unit, such as the millimetre. The rows are grouped by car.
Within a group, a column holds the differences from one row to the next: they are small, since a car
moves little in a tenth of a second. The four bytes of the differences are stored apart, all the
first bytes, then all the second ones, and the whole is compressed with gzip. A column reads::

    difference[i] = b0[i] | b1[i] << 8 | b2[i] << 16 | b3[i] << 24     (32 bits, wrapping)
    value[i] = (sum of the differences of the group up to i) / scale

``ABSENT`` marks a value that the race does not have.
"""

from __future__ import annotations

import gzip
import zlib
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

import numpy as np
from numpy.typing import NDArray

from chrono.core.errors import ConfigurationError
from chrono.tracks.geometry import FloatArray

#: Whole number written in place of a missing value.
ABSENT = -(2**31)
_LARGEST = 2**31 - 1


class Column(NamedTuple):
    """A column of a table: ``value = whole number / scale``."""

    name: str
    unit: str
    scale: int
    description: str


def encode(
    columns: Sequence[Column], values: Mapping[str, NDArray[Any]], sizes: Sequence[int]
) -> bytes:
    """Pack the columns. ``sizes`` holds the number of rows of each group, one after the other."""
    starts = np.cumsum([0, *sizes])[:-1][np.array(sizes, dtype=np.intp) > 0]
    count = sum(sizes)
    parts = []
    for column in columns:
        whole = _whole(column, values[column.name])
        if len(whole) != count:
            raise ConfigurationError(f"{column.name} : {len(whole)} valeurs, {count} attendues")
        difference = np.diff(whole, prepend=0)
        difference[starts] = whole[starts]
        little = (difference & 0xFFFFFFFF).astype("<u4")
        parts.append(little.view(np.uint8).reshape(-1, 4).T.tobytes())
    # Without a date: the same race gives the same bytes.
    return gzip.compress(b"".join(parts), 9, mtime=0)


def _whole(column: Column, values: NDArray[Any]) -> NDArray[np.int64]:
    scaled = np.round(np.asarray(values, dtype=np.float64) * column.scale)
    if np.any(np.abs(scaled[~np.isnan(scaled)]) > _LARGEST):
        raise ConfigurationError(f"{column.name} : valeur trop grande pour un paquet de relecture")
    return np.where(np.isnan(scaled), ABSENT, scaled).astype(np.int64)


def decode(columns: Sequence[Column], data: bytes, sizes: Sequence[int]) -> dict[str, FloatArray]:
    """Read the columns back. A missing value is ``nan``."""
    count = sum(sizes)
    try:
        raw = np.frombuffer(gzip.decompress(data), dtype=np.uint8)
    except (OSError, EOFError, zlib.error) as error:
        raise ConfigurationError(f"table illisible ({error})") from error
    if len(raw) != 4 * count * len(columns):
        raise ConfigurationError(f"table de {len(raw)} octets, {4 * count * len(columns)} attendus")
    ends = np.cumsum(sizes)
    result = {}
    for column, planes in zip(columns, raw.reshape(len(columns), -1), strict=True):
        difference = planes.reshape(4, -1).T.copy().view("<u4").ravel()
        whole = np.concatenate(
            [
                np.cumsum(difference[end - size : end], dtype=np.uint32)
                for size, end in zip(sizes, ends, strict=True)
            ]
            or [np.zeros(0, dtype=np.uint32)]
        ).view(np.int32)
        result[column.name] = np.where(whole == ABSENT, np.nan, whole / column.scale)
    return result
