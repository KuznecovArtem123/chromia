# Kitty + fish example integration

This pack writes Kitty's ANSI colors and fish syntax colors from the active Chromia palette. It demonstrates multiple templates and two reversible include hooks.

The Kitty template accepts both Chromia palette names and Kitty's native names (`background`, `foreground`, `color0`–`color15`). It enables a glass effect with `background_opacity 0.68`, `dynamic_background_opacity yes`, and `background_blur 18`. After enabling dynamic opacity for the first time, fully restart Kitty; later opacity changes can be applied by reloading its config. Lower opacity values reveal more of the desktop. Blur requires a supported Wayland compositor and its blur effect to be enabled. Chromia also includes an `apprentice` theme adapted from the supplied Apprentice Kitty colors; apply it with `chromia theme apply apprentice`.

Copy the pack from the Chromia repository:

```sh
mkdir -p ~/.config/chromia/integrations ~/.config/kitty ~/.config/fish
cp -r examples/integrations/kitty-fish ~/.config/chromia/integrations/
touch ~/.config/kitty/kitty.conf ~/.config/fish/config.fish
chromia integration validate kitty-fish
chromia integration setup kitty-fish
chromia theme apply tokyo-night
```

The setup command appends Kitty's unquoted `include /path/to/colors.conf` directive to `kitty.conf` and a quoted `source "/path/to/colors.fish"` to fish's `config.fish`, each inside a Chromia-managed marker block. Kitty does not accept quotes around the path in its `include` directive. Existing config contents are preserved. The generated files are written to `~/.config/chromia/generated/kitty-fish/`.

Kitty's `allow_remote_control` defaults to false, so this example does not enable it or run a remote-control command. If Kitty does not pick up the included color file immediately, reload its config with `Ctrl+Shift+F5` or restart Kitty. Existing fish shells do not reload startup files; open a new fish shell or source the generated fish file in the current shell.

To undo the pack, run `chromia integration disable kitty-fish`. To remove the generated files too, run `chromia reset`.
