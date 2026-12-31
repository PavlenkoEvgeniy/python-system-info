# Proposal

## Why

On Windows machines where PowerShell is blocked or removed (AppLocker, WDAC,
Constrained Language Mode, disabled `powershell.exe`), the PowerShell probes fail and
the Graphics, Drivers, Firmware, Disks, Devices, and Printers sections stay empty even
though much of the data is readable unprivileged from the registry and Win32 APIs.

## What Changes

- Add a Windows-native probe built on the standard library `winreg` and `ctypes`
  (no subprocesses, no elevation) that reads:
  - firmware identity from `HKLM\HARDWARE\DESCRIPTION\System\BIOS`;
  - CPU model/vendor from `HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0`;
  - graphics adapters from the display class registry key and the primary display
    resolution from `GetSystemMetrics`;
  - printers from the spooler registry keys and the per-user default printer.
- Use these probes as automatic fallbacks when the PowerShell probe fails or returns
  no data for CPU, Graphics, Printers, and Firmware.
- Keep PowerShell as the primary Windows source; keep existing section notes when both
  the primary probe and the native fallback yield nothing.
- Bump the package version to 0.1.4.

## Capabilities

### New Capabilities

### Modified Capabilities

- `system-inventory`: Windows collection SHALL still populate CPU identity, graphics,
  displays, printers, and firmware from native registry/Win32 reads when PowerShell is
  unavailable or returns no data.

## Impact

- Code: new `src/system_info/infrastructure/windows_native.py`;
  `src/system_info/infrastructure/system_collector.py`;
  `src/system_info/infrastructure/parsers.py`.
- Tests: new `tests/infrastructure/test_windows_native.py`;
  `tests/infrastructure/test_system_collector.py`.
- Version: `0.1.4` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
