"""Chromia CLI."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import re

import typer

from chromia import __version__
from chromia.core.manager import ThemeManager
from chromia.core.theme import Theme
from chromia.core.wallpaper import palette_from_wallpaper
from chromia.integrations.registry import default_registry

app = typer.Typer(help="Manage Linux desktop themes.", no_args_is_help=True)
theme_app = typer.Typer(help="Browse and apply themes.", no_args_is_help=True)
app.add_typer(theme_app, name="theme")


def manager() -> ThemeManager:
    xdg_config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")).expanduser()
    xdg_state_home = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")).expanduser()
    chromia_config = xdg_config_home / "chromia"
    chromia_state = xdg_state_home / "chromia"
    registry = default_registry(xdg_config_home, chromia_config / "generated", chromia_state)
    return ThemeManager([Path(__file__).resolve().parents[2] / "themes",
                         chromia_config / "themes"], chromia_config, chromia_state, registry)


@app.callback()
def main(version: bool = typer.Option(False, "--version", help="Show version and exit.")) -> None:
    if version:
        typer.echo(f"Chromia {__version__}")
        raise typer.Exit()


@app.command("version")
def show_version() -> None:
    """Show Chromia version."""
    typer.echo(f"Chromia {__version__}")


@theme_app.command("list")
def list_themes(as_json: bool = typer.Option(False, "--json", help="Print theme data as JSON.")) -> None:
    """List installed themes."""
    instance = manager()
    try:
        themes = instance.list_themes()
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    active = instance.active_theme_id()
    if as_json:
        user_root = instance.theme_dirs[-1].expanduser().resolve()
        typer.echo(json.dumps([
            {
                "id": item.id,
                "name": item.name,
                "description": item.description,
                "author": item.author,
                "variant": item.variant,
                "palette": item.palette.colors,
                "wallpaper": str(item.wallpaper) if item.wallpaper else None,
                "wallpaper_url": item.wallpaper.as_uri() if item.wallpaper else None,
                "wallpaper_exists": bool(item.wallpaper and item.wallpaper.is_file()),
                "active": item.id == active,
                "user_theme": bool(item.source and item.source.resolve().is_relative_to(user_root)),
            }
            for item in themes
        ], ensure_ascii=False))
        return
    if not themes:
        typer.echo("No themes found.")
        return
    for item in themes:
        marker = " *" if item.id == active else ""
        typer.echo(f"{item.id}{marker}\t{item.name}\t{item.variant}")


@theme_app.command("show")
def show_theme(theme_id: str, as_json: bool = typer.Option(False, "--json", help="Print theme data as JSON.")) -> None:
    """Show theme details and palette."""
    try:
        item = manager().get_theme(theme_id)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps({
            "id": item.id,
            "name": item.name,
            "description": item.description,
            "author": item.author,
            "variant": item.variant,
            "palette": item.palette.colors,
            "wallpaper": str(item.wallpaper) if item.wallpaper else None,
            "wallpaper_url": item.wallpaper.as_uri() if item.wallpaper else None,
            "wallpaper_exists": bool(item.wallpaper and item.wallpaper.is_file()),
        }, ensure_ascii=False))
        return
    typer.echo(f"{item.name} ({item.id}) — {item.variant}")
    if item.description:
        typer.echo(item.description)
    if item.wallpaper:
        typer.echo(f"Wallpaper: {item.wallpaper}")
    for name, color in item.palette.colors.items():
        typer.echo(f"{name:16} {color}")


@theme_app.command("delete")
def delete_theme(
    theme_id: str,
    as_json: bool = typer.Option(False, "--json", help="Print the deleted theme as JSON."),
) -> None:
    """Delete a user-installed theme; bundled themes and the active theme are protected."""
    try:
        item = manager().delete_user_theme(theme_id)
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    result = {"id": item.id, "name": item.name}
    if as_json:
        typer.echo(json.dumps(result, ensure_ascii=False))
    else:
        typer.echo(f"Deleted {item.name} ({item.id}).")


@theme_app.command("palette-from-wallpaper")
def show_wallpaper_palette(
    wallpaper: Path,
    variant: str = typer.Option("dark", "--variant", help="Palette variant: dark or light."),
    as_json: bool = typer.Option(False, "--json", help="Print the generated palette as JSON."),
) -> None:
    """Generate a dark or light palette from an image using Matugen, without saving a theme."""
    try:
        palette = palette_from_wallpaper(wallpaper, variant)
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps({"palette": palette}, ensure_ascii=False))
    else:
        for name, color in palette.items():
            typer.echo(f"{name:16} {color}")


@theme_app.command("create-from-wallpaper")
def create_from_wallpaper(
    wallpaper: Path,
    theme_id: str = typer.Option(..., "--id", help="New theme id (lowercase slug)."),
    name: str = typer.Option(..., "--name", help="Display name for the theme."),
    variant: str = typer.Option("dark", "--variant", help="Palette variant: dark or light."),
    as_json: bool = typer.Option(False, "--json", help="Print the created theme as JSON."),
) -> None:
    """Create a user theme and keep a copy of its wallpaper in the theme folder."""
    instance = manager()
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", theme_id):
        typer.echo("theme id must be a lowercase slug (for example, 'misty-mountains')", err=True)
        raise typer.Exit(1)
    if not name.strip():
        typer.echo("theme name must not be empty", err=True)
        raise typer.Exit(1)
    try:
        palette = palette_from_wallpaper(wallpaper, variant)
        source_wallpaper = wallpaper.expanduser().resolve()
        theme_dir = instance.theme_dirs[-1] / theme_id
        theme_path = theme_dir / "theme.json"
        if theme_path.exists() or any(item.id == theme_id for item in instance.list_themes()):
            raise ValueError(f"theme already exists: {theme_id}")
        theme_dir.parent.mkdir(parents=True, exist_ok=True)
        theme_dir.mkdir(parents=True, exist_ok=False)
        wallpaper_dir = theme_dir / "wallpapers"
        wallpaper_dir.mkdir()
        suffix = source_wallpaper.suffix.lower() or ".img"
        stored_wallpaper = wallpaper_dir / f"wallpaper{suffix}"
        temporary_wallpaper = wallpaper_dir / f".wallpaper{suffix}.tmp"
        try:
            shutil.copy2(source_wallpaper, temporary_wallpaper)
            os.replace(temporary_wallpaper, stored_wallpaper)
            document = {
                "id": theme_id,
                "name": name.strip(),
                "description": "Colors generated from a wallpaper with Matugen.",
                "author": "Chromia",
                "variant": variant,
                "wallpaper": f"wallpapers/{stored_wallpaper.name}",
                "palette": palette,
            }
            # Validate the exact document before exposing it to theme discovery.
            temporary_json = theme_dir / ".theme.json.validate"
            temporary_json.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")
            Theme.from_file(temporary_json)
            temporary_json.unlink()
            instance._atomic_write(theme_path, json.dumps(document, ensure_ascii=False, indent=2) + "\n")
        except Exception:
            shutil.rmtree(theme_dir, ignore_errors=True)
            raise
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps({
            **document,
            "wallpaper": str(stored_wallpaper),
            "wallpaper_url": stored_wallpaper.as_uri(),
            "wallpaper_exists": True,
        }, ensure_ascii=False))
    else:
        typer.echo(f"Created {name.strip()} ({theme_id}) from {source_wallpaper}.")


@theme_app.command("apply")
def apply_theme(theme_id: str, as_json: bool = typer.Option(False, "--json", help="Print result as JSON.")) -> None:
    """Set the active theme and apply registered integrations."""
    try:
        instance = manager()
        item = instance.apply(theme_id)
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    if as_json:
        typer.echo(json.dumps({
            "id": item.id,
            "name": item.name,
            "warnings": instance.activation_warnings,
            "needs_setup": [
                integration.id for integration in instance.registry.all()
                if not integration.is_enabled()
                and (integration.id != "hyprpaper" or item.wallpaper is not None)
            ],
        }, ensure_ascii=False))
        return
    typer.echo(f"Applied {item.name}.")
    for warning in instance.activation_warnings:
        typer.echo(f"Warning: {warning}", err=True)
    for integration_id, error in instance.registry.load_errors.items():
        typer.echo(f"Skipped invalid integration {integration_id}: {error}", err=True)
    for integration in instance.registry.all():
        if not integration.is_enabled():
            if integration.id == "hyprpaper" and item.wallpaper is None:
                continue
            if integration.id == "hyprpaper":
                typer.echo(
                    "Hyprpaper: wallpaper applied for this session; run `chromia integration setup hyprpaper` "
                    "to restore it when Hyprpaper starts."
                )
                continue
            typer.echo(
                f"{integration.display_name}: generated files, but not connected; "
                f"run `chromia integration setup {integration.id}`."
            )


@app.command("gui")
def launch_gui() -> None:
    """Open the Quickshell theme manager interface."""
    quickshell = shutil.which("qs") or shutil.which("quickshell")
    if quickshell is None:
        typer.echo("Quickshell was not found. Install Quickshell, then run `chromia gui` again.", err=True)
        raise typer.Exit(1)
    qml_path = Path(__file__).resolve().parents[1] / "gui" / "shell.qml"
    if not qml_path.is_file():
        typer.echo(f"Chromia GUI files are missing: {qml_path}", err=True)
        raise typer.Exit(1)
    environment = os.environ.copy()
    user_bin = str(Path.home() / ".local" / "bin")
    environment["PATH"] = user_bin + os.pathsep + environment.get("PATH", "")
    result = subprocess.run([quickshell, "--path", str(qml_path)], env=environment, check=False)
    raise typer.Exit(result.returncode)


@app.command("status")
def status() -> None:
    """Show current theme."""
    active = manager().active_theme_id()
    typer.echo(f"Active theme: {active or 'none'}")


@app.command("reset")
def reset(yes: bool = typer.Option(False, "--yes", "-y", help="Do not ask for confirmation.")) -> None:
    """Restore application backups and remove Chromia-generated theme files."""
    if not yes and not typer.confirm(
        "Restore backed-up configs, disconnect integrations, and clear the active theme?"
    ):
        typer.echo("Reset cancelled.")
        raise typer.Exit()
    instance = manager()
    actions = instance.reset()
    if actions:
        for action in actions:
            typer.echo(action)
    else:
        typer.echo("No Chromia changes to reset.")
    for warning in instance.activation_warnings:
        typer.echo(f"Warning: {warning}", err=True)
    typer.echo("User config backups were kept.")


integration_app = typer.Typer(help="Configure desktop application integrations.", no_args_is_help=True)
app.add_typer(integration_app, name="integration")


@integration_app.command("list")
def list_integrations() -> None:
    """Show available integrations and whether their import is configured."""
    instance = manager()
    for integration in instance.registry.all():
        enabled = integration.is_enabled()
        typer.echo(f"{integration.id}\t{integration.display_name}\t{'enabled' if enabled else 'needs setup'}")
    for integration_id, error in instance.registry.load_errors.items():
        typer.echo(f"{integration_id}\tinvalid\t{error}", err=True)


@integration_app.command("setup")
def setup_integration(integration_id: str) -> None:
    """Add Chromia's import to an existing application config, preserving its contents."""
    instance = manager()
    integration = instance.registry.get(integration_id)
    if integration is None:
        error = instance.registry.load_errors.get(integration_id)
        typer.echo(error or f"Unknown integration: {integration_id}", err=True)
        raise typer.Exit(1)
    try:
        config_path = integration.setup()
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    typer.echo(f"Configured {integration.display_name} in {config_path}.")
    for path in integration.setup_paths()[1:]:
        typer.echo(f"Configured additional file: {path}")
    backup_path = getattr(integration, "backup_path", None)
    if backup_path and backup_path.is_file():
        typer.echo(f"Original stylesheet backup: {backup_path}")


