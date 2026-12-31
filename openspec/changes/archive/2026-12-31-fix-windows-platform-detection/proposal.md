# Proposal

## Why

The Windows 11 screenshots of v0.1.4 show empty Disks, Graphics, Devices, Printers,
Drivers, and Firmware sections plus Linux command errors (`lsblk`, `lspci`, `lsmod`
missing with WinError 2). The collector checks `platform_name.startswith("win")`, but
`platform.system()` returns `"Windows"` on Windows, so every Windows branch is skipped
at runtime; tests only used `"win32"` and missed it. The screenshots also show truncated
Summary/System/CPU/Memory/Firmware field labels, a truncated network interface name,
and `Usage (%) 0.0` on the first CPU sample.

## What Changes

- Treat any platform name starting with `win` case-insensitively (`Windows`, `win32`)
  as Windows in every collector branch, including OS name and native fallbacks.
- Resolve the PowerShell executable explicitly: `powershell` on PATH, otherwise the
  absolute `SystemRoot` Windows PowerShell path, otherwise `pwsh`, otherwise
  `powershell` (which records a note if unavailable).
- Take a short blocking CPU usage sample (`interval=0.1`) so the first collection shows
  a real percentage.
- Widen the Field column in summary-style tabs and the Network name column so labels
  and interface names are no longer clipped.
- Bump the package version to 0.1.5.

## Capabilities

### New Capabilities

### Modified Capabilities

- `system-inventory`: Windows detection SHALL accept both `"Windows"` and `"win32"`,
  Windows probes SHALL resolve the PowerShell executable when it is not on PATH, CPU
  usage SHALL reflect a measured sample, and summary/network columns SHALL not clip
  their labels.

## Impact

- Code: `src/system_info/infrastructure/system_collector.py`,
  `src/system_info/ui/main_window.py`.
- Tests: `tests/infrastructure/test_system_collector.py`,
  `tests/ui/test_main_window.py`.
- Version: `0.1.5` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
