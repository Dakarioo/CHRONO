"""Tables of the packages: what is written is what is read."""

from __future__ import annotations

import gzip

import numpy as np
import pytest

from chrono.core.errors import ConfigurationError
from chrono.replay.codec import ABSENT, Column, decode, encode

COLUMNS = (Column("a", "m", 1000, "A"), Column("b", "", 1, "B"))


def table(rows: int, seed: int = 0) -> dict[str, np.ndarray]:
    rng = np.random.default_rng(seed)
    return {
        "a": np.cumsum(rng.normal(0.0, 20.0, rows)),
        "b": rng.integers(-5, 300, rows).astype(float),
    }


@pytest.mark.parametrize("sizes", [[40], [13, 27], [0, 40, 0], [1, 39], [0, 0]])
def test_every_value_comes_back_to_half_a_unit(sizes: list[int]) -> None:
    values = table(sum(sizes))
    read = decode(COLUMNS, encode(COLUMNS, values, sizes), sizes)
    assert list(read) == ["a", "b"]
    assert np.all(np.abs(read["a"] - values["a"]) <= 0.5e-3 + 1e-9)
    np.testing.assert_array_equal(read["b"], values["b"])


def test_the_layout_is_the_one_of_the_documentation() -> None:
    """Read by hand, as a reader in another language does."""
    content = encode((COLUMNS[0],), {"a": np.array([1.0, 1.002, -0.5, 7.0])}, [3, 1])
    raw = gzip.decompress(content)
    assert len(raw) == 16
    differences = [
        sum(raw[plane * 4 + row] << (8 * plane) for plane in range(4)) for row in range(4)
    ]
    signed = [value - 2**32 if value >= 2**31 else value for value in differences]
    # The second group starts again from its first value.
    assert signed == [1000, 2, -1502, 7000]


def test_a_missing_value_stays_missing() -> None:
    values = {"a": np.array([np.nan, 2.0, np.nan, np.nan, -3.5]), "b": np.zeros(5)}
    read = decode(COLUMNS, encode(COLUMNS, values, [2, 3]), [2, 3])
    np.testing.assert_array_equal(np.isnan(read["a"]), [True, False, True, True, False])
    np.testing.assert_allclose(read["a"][[1, 4]], [2.0, -3.5])


def test_the_largest_values_are_kept_and_the_next_ones_refused() -> None:
    column = (Column("a", "", 1, "A"),)
    largest = float(2**31 - 1)
    values = np.array([largest, -largest, largest])
    np.testing.assert_array_equal(
        decode(column, encode(column, {"a": values}, [3]), [3])["a"], values
    )
    # The next one below is the mark of a missing value.
    for value in (largest + 1, float(ABSENT)):
        with pytest.raises(ConfigurationError, match="trop grande"):
            encode(column, {"a": np.array([value])}, [1])


def test_the_same_table_gives_the_same_bytes() -> None:
    assert encode(COLUMNS, table(50), [50]) == encode(COLUMNS, table(50), [50])


def test_a_wrong_table_is_refused() -> None:
    with pytest.raises(ConfigurationError, match="50 valeurs, 49 attendues"):
        encode(COLUMNS, table(50), [49])
    content = encode(COLUMNS, table(50), [50])
    with pytest.raises(ConfigurationError, match="octets"):
        decode(COLUMNS, content, [49])
    for damaged in (b"", b"not a table", content[:-30], content[:40] + bytes(40) + content[80:]):
        with pytest.raises(ConfigurationError):
            decode(COLUMNS, damaged, [50])
