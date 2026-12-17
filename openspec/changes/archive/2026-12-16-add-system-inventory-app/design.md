# Design

## Context

`python-system-info` starts as an empty repository. The product is a local read-only
desktop tool: it inspects the running machine's operating system and hardware, shows
the result in Tkinter, and writes a text report. It is not a server, has no database,
and has no user accounts. The only persisted state is two preferences (`language`,
`check_updates`). The sibling project `python-image-manipulator` establishes the house
style for the About dialog, update checks, icon generation, CI, and installers; the
sibling `python-net-info` establishes the layered structure and test conventions. This
design adapts that pipeline to a new product name and a system-inventory domain.

Constraints:

- Python 3.9+; Tkinter for the UI; exactly one third-party runtime dependency (`psutil`).
- Collection logic must be testable without a display and without touching the real OS.
- One-file PyInstaller builds on Ubuntu, Windows, and macOS; installers are unsigned.
- Release assets are the four installer families; raw binaries are not published.
- The repository's working language for code, OpenSpec, glossary, ADRs, and README is
  English; the UI supports English and Russian.

## Goals / Non-Goals

**Goals:**

- A domain model that names system-inventory concepts precisely and is independent of
  psutil, Tkinter, and the filesystem.
- Application use cases for collecting a snapshot, rendering/exporting a report, and
  checking for updates, with ports implemented by infrastructure adapters.
- Graceful partial snapshots: one failing section becomes a collection note instead of
  crashing the whole refresh.
- A responsive Tkinter window with sortable tables, background collection, a background
  update check, an About dialog, and TXT export.
- Installers and update selection matching the sibling project's proven pipeline.

**Non-Goals:**

- Hardware benchmarks, stress tests, sensor fan/temperature history, or battery health.
- Editing system configuration or requiring elevation.
- A dependency-injection framework, event sourcing, repositories, or a database.
- Code signing/notarization, auto-install of updates, or 16 interface languages.

## Goals / Decisions

### 1. Four layers with inward dependencies

```
ui  ──────────────┐
infrastructure ───┼──► application ──► domain
```

- `domain/` holds frozen value objects (`SystemDetails`, `CpuInfo`, `MemoryInfo`,
  `Partition`, `DiskDevice`, `GraphicsAdapter`, `Display`, `NetworkAdapter`,
  `HardwareDevice`, `Printer`, `Driver`, `FirmwareInfo`), the `SystemSnapshot`
  aggregate, `CollectionResult`, and update-release concepts (`Version`, `ReleaseAsset`,
  `Release`, `PlatformTarget`, `UpdateInfo`, `select_download_url`). It imports only the
  standard library.
- `application/` holds ports (`SystemCollector`, `ReportWriter`, `ReleaseFeed`) and use
  cases (`CollectSystemSnapshot`, `render_txt_report`, `ExportTxtReport`,
  `CheckForUpdates`). It imports `domain/`.
- `infrastructure/` implements ports: psutil/OS collectors and pure parsers, file
  report writer, GitHub release feed, platform detection, settings store, browser
  opener.
- `ui/` is the Tkinter adapter and composition root (`system_info/app.py`). Widgets
  never perform network I/O or OS calls directly; they call use cases.

### 2. Snapshot is the aggregate, collection notes preserve partial success

A `SystemSnapshot` is an immutable point-in-time picture: host info, system details,
CPU, memory, partitions, disks, graphics adapters, displays, network adapters,
devices, printers, drivers, and firmware. Each section is collected independently; a
failure (for example a missing `lsblk`) produces a `CollectionNote(section, message)`
and an empty section rather than aborting the collection. `CollectionResult` pairs the
snapshot with the notes so both the UI Summary tab and the TXT report show them.

### 3. Cross-platform collection: psutil plus small OS adapters

`psutil` supplies boot time, users, CPU topology/frequency/load, virtual and swap
memory, disk partitions and usage, network interfaces and addresses, and interface
stats. Missing sections are parsed by small, pure functions fed by files or commands:

- Linux: `/etc/os-release`, `/proc/cpuinfo`, `/sys/class/dmi/id/*`, `/sys/module/*/version`,
  `lsblk -J -b -d`, `lspci -nnk` (graphics and PCI devices), `xrandr --listmonitors`,
  `lsusb`, `lpstat -lp -v -d`, and `lsmod`.
- macOS: `sw_vers`, `sysctl -n machdep.cpu.brand_string`, `system_profiler
  SPDisplaysDataType/SPUSBDataType/SPPCIDataType/SPHardwareDataType -json`, `kmutil
  showloaded --list-only`, and `lpstat`. Physical disk devices are not collected on
  macOS and produce no note.
- Windows: PowerShell `Get-CimInstance` / `Get-Disk` / `Get-PnpDevice` JSON for CPU,
  disks, graphics, devices, printers, signed drivers, and BIOS/board/system.

Supplementary probes are best effort and never produce a note: `lsusb`, `xrandr`,
`lpstat` when no print system is installed, and missing DMI files (shown as dashes).
Primary section commands (disks, graphics, devices, drivers, firmware) propagate a
failure to the section note. Parsers accept text and return domain objects, so tests
use fixtures and no real OS commands. Command execution is isolated in
`SubprocessRunner` with a timeout and encoding fallback.

