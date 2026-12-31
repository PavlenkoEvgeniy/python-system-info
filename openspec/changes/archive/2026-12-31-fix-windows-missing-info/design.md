# Design

## Context

The Windows collector shells out to `powershell.exe` for disks, graphics, devices,
printers, signed drivers, and firmware. The report from Windows 11 shows empty
Graphics, Drivers, and Firmware sections. Several independent weaknesses can produce
that symptom:

- `SubprocessRunner` inherits stdin and a console from the windowed PyInstaller host,
  spawns a console-subsystem PowerShell without `CREATE_NO_WINDOW`, decodes stdout
  strictly as UTF-8, and uses a 10 s timeout. `Win32_PnPSignedDriver` commonly takes
  longer than 10 s; PowerShell output on a localized Windows uses the OEM code page,
  and a BOM makes `json.loads` fail.
- `Get-CimInstance` without `-Property` transfers every property of every instance,
  making slow classes slower.
- The firmware script has no fallback when CIM returns partial data, and graphics has no
  fallback when CIM returns nothing.

## Decision

- Extend `SubprocessRunner` to accept no console, pass `stdin=DEVNULL`, and on Windows
  add `CREATE_NO_WINDOW`. Capture bytes and decode with a tolerant chain: UTF-8 (with
  or without BOM), UTF-16 with BOM or NUL-heavy payloads, Windows OEM/ANSI code page,
  then UTF-8 with replacement.
- Run PowerShell scripts with a preamble that silences progress output and forces UTF-8
  console output inside a `try/catch` (the catch covers hosts without a console).
- Raise the Windows probe timeout to 30 s and project only the needed CIM properties
  with `-Property`.
- Wrap graphics and drivers pipelines in arrays and skip blank names. Graphics falls back
  to `Get-PnpDevice -Class Display -PresentOnly` friendly names when the CIM query yields
  nothing. Firmware also reads `HKLM:\HARDWARE\DESCRIPTION\System\BIOS`; the parser merges
  registry values into missing CIM fields and normalizes `MM/DD/YYYY` dates.
- Strip a leading BOM in JSON parsers so a single helper covers every section.

## Consequences

- Windows probes no longer depend on console handles, a specific code page, or a single
  fast CIM response, and slow `Win32_PnPSignedDriver` enumeration no longer times out at
  10 s.
- The collection remains read-only and unprivileged; the registry key read is
  world-readable.
- Non-Windows behavior and the report format are unchanged.
- Additional branches in the runner and parser require matching tests to keep 100 %
  branch coverage.
