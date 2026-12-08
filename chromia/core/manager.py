"""Theme discovery and transactional activation."""

from __future__ import annotations

import json
import os
import shutil
import tempfile
from pathlib import Path

from chromia.core.theme import Theme
from chromia.integrations.registry import IntegrationRegistry


class ThemeManager:
    def __init__(self, theme_dirs: list[Path], config_dir: Path, state_dir: Path,
                 registry: IntegrationRegistry | None = None) -> None:
        self.theme_dirs = theme_dirs
        self.config_dir = config_dir
        self.state_dir = state_dir
        self.registry = registry or IntegrationRegistry()
        self.settings_path = config_dir / "config.json"
        self.active_path = state_dir / "active-theme.json"
        self.activation_warnings: list[str] = []

    def list_themes(self) -> list[Theme]:
        found: dict[str, Theme] = {}
        errors: list[str] = []
        for directory in self.theme_dirs:
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*/theme.json")):
                try:
                    theme = Theme.from_file(path)
                    found.setdefault(theme.id, theme)
                except ValueError as exc:
                    errors.append(str(exc))
        if errors and not found:
            raise ValueError("no valid themes found: " + "; ".join(errors))
        return sorted(found.values(), key=lambda theme: theme.name.casefold())

    def get_theme(self, theme_id: str) -> Theme:
        for theme in self.list_themes():
            if theme.id == theme_id:
                return theme
        raise ValueError(f"theme not found: {theme_id}")

    def delete_user_theme(self, theme_id: str) -> Theme:
        """Delete a theme only when its source is inside Chromia's user theme directory."""
        theme = self.get_theme(theme_id)
        user_root = self.theme_dirs[-1].expanduser().resolve()
        expected_dir = (user_root / theme_id).resolve()
        source = theme.source.resolve() if theme.source else None
        if source is None or source != expected_dir / "theme.json" or not source.is_relative_to(user_root):
            raise ValueError(f"cannot delete built-in theme: {theme_id}")
        if self.active_theme_id() == theme_id:
            raise ValueError("apply another theme before deleting the active theme")
        shutil.rmtree(expected_dir)
        return theme

    def active_theme_id(self) -> str | None:
        try:
            data = json.loads(self.active_path.read_text(encoding="utf-8"))
            return data.get("id") if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    @staticmethod
    def _atomic_write(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(content)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        except Exception:
            try:
                os.unlink(temporary)
            except OSError:
                pass
            raise

    def apply(self, theme_id: str, integration_ids: list[str] | None = None) -> Theme:
        theme = self.get_theme(theme_id)
        selected = self.registry.all() if integration_ids is None else tuple(
            self.registry.get(item) for item in integration_ids
        )
        if any(item is None for item in selected):
            missing = [item for item in integration_ids or [] if self.registry.get(item) is None]
            raise ValueError("unknown integrations: " + ", ".join(missing))
        outputs: dict[Path, str] = {}
        generated_root = (self.config_dir / "generated").resolve()
        for integration in selected:
            assert integration is not None
            rendered = integration.render(theme)
            for path, content in rendered.items():
                resolved = path.resolve()
                if not resolved.is_relative_to(generated_root):
                    raise ValueError(
                        f"integration {integration.id!r} attempted to write outside {generated_root}: {path}"
                    )
                if resolved in outputs:
                    raise ValueError(f"multiple integrations generated the same file: {resolved}")
                outputs[resolved] = content
        # Render everything before changing disk, then atomically replace each generated file.
        for path, content in outputs.items():
            self._atomic_write(path, content)
        self._atomic_write(self.active_path, json.dumps(
            {"id": theme.id, "name": theme.name}, ensure_ascii=False, indent=2
        ) + "\n")
        self.activation_warnings = []
        for integration in selected:
            assert integration is not None
            if not integration.should_activate(theme):
                continue
            try:
                warning = integration.activate()
            except OSError as exc:
                warning = str(exc)
            if warning:
                self.activation_warnings.append(f"{integration.display_name}: {warning}")
        return theme

    def reset(self) -> list[str]:
        """Undo managed integration changes and clear Chromia's active theme state."""
        actions: list[str] = []
        warnings: list[str] = []
        reset_failed = False
        generated_root = (self.config_dir / "generated").resolve()
        for integration in self.registry.all():
            disabled = False
            try:
                config_path = integration.disable()
                actions.append(f"Restored/disconnected {integration.display_name}: {config_path}")
                disabled = True
            except (OSError, ValueError) as exc:
                warnings.append(f"{integration.display_name}: {exc}")
                reset_failed = True
            if not disabled:
                continue
            for path in integration.generated_paths():
                resolved = path.resolve()
                if not resolved.is_relative_to(generated_root):
                    warnings.append(f"Refused to remove generated file outside {generated_root}: {path}")
                    reset_failed = True
                    continue
                try:
                    resolved.unlink()
                    actions.append(f"Removed generated file: {resolved}")
                except FileNotFoundError:
                    pass
                except OSError as exc:
                    warnings.append(f"Could not remove {resolved}: {exc}")
                    reset_failed = True
            try:
                warning = integration.activate()
                if warning:
                    warnings.append(f"{integration.display_name}: {warning}")
            except OSError as exc:
                warnings.append(f"{integration.display_name}: {exc}")
        if not reset_failed:
            try:
                self.active_path.unlink()
                actions.append(f"Cleared active theme: {self.active_path}")
            except FileNotFoundError:
                pass
            except OSError as exc:
                warnings.append(f"Could not clear active theme: {exc}")
        else:
            warnings.append("Active theme state was kept because one or more integrations could not be reset.")
        if generated_root.is_dir():
            for directory in sorted(generated_root.rglob("*"), key=lambda p: len(p.parts), reverse=True):
                if directory.is_dir():
                    try:
                        directory.rmdir()
                    except OSError:
                        pass
            try:
                generated_root.rmdir()
            except OSError:
                pass
        self.activation_warnings = warnings
        return actions
