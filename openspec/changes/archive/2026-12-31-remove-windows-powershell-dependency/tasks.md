# Tasks

- [x] 1.1 Extend `windows_native.py` with SMBIOS firmware reading/parsing, physical disk
  reading via `DeviceIoControl`, present-device reading via `cfgmgmgr32` + `Enum`, and
  `driverquery` CSV parsing.
- [x] 1.2 Remove PowerShell scripts, executable resolution, and `parse_windows_*` JSON
  parsers; route every Windows collector section to the native probe or `driverquery`.
- [x] 1.3 Rewrite Windows collector/parser tests with fake backends and keep 100 %
  branch coverage; add tests for SMBIOS, disks, devices, drivers, and loader failures.
- [x] 1.4 Update `CLAUDE.md` and the `system-inventory` spec; bump the version to 0.1.7;
  archive the change.
- [x] 1.5 Run the full suite, commit, push, open and merge the PR, tag `v0.1.7`, watch CI
  (restarting only a stalled macOS job), and verify the release assets.
