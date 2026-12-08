"""Generate Chromia palettes from wallpapers with Matugen."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from chromia.core.palette import Palette


def palette_from_wallpaper(image: Path, variant: str = "dark") -> dict[str, str]:
    if variant not in {"dark", "light"}:
        raise ValueError("variant must be 'dark' or 'light'")
    image = image.expanduser().resolve()
    if not image.is_file():
        raise ValueError(f"wallpaper file not found: {image}")
    executable = shutil.which("matugen")
    if executable is None:
        raise ValueError("Matugen was not found. Install Matugen and try again.")
    try:
        version_result = subprocess.run(
            [executable, "--version"], capture_output=True, text=True, timeout=10, check=False,
        )
        version_match = re.search(r"\b(\d+)\.", version_result.stdout + version_result.stderr)
        major_version = int(version_match.group(1)) if version_match else 0
        arguments = [executable, "image", str(image), "--mode", variant]
        if major_version >= 4:
            # Matugen 4 introduced both an interactive source-color picker and a new JSON schema.
            arguments.extend(["--source-color-index", "0"])
        arguments.extend(["--dry-run", "--json", "hex"])
        if major_version >= 4:
            arguments.append("--old-json-output")
        result = subprocess.run(
            arguments,
            capture_output=True, text=True, timeout=60, check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ValueError("Matugen did not finish within 60 seconds") from exc
    if result.returncode:
        detail = result.stderr.strip() or result.stdout.strip() or f"exit status {result.returncode}"
        raise ValueError(f"Matugen failed: {detail}")
    try:
        document = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Matugen returned invalid JSON: {exc}") from exc
    def find_roles(value: object) -> dict[str, object] | None:
        if not isinstance(value, dict):
            return None
        if "primary" in value and ("background" in value or "surface" in value):
            return value
        # Matugen versions may emit role-first JSON (colors.primary.dark.hex) instead
        # of scheme-first JSON (colors.dark.primary). Prefer the requested variant.
        nested_values = list(value.values())
        if variant in value:
            nested_values = [value[variant], *(item for key, item in value.items() if key != variant)]
        for nested in nested_values:
            result = find_roles(nested)
            if result is not None:
                return result
        return None

    roles = find_roles(document)
    if roles is None:
        top_keys = ", ".join(map(str, document.keys())) if isinstance(document, dict) else type(document).__name__
        raise ValueError(
            "Matugen JSON did not contain recognizable Material color roles "
            f"(primary and background/surface). Top-level keys: {top_keys}"
        )

    def pick(*names: str, fallback: str | None = None) -> str:
        for name in names:
            value = roles.get(name)
            if isinstance(value, str):
                return value
            if isinstance(value, dict):
                for key in (variant, "default", "hex", "color"):
                    nested = value.get(key)
                    if isinstance(nested, str):
                        return nested
                    if isinstance(nested, dict):
                        for color_key in ("hex", "color", "default"):
                            color = nested.get(color_key)
                            if isinstance(color, str):
                                return color
        if fallback is not None:
            return fallback
        raise ValueError(f"Matugen output is missing color role: {names[0]}")

    primary = pick("primary")
    secondary = pick("secondary", fallback=primary)
    tertiary = pick("tertiary", fallback=secondary)
    surface = pick("surface", "background")
    text = pick("on_background", "on_surface")
    palette = {
        "background": pick("background", "surface"),
        "surface": surface,
        "surface0": pick("surface_variant", fallback=surface),
        "surface1": pick("outline_variant", fallback=surface),
        "text": text,
        "foreground": text,
        "muted": pick("on_surface_variant", fallback=text),
        "red": pick("error"),
        "peach": tertiary,
        "yellow": secondary,
        "green": pick("tertiary", fallback=primary),
        "teal": secondary,
        "blue": primary,
        "cyan": secondary,
        "lavender": pick("primary_container", fallback=primary),
        "mauve": tertiary,
        "purple": tertiary,
        "outline": pick("outline", fallback=secondary),
    }
    return Palette.from_mapping(palette).colors
