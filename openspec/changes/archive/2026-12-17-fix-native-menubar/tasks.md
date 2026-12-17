# Tasks

- [x] 1.1 Replace the embedded `ttk.Menubutton` fallback in `ui/main_window.py` with the
  native `tk.Menu` attached via `root.config(menu=…)` on every platform; remove the row
  offset and `uses_native_menubar()`.
- [x] 1.2 Update `tests/ui/test_main_window.py` to assert the native menu is attached
  with File / View / Help cascades and entries; keep 100% branch coverage.
- [x] 1.3 Update `openspec/specs/application-shell/spec.md`, recapture
  `assets/screenshot.png`, and bump the version to 0.1.1.
- [x] 1.4 Run tests, verify the live window under Linux, merge, tag `v0.1.1`, and verify
  the release assets.
