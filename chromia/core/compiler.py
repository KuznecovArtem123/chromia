"""Render integration templates using theme palette values."""

from __future__ import annotations

from jinja2 import Environment, StrictUndefined

from chromia.core.theme import Theme


class ThemeCompiler:
    def __init__(self) -> None:
        self.environment = Environment(autoescape=False, undefined=StrictUndefined,
                                       keep_trailing_newline=True)

    def render(self, template: str, theme: Theme, extra: dict | None = None) -> str:
        return self.environment.from_string(template).render(
            theme=theme, palette=theme.palette.colors, **(extra or {})
        )
