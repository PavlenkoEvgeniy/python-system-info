# Proposal

## Why

On Linux the main window rendered File / View / Help as three separate `ttk.Menubutton`
widgets that looked like a row of buttons instead of a menu bar. The native Tk menu bar
now renders correctly in the supported Linux environment, so the platform split with an
embedded button fallback is no longer needed and produces the wrong look.

## What Changes

- Attach the native Tk menu bar (`root.config(menu=…)`) on every platform.
- Remove the embedded `ttk.Menubutton` fallback and the layout row offset it required.
- Update the `application-shell` specification and the README screenshot.
- Bump the package version to 0.1.1.

## Capabilities

### Modified Capabilities

- `application-shell`: the main window uses the native Tk menu bar on every platform
  instead of embedded menu buttons on Linux.

## Impact

- Code: `src/system_info/ui/main_window.py`, `tests/ui/test_main_window.py`.
- Assets: `assets/screenshot.png` recaptured with the native menu bar.
- Version: `0.1.1` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
