# Chromia

Chromia is a modular desktop theme manager for Linux. The initial release focuses on a reusable Python core and CLI. Themes are portable JSON files; integrations can render generated snippets into Chromia-owned paths, leaving existing user configuration intact.

## Development

```sh
python -m pip install -e .
chromia theme list
chromia theme show catppuccin-mocha
chromia theme apply catppuccin-mocha
```

If `chromia` is not found after installation, add `~/.local/bin` to your shell `PATH` or invoke it as `python -m chromia`. The version is available as `chromia version` or `chromia --version`.

Theme discovery checks the bundled `themes/` directory and `~/.config/chromia/themes/`. Runtime state is stored under `~/.local/state/chromia/`; settings and generated integration files are stored under `~/.config/chromia/`.

## Graphical interface

Chromia includes an initial Quickshell/QML client. Its interface and desktop/terminal preview recolor as you select a theme, and the Apply button uses the same core manager as the CLI. Previewing a theme does not change desktop files. Themes may include a wallpaper path, which appears in the preview and can be applied with Hyprpaper.

Install Quickshell 0.3 or newer, then run:

```sh
chromia gui
```

The CLI also exposes `chromia theme list --json`, `chromia theme show <id> --json`, and `chromia theme apply <id> --json` for other clients.

### Theme wallpapers with Hyprpaper

Add a `wallpaper` path to a theme's `theme.json`. Absolute paths are accepted; relative paths are resolved from the directory containing that `theme.json`. For example, add this next to the theme's `palette` object:

```json
{
  "wallpaper": "wallpapers/nord.jpg"
}
```

The GUI previews the image as soon as its theme is selected. Applying the theme changes Hyprpaper immediately through IPC. Run `chromia integration setup hyprpaper` once to add a managed `source` line to `~/.config/hypr/hyprpaper.conf`; Chromia writes a separate generated wallpaper config so the selected wallpaper returns the next time Hyprpaper starts. Setup keeps the rest of `hyprpaper.conf` intact. `chromia reset` removes the managed source and restores the wallpaper that was active before Chromia first changed it.

### Create a theme from a wallpaper

Install Matugen and Quickshell, then open `chromia gui` and select **From wallpaper**. Choose an image in the file picker, pick a dark or light variant, review Matugen's palette, edit the theme name and id, and save. Chromia copies the image into `~/.config/chromia/themes/<id>/wallpapers/` and creates a portable `theme.json`; selecting and applying the saved theme is still a separate action. By default, the image filename becomes a variant-specific id, such as `japan-artistic-dark` and `japan-artistic-light`, so both variants of one image can live side by side.

Chromia can delete user themes from the GUI or with `chromia theme delete <id>`. It removes that theme's folder and bundled wallpaper. Built-in themes cannot be deleted, and the active theme must be switched before deletion.

The same workflow is available to other clients through `chromia theme palette-from-wallpaper <image> --variant light --json` and `chromia theme create-from-wallpaper <image> --id <slug> --name <name> --variant light --json`. Omit `--variant` for the default dark scheme. Matugen runs in dry-run mode for palette extraction, so this step only returns colors to Chromia and does not alter Matugen-managed application files. Chromia uses the first source color and compatibility JSON output for predictable non-interactive generation.

## Hyprland and Waybar

```sh
chromia integration list
chromia integration setup hyprland
chromia integration setup waybar
chromia theme apply catppuccin-mocha
```

To disconnect an integration, run `chromia integration disable hyprland` or `chromia integration disable waybar`. Waybar restores its saved `style.css` and `config.jsonc` backups; Hyprland has its managed include removed. Apply reports reload failures from Hyprland and Waybar instead of silently hiding them.

To undo all integrations at once, run `chromia reset`. It asks before restoring user config backups, removing Chromia-generated files, and clearing the active theme. Backups are kept. Use `chromia reset --yes` to skip the prompt.

## Custom integration packs

Users can add data-only packs under `~/.config/chromia/integrations/<id>/`. Each pack has an `integration.json` manifest and Jinja templates. It can generate several files, append or prepend managed include lines to existing configs, and optionally run a per-output `reload` argv array. Reload arguments can use `{file}`, `{theme_id}`, `{theme_name}`, or another output's id as a file-path placeholder. No Python package is imported. Template files are sandbox-rendered; output paths stay under Chromia's generated directory and include targets stay under `XDG_CONFIG_HOME`. Reload commands run without a shell, but the chosen executable still runs with the user's account permissions, so inspect packs before using them.

The repository example `examples/integrations/kitty-fish` themes Kitty and fish from one palette. Copy it into the user integrations directory, then run:

```sh
chromia integration validate kitty-fish
chromia integration setup kitty-fish
chromia theme apply tokyo-night
```

Run `chromia integration disable kitty-fish` to remove its include blocks. `chromia reset` also removes its generated files.

`setup` adds a managed import to the existing Hyprland config (`~/.config/hypr/hyprland.lua` on current Hyprland, with legacy `.conf` support). For Lua configs, Hyprland loads `~/.config/chromia/generated/hyprland/colors.lua` with `dofile`; legacy configs source `colors.conf`. Setup creates a safe placeholder generated file when no theme has been applied yet, so the import never points to a missing file. Waybar setup saves the previous `style.css` and, when it adjusts tray options, `config.jsonc` once as adjacent `.chromia-backup` files. It replaces the active stylesheet with a Chromia-only import of `~/.config/chromia/generated/waybar/colors.css`, so old styles cannot mix with the selected theme. Setup requires the main stylesheet to exist. Apply writes generated files, then asks Hyprland and Waybar to reload when available. `XDG_CONFIG_HOME` and `XDG_STATE_HOME` are respected when set.

Themes can define `integrations.hyprland.active_border` as two palette keys or HEX colors and `inactive_border` as a palette key or HEX color. The built-in themes choose distinct gradients so each one is easy to recognize.

## Adding an integration

Implement `Integration` from `chromia.integrations.base`, register the instance in `chromia.integrations.registry.default_registry`, then supply templates and outputs under Chromia's state directory. Integrations should only write Chromia-owned generated files and must never edit a user's main application config.