### 4. Tk-free core and background workers in the UI

Collection and update checks run in daemon threads that put results on a
`queue.Queue`; a `root.after` poll on the main thread drains it and updates widgets.
Workers never touch Tk. This keeps the UI responsive and makes the use cases callable
without Tk.

### 5. TXT report is a pure rendering over the snapshot

`render_txt_report(snapshot, notes, app_version)` returns the complete report as a
string: header with version/host/OS/time, then fixed-order sections (System, CPU,
Memory, Partitions, Disks, Graphics, Displays, Network, Devices, Printers, Drivers,
Firmware, Notes) with aligned tables, byte/uptime formatting, and `(none)` for empty
sections. `ExportTxtReport` composes rendering with a `ReportWriter` port;
`FileReportWriter` writes UTF-8 with `\n` newlines. The suggested filename is
`system-info-<sanitized-host>-<YYYYMMDD-HHMMSS>.txt`.

### 6. Update policy reuses the sibling's model split by layer

Domain `Version.parse` extracts the first dotted numeric run and compares with trailing
zeros padded; only strictly newer versions count. `select_download_url` prefers `.deb` /
`.rpm` by Linux distribution, `setup`/`.msi` on Windows, `.dmg`/`.pkg` on macOS, then the
release page. `GitHubReleaseFeed` is the only network code (`urllib`, HTTPS, 6 s timeout,
1 MB cap, generic user agent); `CheckForUpdates` compares the fetched release with the
running version. The UI checks automatically after a short startup delay when enabled and
always allows a manual check; automatic failures are silent, manual failures are shown.

### 7. Settings are two validated fields in an atomic JSON file

`SettingsStore` stores `{"version": 1, "language": "en"|"ru"|null, "check_updates": bool}`
under the platform config directory (`~/.config/system-info/`, `%APPDATA%\system-info\`,
or `~/Library/Application Support/system-info/`). Missing or corrupt files fall back to
defaults; invalid fields fall back individually; writes use a temp file + `os.replace`.
`language: null` means "follow the OS locale" on startup.

### 8. Icon generated by a reproducible script

`tools/generate_icon.py` draws a supersampled rounded gradient tile (teal → blue) with a
white desktop monitor showing a processor chip and information bars, plus an amber
information badge, then writes `assets/icon.png` (1024), `assets/icon.ico` (16–256),
`assets/icon.icns`, the 256 px bundled `src/system_info/icon.png`, and the Linux
packaging icon. Tk 8.6 loads PNG natively, so Pillow is a dev-only dependency for icon
generation; the frozen app bundles no Pillow.

### 9. Packaging mirrors the sibling pipeline with new names

- Linux: PyInstaller one-file binary → `.deb` and `.rpm` via
  `packaging/linux/build_packages.sh`; installs `/usr/bin/system-info`, desktop entry,
  and 256 px icon; RPM disables `__os_install_post`.
- Windows: Inno Setup `packaging/windows/system-info.iss`, new AppId, `SystemInfo.exe`,
  Start Menu shortcut, optional desktop shortcut, uninstaller.
- macOS: PyInstaller `System Info.app` + `/Applications` symlink wrapped with `hdiutil`
  into `.dmg`.
- Asset names: `SystemInfo-<version>-linux-<arch>.deb`, `...-linux-<arch>.rpm`,
  `SystemInfo-<version>-windows-setup.exe`, `SystemInfo-<version>-macos.dmg`.
- CI matrix: Ubuntu/Windows/macOS with Python 3.14; tests run on all three (Linux under
  `xvfb-run`); release job attaches only installer globs.

### 10. Version source of truth

`src/system_info/__init__.py` defines `__version__ = "0.1.0"`, `__author__`, `__email__`.
`pyproject.toml` and `config.AppConfig.version` duplicate it; `tests/test_version.py`
fails on mismatch. CI reads the version from the package for installer and asset names.

## Risks / Trade-offs

- **Command output differs by OS version/locale** → parsers accept fixtures and are
  best-effort; Windows PowerShell JSON avoids localized text; missing supplementary
  tools are silent.
- **Privileges** → unprivileged runs may show fewer devices or DMI fields; unreadable
  data becomes dashes or section notes, never escalation.
- **100% branch coverage with platform branches** → platform name, psutil module,
  platform module, command runner, and data paths are injected; tests exercise every
  branch with fakes.
- **UI tests on headless Linux** → tests create a real Tk root and skip only if Tk cannot
  start; CI runs Linux under `xvfb-run`.
- **Unsigned installers** → README states SmartScreen/Gatekeeper warnings explicitly.
- **No Pillow at runtime** → About icon uses `tk.PhotoImage` PNG loading; dev extra
  carries Pillow for `tools/generate_icon.py`.

## Migration Plan

Not applicable: greenfield project. First release `v0.1.0` publishes all four installers
after merging `feat/initial-app` into `master`.
