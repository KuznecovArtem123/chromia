"""Palette parsing and validation."""

from __future__ import annotations

import re
from dataclasses import dataclass

_HEX_COLOR = re.compile(r"^#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


@dataclass(frozen=True)
class Palette:
    colors: dict[str, str]

    @classmethod
    def from_mapping(cls, value: object) -> "Palette":
        if not isinstance(value, dict) or not value:
            raise ValueError("palette must be a non-empty object of color names and hex values")
        colors: dict[str, str] = {}
        for name, color in value.items():
            if not isinstance(name, str) or not name.strip():
                raise ValueError("palette color names must be non-empty strings")
            if not isinstance(color, str) or not _HEX_COLOR.fullmatch(color):
                raise ValueError(f"palette color {name!r} must be #RRGGBB or #RRGGBBAA")
            colors[name] = color.upper()
        return cls(colors)

    def __getitem__(self, name: str) -> str:
        return self.colors[name]
