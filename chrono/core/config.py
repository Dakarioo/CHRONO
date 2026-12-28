"""Strict reading of YAML and JSON configuration files."""

from __future__ import annotations

import json
from collections.abc import Collection, Hashable, Mapping
from importlib import resources
from pathlib import Path
from typing import Any, Literal

import yaml

from chrono.core.errors import ConfigurationError, ResourceNotFoundError

ResourceKind = Literal["vehicles", "tracks", "drivers", "races"]
_SUFFIXES = (".yaml", ".yml", ".json")


class _StrictLoader(yaml.SafeLoader):
    """Safe YAML loader that also refuses duplicated keys instead of keeping the last one."""

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        keys = [self.construct_object(key, deep=True) for key, _ in node.value]
        duplicates = sorted({str(key) for key in keys if keys.count(key) > 1})
        if duplicates:
            raise ConfigurationError(f"clé dupliquée : {', '.join(duplicates)}")
        return super().construct_mapping(node, deep)


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ConfigurationError("clé dupliquée dans le fichier JSON")
    return result


def read_config(path: Path) -> dict[str, Any]:
    """Read a YAML or JSON file whose root is a mapping."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"{path} : lecture impossible ({error})") from error
    try:
        if path.suffix.lower() == ".json":
            data = json.loads(text, object_pairs_hook=_reject_duplicates)
        else:
            data = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - derives from SafeLoader
    except ConfigurationError as error:
        raise ConfigurationError(f"{path} : {error}") from error
    except (yaml.YAMLError, json.JSONDecodeError) as error:
        raise ConfigurationError(f"{path} : syntaxe invalide ({error})") from error
    return dict(as_mapping(data, str(path)))


def as_mapping(data: object, where: str) -> Mapping[str, Any]:
    """Check that ``data`` is a mapping with string keys."""
    if not isinstance(data, Mapping) or not all(isinstance(key, str) for key in data):
        raise ConfigurationError(f"{where} : dictionnaire attendu, reçu {type(data).__name__}")
    return data


def check_keys(
    data: Mapping[str, Any],
    where: str,
    *,
    required: Collection[str],
    optional: Collection[str] = (),
) -> None:
    """Refuse missing keys and unknown keys: a typo must never be ignored silently."""
    missing = sorted(set(required) - set(data))
    if missing:
        raise ConfigurationError(f"{where} : champ manquant : {', '.join(missing)}")
    unknown = sorted(set(data) - set(required) - set(optional))
    if unknown:
        raise ConfigurationError(f"{where} : champ inconnu : {', '.join(unknown)}")


def _bundled_directory(kind: ResourceKind) -> Path:
    return Path(str(resources.files("chrono"))) / "configs" / kind


def list_bundled(kind: ResourceKind) -> list[str]:
    """Identifiers of the resources of one kind delivered with the package."""
    return sorted(path.stem for path in _bundled_directory(kind).glob("*.yaml"))


def resolve_resource(reference: str | Path, kind: ResourceKind) -> Path:
    """Find a configuration file from a bundled identifier or from a path."""
    if str(reference) in list_bundled(kind):
        return _bundled_directory(kind) / f"{reference}.yaml"
    path = Path(reference)
    if path.suffix.lower() in _SUFFIXES and path.is_file():
        return path
    raise ResourceNotFoundError(
        f"« {reference} » introuvable. Disponibles : {', '.join(list_bundled(kind))}, "
        f"ou un chemin vers un fichier {', '.join(_SUFFIXES)}."
    )
