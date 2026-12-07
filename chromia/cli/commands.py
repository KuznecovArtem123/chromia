"""Chromia CLI."""

from __future__ import annotations

import os
from pathlib import Path

import typer

from chromia import __version__
from chromia.core.manager import ThemeManager
from chromia.integrations.registry import default_registry

app = typer.Typer(help="Manage Linux desktop themes.", no_args_is_help=True)
theme_app = typer.Typer(help="Browse and apply themes.", no_args_is_help=True)
app.add_typer(theme_app, name="theme")


def manager() -> ThemeManager:
    xdg_config_home = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")).expanduser()
    xdg_state_home = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")).expanduser()
    chromia_config = xdg_config_home / "chromia"
    chromia_state = xdg_state_home / "chromia"
    registry = default_registry(xdg_config_home, chromia_config / "generated")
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
def list_themes() -> None:
    """List installed themes."""
    try:
        themes = manager().list_themes()
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    active = manager().active_theme_id()
    if not themes:
        typer.echo("No themes found.")
        return
    for item in themes:
        marker = " *" if item.id == active else ""
        typer.echo(f"{item.id}{marker}\t{item.name}\t{item.variant}")


@theme_app.command("show")
def show_theme(theme_id: str) -> None:
    """Show theme details and palette."""
    try:
        item = manager().get_theme(theme_id)
    except ValueError as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    typer.echo(f"{item.name} ({item.id}) — {item.variant}")
    if item.description:
        typer.echo(item.description)
    for name, color in item.palette.colors.items():
        typer.echo(f"{name:16} {color}")


@theme_app.command("apply")
def apply_theme(theme_id: str) -> None:
    """Set the active theme and apply registered integrations."""
    try:
        instance = manager()
        item = instance.apply(theme_id)
    except (ValueError, OSError) as exc:
        typer.echo(str(exc), err=True)
        raise typer.Exit(1)
    typer.echo(f"Applied {item.name}.")
    for warning in instance.activation_warnings:
        typer.echo(f"Warning: {warning}", err=True)
    for integration_id, error in instance.registry.load_errors.items():
        typer.echo(f"Skipped invalid integration {integration_id}: {error}", err=True)
    for integration in instance.registry.all():
        if not integration.is_enabled():
            typer.echo(
                f"{integration.display_name}: generated colors, but not connected; "
                f"run `chromia integration setup {integration.id}`."
            )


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
