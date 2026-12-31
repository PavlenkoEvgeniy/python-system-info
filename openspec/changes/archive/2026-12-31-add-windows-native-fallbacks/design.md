# Design

## Context

Windows collection uses PowerShell for CPU identity, disks, graphics, devices, printers,
drivers, and firmware. In locked-down environments PowerShell can be blocked entirely,
so every one of those sections turns into an empty section with a note. The registry and
a few Win32 calls expose much of the same identity data to an unprivileged reader without
spawning a subprocess.

## Decision

- Add `infrastructure/windows_native.py` with a `WindowsNativeProbe` class and pure
  reader functions that accept injected `winreg` and `user32` modules so they can be
  tested off Windows.
  - `read_cpu_identity`: `ProcessorNameString` and `VendorIdentifier` from
    `HKLM\HARDWARE\DESCRIPTION\System\CentralProcessor\0`.
  - `read_graphics`: numeric subkeys of the display class key
    (`{4d36e968-e325-11ce-bfc1-08002be10318}`) for `DriverDesc`, `ProviderName`,
    `DriverVersion`, and `HardwareInformation.qwMemorySize` / `MemorySize`; primary
    display resolution from `GetSystemMetrics(SM_CXSCREEN/SM_CYSCREEN)`.
  - `read_printers`: spooler printer subkeys under
    `HKLM\SYSTEM\CurrentControlSet\Control\Print\Printers` (`Name`, `PrinterDriver`,
    `Port`, `Share Name`) plus the per-user default from
    `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Windows\Device`.
  - `read_firmware`: `HKLM\HARDWARE\DESCRIPTION\System\BIOS` values mapped to
    `FirmwareInfo`, normalizing the `MM/DD/YYYY` BIOS date.
- Load `winreg` and `ctypes.windll.user32` lazily; on non-Windows (or when unavailable)
  the probe returns empty results, so the module is import-safe and testable anywhere.
- In `SystemInfoCollector`, try the PowerShell probe first. On Windows, if it raises
  `CommandError` or returns no data, call the matching native reader. If the fallback
  yields data, return it and record no note; if both are empty, re-raise the original
  PowerShell error (or return empty when PowerShell succeeded with empty data).
- The JSON parser and the native probe share `normalize_registry_date` for BIOS dates.

## Consequences

- CPU identity, Graphics/Displays, Printers, and Firmware work without PowerShell; only
  Disks, Devices, and Drivers still depend on PowerShell/WMI and surface a note when it
  is blocked.
- Registry and `GetSystemMetrics` are read-only and require no elevation.
- The native probe is isolated behind injectable modules and covered by fake registry
  fixtures on Linux, keeping 100 % branch coverage.
