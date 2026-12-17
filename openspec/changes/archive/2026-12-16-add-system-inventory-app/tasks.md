# Tasks

## 1. Domain layer

- [x] 1.1 Create `domain/models.py` with frozen system value objects, `SystemSnapshot`,
  `CollectionResult`, and `CollectionNote`; verify defaults and immutability in
  `tests/domain/test_models.py`.
- [x] 1.2 Create `domain/release.py` with `Version`, `PlatformTarget`, `ReleaseAsset`,
  `Release`, `UpdateInfo`, and `select_download_url`; verify in
  `tests/domain/test_release.py` version parsing/comparison and asset preference order.

## 2. Application layer

- [x] 2.1 Create `application/ports.py`, `application/collect_system_snapshot.py`,
  `application/report.py`, `application/export_report.py`, and
  `application/check_for_updates.py`; verify collection delegation, report rendering
  (all sections, empty sections, notes, byte/uptime formatting, filename suggestion),
  export writing, and update comparison in `tests/application/`.

## 3. Infrastructure layer

- [x] 3.1 Create `infrastructure/command_runner.py`, `infrastructure/parsers.py`, and
  `infrastructure/system_collector.py`: psutil/platform snapshot collection, Linux
  os-release/cpuinfo/DMI/lsblk/lspci/lsusb/xrandr/lpstat/lsmod parsers, macOS
  sw_vers/sysctl/system_profiler/kmutil/lpstat parsers, Windows PowerShell parsers,
  best-effort probes, and graceful notes; verify every parser and collector branch with
  fakes and fixtures in `tests/infrastructure/`.
- [x] 3.2 Create `infrastructure/github_release_feed.py`, `infrastructure/platform_info.py`,
  and `infrastructure/browser.py`; verify payload parsing, HTTPS/timeout/size guard,
  target mapping, deb/rpm detection, and URL opening in `tests/infrastructure/`.
- [x] 3.3 Create `infrastructure/settings_store.py` and `infrastructure/report_writer.py`;
  verify defaults, round-trip, corrupt/invalid files, atomic write, and UTF-8 newline
  output in `tests/infrastructure/`.

## 4. UI layer

- [x] 4.1 Create `ui/i18n.py`, `ui/locales/en.json`, `ui/locales/ru.json`; verify
  translation, fallback, placeholder formatting, OS-locale detection, and identical
  catalog keys/placeholders in `tests/ui/test_i18n.py`.
- [x] 4.2 Create `ui/icon.py`, `ui/positioning.py`, `ui/dialogs.py`, `ui/table.py`; verify
  icon path/loading, centered geometry, About/Update/Message dialogs, and sortable table
  in `tests/ui/`.
- [x] 4.3 Create `ui/main_window.py` and `app.py`; verify tabs, dual-table tabs,
  rendering every section, background collection, refresh, save-as-TXT flow, language
  switch, automatic update toggle, manual/automatic update checks, and menus in
  `tests/ui/test_main_window.py`.
- [x] 4.4 Create `ui/logging_config.py` and verify rotating/file logging in
  `tests/ui/test_logging_config.py`.

## 5. Assets and packaging

- [x] 5.1 Add `tools/generate_icon.py`, generate `assets/icon.{png,ico,icns}`,
  `src/system_info/icon.png`, and `packaging/linux/system-info.png`; capture a real
  window screenshot into `assets/screenshot.png`; verify icon test loads the bundled PNG.
- [x] 5.2 Add `packaging/linux/{build_packages.sh,system-info.spec,system-info.desktop,system-info.png}`,
  `packaging/windows/system-info.iss`, and the macOS disk-image step; verify `bash -n`
  and a local `.deb` build.
- [x] 5.3 Add `pyproject.toml`, `requirements.txt`, `Makefile`, `main.py`, `.gitignore`,
  `LICENSE.md`, `README.md`, `GLOSSARY.md`, `docs/adr/`, and `tests/test_version.py`;
  verify editable install and version consistency.

## 6. CI, release and OpenSpec

- [x] 6.1 Add `.github/workflows/build.yml` mirroring the sibling pipeline with System
  Info artifact names; verify YAML parses and local PyInstaller smoke build starts.
- [x] 6.2 Run the full suite with 100% branch coverage; fix all failures.
- [x] 6.3 Create public GitHub repository `PavlenkoEvgeniy/python-system-info`, push
  `master` and `feat/initial-app`, open and merge PR, tag `v0.1.0`, push tag, and confirm
  the release job publishes all four installer families.
- [x] 6.4 Archive this change into
  `openspec/changes/archive/2026-12-16-add-system-inventory-app/` and copy the
  capability specs into `openspec/specs/`.
