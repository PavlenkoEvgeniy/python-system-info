# Design

## Context

The v0.1.6 collector still started `powershell.exe` first on Windows. Under application
control the process fails during DLL initialization (`0xc0000142`), Windows shows a
modal error dialog, and `subprocess.run` waits until the user dismisses it; the status
bar stays at "Collecting system information…". Native fallbacks already existed for CPU,
graphics, printers, and firmware, but were never reached.

## Decision

Remove every PowerShell call from Windows collection and build all Windows sections from
unprivileged native sources:

- `WindowsNativeProbe` receives injectable `winreg`, `user32`, `kernel32` (plus a
  kernel32 disk backend), and `cfgmgr32` backends; `load()` creates them only on Windows.
- Disks use `CreateFileW` on `\\.\PhysicalDrive0..31` with `IOCTL_STORAGE_QUERY_PROPERTY`
  (storage descriptor for vendor/product/serial/removable, seek-penalty for SSD/HDD) and
  `IOCTL_DISK_GET_LENGTH_INFO`, parsed with `struct`.
- Devices use `CM_Get_Device_ID_ListW` with `CM_GETIDLIST_FILTER_PRESENT` and read
  `FriendlyName`/`DeviceDesc`/`Class`/`Service` from `Enum\<instance>`; vendor/product
  IDs come from `VID_/PID_` or `VEN_/DEV_` in the instance ID.
- Drivers run the standard `driverquery /fo csv` utility through `CommandRunner` (no
  shell, `CREATE_NO_WINDOW` already applied) and parse fixed CSV column positions
  (module, display name, type, link date) while skipping the localized header.
- Firmware reads the BIOS registry key and the SMBIOS table via
  `GetSystemFirmwareTable('RSMB', 0)`; a pure SMBIOS parser fills BIOS, board, product,
  and serial, preferring SMBIOS values and falling back per field to the registry.
- Remove PowerShell scripts, `_resolve_powershell`, and the PowerShell JSON parsers
  (`parse_windows_*`); keep generic JSON helpers for macOS and the registry date
  normalizer.

## Consequences

- Blocked-PowerShell machines never spawn PowerShell and never show the loader error
  dialog; all sections are collected from native sources and one standard utility.
- Every ctypes call is confined behind small backend objects so fake backends cover the
  parsing and failure branches on Linux at 100 % branch coverage.
- Drivers without PowerShell carry name and link date only (no version/provider).
- Devices report status `OK` for present PnP nodes; richer problem codes are out of
  scope.
