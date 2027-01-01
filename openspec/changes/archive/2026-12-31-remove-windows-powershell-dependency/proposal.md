# Proposal

## Why

On Windows machines where application control blocks PowerShell, launching
`powershell.exe` pops a system error dialog (`0xc0000142`) and the collection hangs on
the first probe (`powershell.exe — Ошибка приложения`). Even with the existing native
fallbacks, the collector still starts PowerShell first for Disks, Graphics, Devices,
Printers, Drivers, and Firmware, so it cannot finish on such machines.

## What Changes

- Stop invoking PowerShell on Windows entirely. Windows sections use unprivileged
  native APIs and standard Windows utilities only:
  - Disks: `\\.\PhysicalDriveN` via `CreateFileW`/`DeviceIoControl` (storage descriptor,
    length, seek-penalty);
  - Devices: present-device IDs via `cfgmgmgr32` + `HKLM\SYSTEM\CurrentControlSet\Enum`;
  - Drivers: `driverquery /fo csv` output parsed into drivers;
  - Firmware: BIOS registry values plus SMBIOS table via `GetSystemFirmwareTable`
    (adds serial number);
  - CPU, Graphics/Displays, Printers: existing registry/`GetSystemMetrics` readers.
- Remove the PowerShell scripts, executable resolution, and PowerShell JSON parsers.
- Keep the collector's section notes when a native probe or `driverquery` fails.
- Bump the package version to 0.1.7.

## Capabilities

### New Capabilities

### Modified Capabilities

- `system-inventory`: Windows collection SHALL populate every section without launching
  PowerShell, using native registry/Win32 probes and `driverquery`; no PowerShell
  process SHALL be started during collection.

## Impact

- Code: `src/system_info/infrastructure/windows_native.py`,
  `src/system_info/infrastructure/system_collector.py`,
  `src/system_info/infrastructure/parsers.py`.
- Tests: `tests/infrastructure/test_windows_native.py`,
  `tests/infrastructure/test_system_collector.py`,
  `tests/infrastructure/test_parsers.py`.
- Docs: `CLAUDE.md`, `openspec/specs/system-inventory/spec.md`.
- Version: `0.1.7` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
