"""Contract for application integrations."""

from __future__ import annotations

from abc import ABC, abstractmethod
import os
from pathlib import Path
import tempfile

from chromia.core.theme import Theme


class Integration(ABC):
    id: str
    display_name: str

    @abstractmethod
    def render(self, theme: Theme) -> dict[Path, str]:
        """Return generated file paths and contents. Paths must be Chromia-owned."""

    def activate(self) -> str | None:
        """Optionally reload the application after generated files are written."""

    def should_activate(self, theme: Theme) -> bool:
        """Whether this integration should activate for this theme."""
        return self.is_enabled()

    @abstractmethod
    def setup(self) -> Path:
        """Add a managed import to the existing application config, preserving its content."""

    @abstractmethod
    def disable(self) -> Path:
        """Remove only the managed import block, preserving all other config content."""

    def generated_paths(self) -> tuple[Path, ...]:
        """Return Chromia-owned files that reset may remove."""
        return ()

    def is_enabled(self) -> bool:
        """Whether the application's config contains this integration's managed hook."""
        config_path = getattr(self, "config_path", None)
        if config_path is None or not config_path.is_file():
            return False
        return f"Chromia integration: {self.id}" in config_path.read_text(encoding="utf-8")

    def setup_paths(self) -> tuple[Path, ...]:
        config_path = getattr(self, "config_path", None)
        return (config_path,) if config_path is not None else ()


def add_managed_import(config_path: Path, marker: str, statement: str, *, prepend: bool = False) -> bool:
    """Append an integration import block once; never replace existing config content."""
    if not config_path.is_file():
        raise FileNotFoundError(f"configuration file not found: {config_path}")
    target_path = config_path.resolve()
    content = target_path.read_text(encoding="utf-8")
    if marker in content:
        return False
    closing = marker.replace(">>>", "<<<")
    block = f"{marker}\n{statement}\n{closing}\n"
    updated = block + ("\n" if content else "") + content if prepend else (
        content + ("" if not content or content.endswith("\n") else "\n")
        + f"\n{block}"
    )
    mode = target_path.stat().st_mode
    fd, temporary = tempfile.mkstemp(prefix=f".{target_path.name}.", dir=target_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target_path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return True


def remove_managed_import(config_path: Path, marker: str) -> bool:
    """Remove one Chromia-owned marker block without changing surrounding config."""
    target_path = config_path.resolve()
    content = target_path.read_text(encoding="utf-8")
    updated = without_managed_block(content, marker, config_path)
    if updated == content:
        return False
    mode = target_path.stat().st_mode
    fd, temporary = tempfile.mkstemp(prefix=f".{target_path.name}.", dir=target_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(updated)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target_path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
    return True


def without_managed_block(content: str, marker: str, source: Path) -> str:
    """Return config text without a marked block, preserving all other bytes/lines."""
    closing = marker.replace(">>>", "<<<")
    lines = content.splitlines(keepends=True)
    start = next((i for i, line in enumerate(lines) if line.rstrip("\r\n") == marker), None)
    if start is None:
        return content
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].rstrip("\r\n") == closing), None)
    if end is None:
        raise ValueError(f"incomplete Chromia integration block in {source}; remove it manually")
    return "".join(lines[:start] + lines[end + 1:])


def atomic_write_text(path: Path, content: str, *, mode: int | None = None) -> None:
    """Atomically write text while preserving an existing file's permissions."""
    target_path = path.resolve()
    target_path.parent.mkdir(parents=True, exist_ok=True)
    if mode is None:
        mode = target_path.stat().st_mode if target_path.exists() else 0o644
    fd, temporary = tempfile.mkstemp(prefix=f".{target_path.name}.", dir=target_path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, target_path)
    except Exception:
        try:
            os.unlink(temporary)
        except OSError:
            pass
        raise
