# Design

## Context

System Info originally used a platform switch: Windows and macOS received the native
Tk menu bar, while Linux embedded three `ttk.Menubutton` widgets in the window because
the native menu bar was believed not to render under GNOME/XWayland. A real check on the
current Linux desktop showed that the native `tk.Menu` attached with `root.config(menu=…)`
renders as a proper top menu bar.

## Decision

Always build the native `tk.Menu` hierarchy and attach it with `root.config(menu=…)`.
Delete `uses_native_menubar()`, the embedded menubar frame, the `ttk.Menubutton`
widgets, and the dynamic row offset; the toolbar, notebook, and status bar use fixed
rows 0, 1, and 2.

## Consequences

- The menu looks like a menu bar on all three platforms, with one code path and fewer
  branches to test.
- If a Linux desktop environment ever hides the native Tk menu bar, the fix belongs in
  that environment's Tk/XWayland configuration rather than in embedded button widgets.
- The README screenshot and tests now assert the native menu is attached.
