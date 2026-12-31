# Proposal

## Why

On Windows 11 the installed application shows empty Graphics, Drivers, and Firmware
sections even though the data is available on the machine. The PowerShell probes either
fail, time out, or return output that cannot be decoded or parsed, and the Windows
section parsers have no fallback for slower or partially failing CIM/registry queries.

## What Changes

- Invoke PowerShell subprocesses with a hidden console, an explicit null stdin, a longer
  timeout, forced UTF-8 output, and encoding-tolerant stdout decoding in
  `SubprocessRunner`.
- Make Windows probes use projected CIM properties (`-Property`) and bounded timeouts so
  slow classes such as `Win32_PnPSignedDriver` complete reliably.
- Add fallbacks: graphics falls back to present display PnP devices when CIM returns
  nothing; firmware falls back to the readable
  `HKLM\HARDWARE\DESCRIPTION\System\BIOS` registry values when CIM fields are missing.
- Make Windows JSON parsing tolerant of a UTF-8 BOM and registry BIOS date format.
- Bump the package version to 0.1.3.

## Capabilities

### New Capabilities

### Modified Capabilities

- `system-inventory`: Windows collection SHALL still populate graphics, drivers, and
  firmware sections when PowerShell output needs decoding, a probe is slow, or a CIM
  query returns nothing; firmware SHALL fall back to registry identity data and graphics
  to present display devices.

## Impact

- Code: `src/system_info/infrastructure/command_runner.py`,
  `src/system_info/infrastructure/system_collector.py`,
  `src/system_info/infrastructure/parsers.py`.
- Tests: `tests/infrastructure/test_command_runner.py`,
  `tests/infrastructure/test_system_collector.py`,
  `tests/infrastructure/test_parsers.py`.
- Version: `0.1.3` in `__init__.py`, `config.py`, `pyproject.toml`, and `README.md`.
