# Design

## Context

`SystemInfoCollector._platform` is `platform.system()`, which returns `"Windows"` on
Windows. Every branch used `platform_name.startswith("win")`, which is true for the
`"win32"` value used in tests and `sys.platform` but false for the real runtime value.
On Windows this sent collection down the Linux path: `lsblk`, `lspci`, and `lsmod`
failed with WinError 2, DMI files were absent, and the PowerShell and native Windows
probes never ran.

## Decision

- Add `_is_windows(platform_name)` returning `platform_name.lower().startswith("win")`
  and use it in `_os_name`, `_cpu_identity`, and every `SystemInfoCollector` section.
- Resolve the PowerShell executable once when building `POWERSHELL_ARGS`: if
  `shutil.which("powershell")` finds it, keep the bare name; otherwise on Windows try
  `%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe` and
  `%SystemRoot%\Sysnative\WindowsPowerShell\v1.0\powershell.exe`, then `pwsh` on PATH,
  and finally fall back to `"powershell"` so a missing binary still yields a note.
- Call `psutil.cpu_percent(interval=0.1)` in `_collect_cpu` so the first snapshot has a
  real usage value (collection already runs off the UI thread).
- Widen the summary-style Field column from 220 to 300 (Value 860 to 780) and the
  Network name column from 110 to 180 in `TAB_SPECS`.

## Consequences

- Windows machines run the intended PowerShell probes; when PowerShell is unavailable,
  the native fallbacks fill CPU, Graphics/Displays, Printers, and Firmware.
- Linux and macOS paths are unchanged because their platform names do not start with
  `win`.
- Tests cover both `"win32"` and `"Windows"` so the runtime mismatch cannot regress.
