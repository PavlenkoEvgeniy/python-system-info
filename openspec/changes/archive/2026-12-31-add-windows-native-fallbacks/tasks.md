# Tasks

- [x] 1.1 Add `infrastructure/windows_native.py` with injectable `winreg`/`user32`
  readers for CPU identity, graphics/displays, printers, and firmware.
- [x] 1.2 Wire PowerShell-first, native-fallback logic into `SystemInfoCollector` for
  CPU identity, Graphics, Printers, and Firmware, preserving section notes when both
  sources are empty.
- [x] 1.3 Share registry BIOS date normalization between parsers and the native probe.
- [x] 1.4 Add fake-registry tests for every native reader branch and collector fallback;
  keep 100 % branch coverage.
- [x] 1.5 Update the `system-inventory` spec, bump the version to 0.1.4, run tests, and
  archive the OpenSpec change.
- [x] 1.6 Commit, push, open and merge the PR, tag `v0.1.4`, watch CI (restarting a
  stalled macOS job only), and verify the release assets.
