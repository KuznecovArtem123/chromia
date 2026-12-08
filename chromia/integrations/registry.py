"""Integration registry."""

from pathlib import Path

from chromia.integrations.base import Integration
from chromia.integrations.custom import CustomIntegration
from chromia.integrations.hyprland import HyprlandIntegration
from chromia.integrations.hyprpaper import HyprpaperIntegration
from chromia.integrations.waybar import WaybarIntegration


class IntegrationRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Integration] = {}
        self.load_errors: dict[str, str] = {}

    def register(self, integration: Integration) -> None:
        if not integration.id or integration.id in self._items:
            raise ValueError(f"integration id is empty or already registered: {integration.id!r}")
        self._items[integration.id] = integration

    def all(self) -> tuple[Integration, ...]:
        return tuple(self._items.values())

    def get(self, integration_id: str) -> Integration | None:
        return self._items.get(integration_id)

    def load_user_integrations(self, directory: Path, config_home: Path, generated_root: Path) -> None:
        if not directory.is_dir():
            return
        for manifest_path in sorted(directory.glob("*/integration.json")):
            pack_name = manifest_path.parent.name
            try:
                integration = CustomIntegration(manifest_path, config_home, generated_root)
                if integration.id != pack_name:
                    raise ValueError(f"manifest id {integration.id!r} must match folder name {pack_name!r}")
                self.register(integration)
            except ValueError as exc:
                self.load_errors[pack_name] = str(exc)


def default_registry(config_home: Path, generated_root: Path, state_dir: Path | None = None) -> IntegrationRegistry:
    registry = IntegrationRegistry()
    registry.register(HyprlandIntegration(config_home, generated_root))
    registry.register(WaybarIntegration(config_home, generated_root))
    registry.register(HyprpaperIntegration(config_home, generated_root, state_dir or generated_root.parent / "state"))
    registry.load_user_integrations(generated_root.parent / "integrations", config_home, generated_root)
    return registry
