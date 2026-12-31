# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in
this repository.

## Commands

Development install (runtime dependency is `psutil`; `Pillow` is dev-only for the icon
generator):

```bash
pip install -e ".[dev]"
```

If the repository has a local `.venv`, use `.venv/bin/python` / `.venv/bin/pytest`.

Run from source:

```bash
python main.py
python -m system_info
system-info            # after installation
```

Tests:

```bash
make test
python -m pytest -q
python -m pytest tests/application/test_report.py -v
```

Tests create a real Tk root and skip only when Tk cannot start. On headless Linux run
them under `xvfb-run -a`.

Build:

```bash
make icon            # regenerate assets/icon.{png,ico,icns}, bundled icon, packaging icon
make pyinstaller     # one-file local build
```

CI (`.github/workflows/build.yml`) runs tests on Ubuntu, Windows, and macOS with Python
3.14 (Linux under `xvfb-run`; macOS with `--no-cov`), builds PyInstaller binaries and
the platform installers, and publishes a release when a `v*` tag is pushed.

## Architecture

One bounded context, **System Inventory**, in four layers:

```
ui  ──────────────┐
infrastructure ───┼──► application ──► domain
```

- `src/system_info/domain/models.py` — frozen value objects (`HostInfo`,
  `SystemDetails`, `CpuInfo`, `MemoryInfo`, `Partition`, `DiskDevice`,
  `GraphicsAdapter`, `Display`, `NetworkAdapter`, `HardwareDevice`, `Printer`,
  `Driver`, `FirmwareInfo`), `CollectionNote`, `SystemSnapshot`, `CollectionResult`.
  No I/O, psutil, or Tkinter.
- `src/system_info/domain/release.py` — `Version`, `PlatformTarget`, `ReleaseAsset`,
  `Release`, `UpdateInfo`, `select_download_url`.
- `src/system_info/application/` — ports (`SystemCollector`, `ReportWriter`,
  `ReleaseFeed`) and use cases: `CollectSystemSnapshot`, `render_txt_report` /
  `suggest_report_filename`, `ExportTxtReport`, `CheckForUpdates`.
- `src/system_info/infrastructure/` — `SystemInfoCollector` (psutil + platform + OS
  adapters), pure parsers in `parsers.py`, `SubprocessRunner`, `GitHubReleaseFeed`,
  `SettingsStore`, `FileReportWriter`, `open_url`, `current_target` /
  `linux_package_kind`.
- `src/system_info/ui/` — `MainWindow`, sortable `table.py`, `dialogs.py` (About, Update,
  Message), `i18n.py` + `locales/{en,ru}.json`, `icon.py`, `positioning.py`,
  `logging_config.py`.
- `src/system_info/app.py` — composition root and `main()`.

## Invariants

- **Dependency direction is inward.** Domain imports only the standard library;
  application imports domain; infrastructure implements ports; UI calls use cases.
  `domain` and `application` must not import Tkinter or psutil.
- **Collection is read-only and unprivileged.** Never edit system configuration, never
  elevate, and never open network connections during snapshot collection.
- **A failed primary section is a note, not a crash.** Each section is collected
  independently; `CollectionNote(section, message)` records the failure and the section
  stays empty. Supplementary probes (`lsusb`, `xrandr`, missing `lpstat`, DMI file
  reads) are best effort and never produce a note.
- **Worker threads never touch Tk.** Collection and update checks run in daemon threads
  and deliver events through `queue.Queue`, drained by `_poll_events` via `root.after`.
- **Network access lives only in `GitHubReleaseFeed`** and only while a check runs;
  only `https://` URLs are opened by `open_url`.
- **No hardcoded user-visible text.** Menus, labels, tabs, captions, statuses, dialogs,
  column headings, and file-dialog titles go through `tr()`. Logs and README stay
  English.
- **Report is complete and deterministic.** `render_txt_report` always emits every
  section in fixed order; empty sections render `(none)`; output is UTF-8 with LF.
- **The icon PNG is loaded by Tk directly.** No Pillow at runtime; `Pillow` is only in
  the dev extra for `tools/generate_icon.py`.
- **Bundled resources resolve from the package directory.** `src/system_info/icon.png`,
  `src/system_info/icon-about.png`, and `ui/locales/*.json` are declared in
  `[tool.setuptools.package-data]` and bundled with `--collect-data=system_info`.
- **Version consistency.** `src/system_info/__init__.py`, `config.AppConfig.version`,
  `pyproject.toml`, and the README `**Version:**` line carry the same version;
  `tests/test_version.py` enforces it.
- **Pseudo filesystems are filtered.** Linux partitions skip `squashfs` and `/dev/loop`
  mounts; `lsblk` output skips `loop*` and `ram*` devices.

## Adding a UI string

1. Add the key to `src/system_info/ui/locales/en.json`.
2. Add the same key with identical `{placeholders}` to `ru.json`;
   `tests/ui/test_i18n.py` enforces identical keys and placeholders.
3. Call `tr("section.key", **kwargs)` with symbolic keys.

## Adding a snapshot section

1. Add fields/value objects in `domain/models.py` and a field on `SystemSnapshot`.
2. Collect it in `infrastructure/system_collector.py` (and a pure parser in
   `infrastructure/parsers.py` when needed), wrapped by `_safe_section` (or a
   best-effort helper for supplementary data).
3. Render it in `application/report.py`, add a tab or table in `ui/main_window.py`
   (`TAB_SPECS`), and add strings to both catalogs.
4. Extend `tests/` for parser, collector, report, and main window.

## Packaging and icons

- Build-time icons: `assets/icon.png` (Linux), `assets/icon.ico` (Windows),
  `assets/icon.icns` (macOS). The bundled window icon is
  `src/system_info/icon.png`, the 96 px About dialog icon is
  `src/system_info/icon-about.png`; the Linux package icon is
  `packaging/linux/system-info.png`.
- Release assets are installers, not raw PyInstaller binaries:
  - Linux: `.deb` and `.rpm` built by `packaging/linux/build_packages.sh`; both install
    `/usr/bin/system-info`, a desktop entry, and a 256 px icon. The RPM spec disables
    `__os_install_post` so the one-file payload is never stripped.
  - Windows: Inno Setup `setup.exe` built from `packaging/windows/system-info.iss`;
    installs `SystemInfo.exe`, Start Menu and optional desktop shortcuts, and registers
    an uninstaller.
  - macOS: a `.dmg` containing `System Info.app` and an `/Applications` symlink, created
    with `hdiutil`.
- Installers are unsigned: macOS Gatekeeper and Windows SmartScreen may warn. Do not
  claim they are signed or notarized.
- The update checker picks the installer for the running system: Linux `.deb` or
  `.rpm` via `/etc/os-release`, Windows `setup.exe`, macOS `.dmg`/`.pkg`, and the
  release page when no matching asset exists.
- The release job uploads the installer globs only — never `artifacts/**/*`.
