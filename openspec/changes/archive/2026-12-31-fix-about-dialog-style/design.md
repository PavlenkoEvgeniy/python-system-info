# Design

## Context

`python-image-manipulator` renders its About dialog with a 96 px logo, `ui_font(16,
"bold")` for the product name, `ui_font(9)` for the description, and
`tr("about.title", name=config.name)`. System Info kept the same layout but used a
128 px subsampled logo, the Tk default font family, and a literal title string.

## Decision

- Extend `tools/generate_icon.py` to emit a 96 px `src/system_info/icon-about.png`
  (LANCZOS resize, bundled in package data). `load_about_icon` loads this asset directly
  for the default 96 px size and keeps the existing 256 px subsampling path for larger
  requested sizes, so Pillow stays a dev-only dependency.
- Add `ui/uifonts.py` with `ui_font(size, weight=None)` returning `(Arial, size[, weight])`,
  matching the sibling's default active family for the supported English and Russian
  catalogs.
- Change `about.title` to `About {name}` / `О программе {name}` and call
  `tr("about.title", name=config.name)`.
- Keep the modal lifecycle, centering, separators, and Close button unchanged.

## Consequences

- The About dialog matches the sibling visually on Windows, Linux, and macOS without
  introducing Pillow at runtime.
- The icon generator remains the single source for every committed icon asset.
- Tests assert the 96 px default icon, the parameterized title, and the bundled asset.
