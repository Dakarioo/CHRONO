from pathlib import Path

import pytest

from chrono.core.config import read_config, resolve_resource
from chrono.core.errors import ConfigurationError, ResourceNotFoundError


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("a.yaml", "mass: 1\nmass: 2\n"),
        ("a.json", '{"mass": 1, "mass": 2}'),
        ("a.yaml", "mass: [1, 2"),
        ("a.json", "{"),
        ("a.yaml", "- 1\n- 2\n"),
        ("a.yaml", "1: x\n"),
    ],
    ids=["yaml-duplicate", "json-duplicate", "yaml-syntax", "json-syntax", "list", "integer-key"],
)
def test_ambiguous_or_broken_files_are_refused(tmp_path: Path, name: str, content: str) -> None:
    path = tmp_path / name
    path.write_text(content, encoding="utf-8")
    with pytest.raises(ConfigurationError, match=name):
        read_config(path)


def test_yaml_cannot_create_python_objects(tmp_path: Path) -> None:
    path = tmp_path / "a.yaml"
    path.write_text("x: !!python/object/apply:os.getcwd []\n", encoding="utf-8")
    with pytest.raises(ConfigurationError):
        read_config(path)


def test_unknown_reference_lists_the_available_ones() -> None:
    with pytest.raises(ResourceNotFoundError, match="prototype"):
        resolve_resource("nope", "vehicles")


def test_other_file_types_are_not_read(tmp_path: Path) -> None:
    path = tmp_path / "vehicle.txt"
    path.write_text("id: x", encoding="utf-8")
    with pytest.raises(ResourceNotFoundError):
        resolve_resource(path, "vehicles")
