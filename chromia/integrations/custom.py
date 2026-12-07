"""User-authored declarative integrations from JSON manifests and Jinja templates."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

from jinja2 import TemplateError

from chromia.core.compiler import ThemeCompiler
from chromia.core.theme import Theme
from chromia.integrations.base import Integration, add_managed_import, atomic_write_text, remove_managed_import

_SLUG = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_COMMENT_PREFIXES = {"#", "//", "--", "/*"}


def _relative_path(root: Path, value: object, label: str) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{label} must be a non-empty relative path")
    candidate = Path(value)
    if candidate.is_absolute() or ".." in candidate.parts:
        raise ValueError(f"{label} must stay inside its allowed directory: {value!r}")
    resolved = (root / candidate).resolve()
    if not resolved.is_relative_to(root.resolve()):
        raise ValueError(f"{label} resolves outside its allowed directory: {value!r}")
    return resolved


class CustomIntegration(Integration):
    """Integration pack that renders templates without importing user Python code."""

    def __init__(self, manifest_path: Path, config_home: Path, generated_root: Path) -> None:
        self.manifest_path = manifest_path.resolve()
        self.root = self.manifest_path.parent.resolve()
        try:
            manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"cannot read integration manifest {manifest_path}: {exc}") from exc
        if not isinstance(manifest, dict):
            raise ValueError("integration manifest must be a JSON object")
        if type(manifest.get("api_version")) is not int or manifest.get("api_version") != 1:
            raise ValueError("api_version must be 1")
        integration_id = manifest.get("id")
        name = manifest.get("name")
        if not isinstance(integration_id, str) or not _SLUG.fullmatch(integration_id):
            raise ValueError("id must be a lowercase slug, for example 'kitty-fish'")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("name must be a non-empty string")
        self.id = integration_id
        self.display_name = name.strip()
        self.description = manifest.get("description", "")
        if not isinstance(self.description, str):
            raise ValueError("description must be a string")
        self.config_home = config_home.resolve()
        self.generated_root = (generated_root / self.id).resolve()
        if not self.generated_root.is_relative_to(generated_root.resolve()):
            raise ValueError("integration id resolves outside the generated directory")
        self.compiler = ThemeCompiler()

        raw_outputs = manifest.get("outputs")
        if not isinstance(raw_outputs, list) or not raw_outputs:
            raise ValueError("outputs must be a non-empty array")
        self.outputs: list[dict[str, Any]] = []
        self._outputs_by_id: dict[str, dict[str, Any]] = {}
        output_paths: set[Path] = set()
        for raw in raw_outputs:
            if not isinstance(raw, dict):
                raise ValueError("each output must be an object")
            output_id = raw.get("id")
            if not isinstance(output_id, str) or not _SLUG.fullmatch(output_id):
                raise ValueError("each output id must be a lowercase slug")
            if output_id in self._outputs_by_id:
                raise ValueError(f"duplicate output id: {output_id}")
            template_path = _relative_path(self.root, raw.get("template"), "template")
            if not template_path.is_file():
                raise ValueError(f"template not found: {template_path}")
            relative_output = raw.get("path")
            output_path = _relative_path(self.generated_root, relative_output, "output path")
            if output_path in output_paths:
                raise ValueError(f"multiple outputs target the same generated path: {relative_output!r}")
            output_paths.add(output_path)
            placeholder = raw.get("placeholder", "")
            if not isinstance(placeholder, str):
                raise ValueError(f"placeholder for output {output_id!r} must be a string")
            spec = {
                "id": output_id,
                "template_path": template_path,
                "path": output_path,
                "placeholder": placeholder,
                "reload": raw.get("reload"),
            }
            reload_argv = spec["reload"]
            if reload_argv is not None and (
                not isinstance(reload_argv, list)
                or not reload_argv
                or not all(isinstance(arg, str) and arg for arg in reload_argv)
            ):
                raise ValueError(f"reload for output {output_id!r} must be a non-empty argv array")
            self.outputs.append(spec)
            self._outputs_by_id[output_id] = spec

        raw_setup = manifest.get("setup", [])
        if not isinstance(raw_setup, list):
            raise ValueError("setup must be an array")
        self._setup_hooks: list[dict[str, Any]] = []
        for index, raw in enumerate(raw_setup):
            if not isinstance(raw, dict):
                raise ValueError("each setup hook must be an object")
            output_id = raw.get("output")
            if output_id not in self._outputs_by_id:
                raise ValueError(f"setup hook {index} references an unknown output: {output_id!r}")
            target = _relative_path(self.config_home, raw.get("target"), "setup target")
            line = raw.get("line")
            position = raw.get("position", "append")
            comment = raw.get("comment", "#")
            if not isinstance(line, str) or "{file}" not in line:
                raise ValueError(f"setup hook {index} line must contain the {{file}} placeholder")
            if "\n" in line or "\r" in line:
                raise ValueError(f"setup hook {index} line must contain exactly one config line")
            if position not in {"append", "prepend"}:
                raise ValueError(f"setup hook {index} position must be 'append' or 'prepend'")
            if comment not in _COMMENT_PREFIXES:
                raise ValueError(f"setup hook {index} comment must be one of {sorted(_COMMENT_PREFIXES)}")
            marker_name = f"{self.id}/{output_id}"
            if comment == "/*":
                marker = f"/* >>> Chromia integration: {marker_name} */"
            else:
                marker = f"{comment} >>> Chromia integration: {marker_name}"
            hook = {
                "output": output_id,
                "target": target,
                "line": line,
                "position": position,
                "marker": marker,
            }
            self._setup_hooks.append(hook)

        self._latest_files: dict[str, str] = {}
        self._latest_theme: Theme | None = None
        self._last_setup_paths: tuple[Path, ...] = ()

    def render(self, theme: Theme) -> dict[Path, str]:
        rendered: dict[Path, str] = {}
        self._latest_files = {}
        self._latest_theme = theme
        for output in self.outputs:
            try:
                template = output["template_path"].read_text(encoding="utf-8")
                content = self.compiler.render(template, theme)
            except (OSError, UnicodeError, TemplateError) as exc:
                raise ValueError(f"failed to render {self.id}/{output['id']}: {exc}") from exc
            path = output["path"]
            rendered[path] = content
            self._latest_files[output["id"]] = str(path)
        return rendered

    def setup(self) -> Path:
        missing_targets = [hook["target"] for hook in self._setup_hooks if not hook["target"].is_file()]
        if missing_targets:
            raise FileNotFoundError(
                "integration config target not found: " + ", ".join(str(path) for path in missing_targets)
            )
        setup_paths: list[Path] = []
        for output in self.outputs:
            if not output["path"].is_file():
                atomic_write_text(output["path"], output["placeholder"])
        for hook in self._setup_hooks:
            target = hook["target"]
            if not target.is_file():
                raise FileNotFoundError(f"integration config target not found: {target}")
            output_path = self._outputs_by_id[hook["output"]]["path"]
            try:
                line = hook["line"].format(file=output_path)
            except (KeyError, ValueError) as exc:
                raise ValueError(f"invalid include line in {self.id}: {exc}") from exc
            add_managed_import(target, hook["marker"], line, prepend=hook["position"] == "prepend")
            if target not in setup_paths:
                setup_paths.append(target)
        self._last_setup_paths = tuple(setup_paths)
        return setup_paths[0] if setup_paths else self.manifest_path

    def setup_paths(self) -> tuple[Path, ...]:
        return self._last_setup_paths or tuple(dict.fromkeys(hook["target"] for hook in self._setup_hooks))

    def disable(self) -> Path:
        paths: list[Path] = []
        for hook in self._setup_hooks:
            target = hook["target"]
            if target.is_file():
                remove_managed_import(target, hook["marker"])
            if target not in paths:
                paths.append(target)
        self._last_setup_paths = tuple(paths)
        return paths[0] if paths else self.manifest_path

    def generated_paths(self) -> tuple[Path, ...]:
        return tuple(output["path"] for output in self.outputs)

    def is_enabled(self) -> bool:
        return not self._setup_hooks or all(
            hook["target"].is_file()
            and hook["marker"] in hook["target"].read_text(encoding="utf-8")
            for hook in self._setup_hooks
        )

    def activate(self) -> str | None:
        if not self._latest_theme:
            return None
        warnings: list[str] = []
        for output in self.outputs:
            argv = output["reload"]
            if argv is None:
                continue
            values = {**self._latest_files, "file": self._latest_files[output["id"]],
                      "theme_id": self._latest_theme.id,
                      "theme_name": self._latest_theme.name}
            try:
                command = [arg.format_map(values) for arg in argv]
                result = subprocess.run(command, check=False, timeout=8, capture_output=True, text=True)
            except (KeyError, ValueError) as exc:
                warnings.append(f"{output['id']}: invalid reload placeholder: {exc}")
                continue
            except FileNotFoundError:
                warnings.append(f"{output['id']}: reload executable not found: {argv[0]}")
                continue
            except subprocess.TimeoutExpired:
                warnings.append(f"{output['id']}: reload timed out")
                continue
            if result.returncode:
                detail = (result.stderr or result.stdout).strip()
                warnings.append(f"{output['id']}: reload failed{': ' + detail if detail else ''}")
        return "; ".join(warnings) if warnings else None
