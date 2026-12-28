"""Printing shared by the commands."""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from pathlib import Path


def format_lap_time(seconds: float) -> str:
    """Usual notation, ``1:23.456``."""
    minutes, milliseconds = divmod(round(seconds * 1000), 60_000)
    return f"{minutes}:{milliseconds / 1000:06.3f}"


def print_table(header: list[str], rows: list[list[str]]) -> None:
    widths = [max(map(len, column)) for column in zip(header, *rows, strict=True)]
    for row in [header, ["-" * width for width in widths], *rows]:
        print(
            "  ".join(cell.ljust(width) for cell, width in zip(row, widths, strict=True)).rstrip()
        )


def print_end(
    options: argparse.Namespace, warnings: Sequence[str], export: Callable[[Path], object]
) -> None:
    """Warnings, then the export if a directory was given."""
    for warning in warnings:
        print(f"Avertissement : {warning}")
    if options.output:
        export(options.output)
        print(f"\nExport : {options.output}")
