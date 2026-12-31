# Proposal

## Why

On Windows 11 the About dialog from v0.1.5 shows grey rectangles behind the logo and
the description text. The app forces the ttk `clam` theme (`#dcdad5` frame background),
while plain `tk.Label` widgets default to the native system button colour, so those
labels stand out as grey blocks instead of blending into the dialog. The message dialog
icon label has the same mismatch.

## What Changes

- Resolve the dialog frame background from the active ttk style and apply it to every
  plain `tk.Label` inside the About and message dialogs (logo, product name,
  description, message icon).
- Keep the sibling layout, fonts, 96 px icon, and title template unchanged.
- Bump the package version to 0.1.6.

## Capabilities

### New Capabilities

### Modified Capabilities

- `application-shell`: the About and message dialogs SHALL paint plain `tk.Label`
  backgrounds with the active ttk frame background so no grey rectangles appear behind
  the icon or text.

## Impact

- Code: `src/system_info/ui/dialogs.py`.
- Tests: `tests/ui/test_dialogs.py`.
- Version: `0.1.6` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
