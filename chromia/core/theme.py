"""Theme model and JSON loading."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from chromia.core.palette import Palette

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    description: str
    author: str
    variant: str
    palette: Palette
    integrations: dict[str, dict[str, Any]] = field(default_factory=dict)
    source: Path | None = None
    wallpaper: Path | None = None

    @classmethod
    def from_file(cls, path: Path) -> "Theme":
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read theme {path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("theme document must be a JSON object")
        theme_id = raw.get("id")
        name = raw.get("name")
        if not isinstance(theme_id, str) or not _SLUG.fullmatch(theme_id):
            raise ValueError("id must be a lowercase slug (for example, 'tokyo-night')")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name must be a non-empty string")
        description = raw.get("description", "")
        author = raw.get("author", "")
        variant = raw.get("variant", "dark")
        integrations = raw.get("integrations", {})
        wallpaper_value = raw.get("wallpaper")
        if not all(isinstance(v, str) for v in (description, author, variant)):
            raise ValueError("description, author and variant must be strings")
        if not isinstance(integrations, dict) or not all(
            isinstance(k, str) and isinstance(v, dict) for k, v in integrations.items()
        ):
            raise ValueError("integrations must be an object mapping integration ids to objects")
        wallpaper: Path | None = None
        if wallpaper_value is not None:
            if not isinstance(wallpaper_value, str) or not wallpaper_value.strip():
                raise ValueError("wallpaper must be a non-empty path string when specified")
            wallpaper = Path(wallpaper_value).expanduser()
            if not wallpaper.is_absolute():
                wallpaper = path.parent / wallpaper
            wallpaper = wallpaper.resolve()
        return cls(theme_id, name.strip(), description, author, variant,
                   Palette.from_mapping(raw.get("palette")), integrations, path, wallpaper)
