# Tasks

- [x] 1.1 Add `_is_windows` and use it in every collector Windows branch, including OS
  name, CPU identity, diagnostics, and fallbacks.
- [x] 1.2 Resolve the PowerShell executable with PATH, absolute SystemRoot paths, and
  `pwsh` fallback; keep `"powershell"` as the last resort.
- [x] 1.3 Sample CPU usage with `interval=0.1` for the first collection.
- [x] 1.4 Widen summary-style Field columns and the Network name column.
- [x] 1.5 Add tests for `"Windows"` platform detection, PowerShell resolution branches,
  and updated widths; keep 100 % branch coverage.
- [x] 1.6 Update the `system-inventory` spec, bump the version to 0.1.5, archive the
  change, run tests, commit, push, open and merge the PR, tag `v0.1.5`, watch CI
  (restarting only a stalled macOS job when possible), and verify the release assets.