@integration_app.command("disable")
def disable_integration(integration_id: str) -> None:
    """Disconnect an integration and restore its saved config when available."""
    instance = manager()
    integration = instance.registry.get(integration_id)
    if integration is None:
        error = instance.registry.load_errors.get(integration_id)
        typer.echo(error or f"Unknown integration: {integration_id}", err=True)
        raise typer.Exit(1)
    try:
        config_path = integration.disable()
    except (OSError, ValueError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    typer.echo(f"Disconnected {integration.display_name} in {config_path}.")
    for path in integration.setup_paths()[1:]:
        typer.echo(f"Disconnected additional file: {path}")
    backup_path = getattr(integration, "backup_path", None)
    if backup_path and backup_path.is_file():
        typer.echo(f"Original stylesheet restored; backup kept at {backup_path}.")
    module_backup = getattr(integration, "module_config_backup", None)
    if module_backup and module_backup.is_file():
        typer.echo(f"Original module config restored; backup kept at {module_backup}.")


@integration_app.command("validate")
def validate_integration(integration_id: str) -> None:
    """Validate a custom integration pack from ~/.config/chromia/integrations."""
    instance = manager()
    integration = instance.registry.get(integration_id)
    if integration is None:
        error = instance.registry.load_errors.get(integration_id)
        typer.echo(error or f"Integration not found: {integration_id}", err=True)
        raise typer.Exit(1)
    if not getattr(integration, "manifest_path", None):
        typer.echo(f"{integration.id} is a built-in integration.")
        return
    typer.echo(f"Valid integration: {integration.display_name} ({integration.id}).")
