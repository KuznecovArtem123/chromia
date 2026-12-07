"""Integration registry."""

from chromia.integrations.base import Integration
from chromia.integrations.hyprland import HyprlandIntegration
from chromia.integrations.waybar import WaybarIntegration
from pathlib import Path


class IntegrationRegistry:
    def __init__(self) -> None:
        self._items: dict[str, Integration] = {}

    def register(self, integration: Integration) -> None:
        if not integration.id or integration.id in self._items:
            raise ValueError(f"integration id is empty or already registered: {integration.id!r}")
        self._items[integration.id] = integration

    def all(self) -> tuple[Integration, ...]:
        return tuple(self._items.values())

    def get(self, integration_id: str) -> Integration | None:
        return self._items.get(integration_id)


def default_registry(config_home: Path, generated_root: Path) -> IntegrationRegistry:
    registry = IntegrationRegistry()
    registry.register(HyprlandIntegration(config_home, generated_root))
    registry.register(WaybarIntegration(config_home, generated_root))
    return registry
