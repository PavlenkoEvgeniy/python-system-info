import threading
import time
from datetime import datetime, timezone

from system_info import __version__
from system_info.application.export_report import ExportTxtReport
from system_info.application.report import suggest_report_filename
from system_info.domain.models import (
    CollectionNote,
    CollectionResult,
    CpuInfo,
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    MemoryInfo,
    NetworkAdapter,
    Partition,
    Printer,
    SystemDetails,
    SystemSnapshot,
)
from system_info.domain.release import UpdateInfo
from system_info.infrastructure.report_writer import FileReportWriter
from system_info.infrastructure.settings_store import Settings
from system_info.ui import main_window as mw
from system_info.ui.dialogs import UpdateDialog
from system_info.ui.i18n import tr
from system_info.ui.main_window import MainWindow


class FakeCollect:
    def __init__(self, result=None, error=None, gate=None):
        self.result = result
        self.error = error
        self.gate = gate
        self.calls = 0

    def execute(self):
        self.calls += 1
        if self.gate is not None:
            self.gate.wait(2)
        if self.error is not None:
            raise self.error
        return self.result


class FakeExport:
    def __init__(self, error=None):
        self.error = error
        self.calls = []

    def execute(self, snapshot, notes, destination):
        if self.error is not None:
            raise self.error
        self.calls.append((snapshot, notes, destination))
        return destination


class FakeCheck:
    def __init__(self, info=None, error=None, gate=None):
        self.info = info
        self.error = error
        self.gate = gate
        self.calls = 0

    def execute(self):
        self.calls += 1
        if self.gate is not None:
            self.gate.wait(2)
        if self.error is not None:
            raise self.error
        return self.info


class MemorySettingsStore:
    def __init__(self, settings=None, save_error=None):
        self.settings = Settings(language="en", check_updates=True) if settings is None else settings
        self.save_error = save_error
        self.saved = []

    def load(self):
        return self.settings

    def save(self, settings):
        self.saved.append(settings)
        if self.save_error is not None:
            raise self.save_error
        self.settings = settings


def make_window(
    root,
    *,
    settings=None,
    collect=None,
    export=None,
    check=None,
    store=None,
    start_collection=False,
    schedule_startup_check=False,
):
    return MainWindow(
        root,
        collect or FakeCollect(),
        export or FakeExport(),
        check or FakeCheck(),
        store or MemorySettingsStore(settings),
        start_collection=start_collection,
        schedule_startup_check=schedule_startup_check,
    )


def rows(table):
    return [tuple(table.tree.item(item, "values")) for item in table.tree.get_children()]


def pump(root, predicate, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        root.update()
        if predicate():
            return True
        time.sleep(0.01)
    root.update()
    return predicate()


def test_initial_layout_and_save_disabled(tk_root):
    window = make_window(tk_root)
    assert tk_root.title() == f"System Info {__version__}"
    assert window._startup_check_id is None
    assert len(window.tables) == 13
    assert window.notebook.index("end") == 11
    assert window.save_button.instate(["disabled"])
    assert window.refresh_button.instate(["!disabled"])
    assert window._file_menu.entrycget(0, "state") == "disabled"
    assert window.status_var.get() == tr("status.ready")
    assert window._poll_id is not None
    assert tk_root.winfo_exists()
    tk_root.update_idletasks()
    window.close()


def test_language_auto_detection_and_explicit_setting(tk_root, monkeypatch):
    monkeypatch.setattr(mw, "detect_system_language", lambda: "ru")
    store = MemorySettingsStore(Settings(language=None, check_updates=True))
    window = make_window(tk_root, store=store)
    assert window.language == "ru"
    assert window.notebook.tab(0, "text") == "Сводка"
    assert window._settings.language is None
    window.close()


def test_apply_collection_result_renders_all_sections(tk_root, sample_result):
    window = make_window(tk_root)
    window.apply_collection_result(sample_result)
    assert window.snapshot is sample_result.snapshot
    assert window.notes == sample_result.notes
    assert window.save_button.instate(["!disabled"])
    assert window._file_menu.entrycget(0, "state") == "normal"
    assert window.status_var.get() == tr(
        "status.collected", time="09:05:07", devices=2, printers=2
    )

    summary = rows(window.tables["summary"])
    assert summary[0] == ("Hostname", "test-host")
    assert summary[1] == ("Operating system", "Linux 6.8.0")
    assert summary[2] == ("Captured at", "2026-12-16 09:05:07+00:00")
    assert ("CPU cores", "4 physical / 8 logical") in summary
    assert ("Memory", "16.0 GB") in summary
    assert ("Devices", "2") in summary
    assert ("Note (Printers)", "lpstat missing") in summary

    system = rows(window.tables["system"])
    assert ("Name", "Ubuntu 24.04 LTS") in system
    assert ("Kernel", "6.8.0") in system
    assert ("Boot time", "2026-12-16 08:00:00+00:00") in system
    assert ("Uptime", "1h 5m") in system
    assert ("User", "alice") in system
    assert ("Logged-in users", "alice, bob") in system

    cpu = rows(window.tables["cpu"])
    assert ("Model", "Intel(R) Core(TM) i7") in cpu
    assert ("Vendor", "GenuineIntel") in cpu
    assert ("Physical cores", "4") in cpu
    assert ("Logical cores", "8") in cpu
    assert ("Current frequency (MHz)", "2600") in cpu
    assert ("Usage (%)", "12.5") in cpu

    memory = rows(window.tables["memory"])
    assert ("Total", "16.0 GB") in memory
    assert ("Usage (%)", "50.0") in memory
    assert ("Swap used", "512.0 MB") in memory

    assert rows(window.tables["partitions"]) == [
        ("/dev/sda2", "/", "ext4", "100.0 GB", "40.0 GB", "60.0 GB", "40.0%")
    ]
    assert rows(window.tables["disks"]) == [
        ("sda", "Samsung SSD 860", "S123", "500.0 GB", "disk")
    ]
    assert rows(window.tables["graphics"]) == [
        ("NVIDIA GTX", "NVIDIA", "4.0 GB", "nvidia", "580.1")
    ]
    assert rows(window.tables["displays"]) == [
        ("eDP-1", "1920x1080", "60", "Yes"),
        ("HDMI-1", "2560x1440", "-", "No"),
    ]
    assert rows(window.tables["network"]) == [
        ("eth0", "00:11:22:33:44:55", "192.168.1.10", "fe80::1", "1500", "1000", "up")
    ]
    assert rows(window.tables["devices"]) == [
        ("PCI", "VGA controller", "10de", "139b", "nvidia", "OK", "01:00.0"),
        ("USB", "Mouse", "046d", "c52b", "-", "-", "Bus 001 Device 003"),
    ]
    assert rows(window.tables["printers"]) == [
        ("HP_LaserJet", "HP LaserJet 1020", "ipp://printer", "idle", "Yes", "No"),
        ("PDF", "-", "-", "disabled", "No", "Yes"),
    ]
    assert rows(window.tables["drivers"]) == [
        ("nvidia", "580.1", "NVIDIA", "2026-01-01", "nvidia_drm")
    ]
    firmware = rows(window.tables["firmware"])
    assert ("BIOS vendor", "American Megatrends") in firmware
    assert ("Serial number", "SN123") in firmware
    window.close()


def test_empty_snapshot_renders_none_and_dashes(tk_root, empty_snapshot):
    window = make_window(tk_root)
    window.apply_collection_result(CollectionResult(empty_snapshot))
    assert rows(window.tables["summary"])[-1] == ("Notes", "0")
    for key in (
        "partitions",
        "disks",
        "graphics",
        "displays",
        "network",
        "devices",
        "printers",
        "drivers",
    ):
        assert rows(window.tables[key])[0][0] == "(none)"
    assert ("Name", "-") in rows(window.tables["system"])
    assert ("Uptime", "-") in rows(window.tables["system"])
    assert ("Logged-in users", "(none)") in rows(window.tables["system"])
    assert ("Boot time", "-") in rows(window.tables["system"])
    assert ("Model", "-") in rows(window.tables["cpu"])

    snapshot = SystemSnapshot(
        host=empty_snapshot.host,
        system=SystemDetails(),
        cpu=CpuInfo(),
        memory=MemoryInfo(),
        partitions=(
            Partition("/dev/sda1", "/", filesystem="", total_bytes=10, used_bytes=4, free_bytes=6, percent=40.0),
        ),
        graphics=(GraphicsAdapter("GPU", vendor="", memory_bytes=0),),
        displays=(Display("D", resolution="", refresh_hz=None, primary=False),),
        network=(NetworkAdapter("lo", is_up=False),),
        devices=(HardwareDevice("USB", "Device"),),
        printers=(Printer("P"),),
        drivers=(Driver("mod"),),
        firmware=FirmwareInfo(),
    )
    window.apply_collection_result(CollectionResult(snapshot))
    assert rows(window.tables["partitions"])[0] == (
        "/dev/sda1",
        "/",
        "-",
        "10 B",
        "4 B",
        "6 B",
        "40.0%",
    )
    assert rows(window.tables["graphics"])[0] == ("GPU", "-", "-", "-", "-")
    assert rows(window.tables["displays"])[0] == ("D", "-", "-", "No")
    assert rows(window.tables["network"])[0] == ("lo", "-", "-", "-", "0", "0", "down")
    assert rows(window.tables["devices"])[0] == ("USB", "Device", "-", "-", "-", "-", "-")
    assert rows(window.tables["printers"])[0] == ("P", "-", "-", "-", "No", "No")
    assert rows(window.tables["drivers"])[0] == ("mod", "-", "-", "-", "-")
    assert ("BIOS vendor", "-") in rows(window.tables["firmware"])
    window.close()


def test_refresh_runs_in_background_and_ignores_reentry(tk_root, sample_result):
    gate = threading.Event()
    collect = FakeCollect(result=sample_result, gate=gate)
    window = make_window(tk_root, collect=collect)
    window.refresh()
    assert window._collection_running
    assert window.status_var.get() == tr("status.collecting")
    assert window.refresh_button.instate(["disabled"])
    window.refresh()
    assert collect.calls == 1
    gate.set()
    assert pump(tk_root, lambda: window.snapshot is not None)
    assert collect.calls == 1
    assert not window._collection_running
    assert window.refresh_button.instate(["!disabled"])
    assert window.save_button.instate(["!disabled"])
    window.close()


def test_refresh_error_shows_dialog_and_keeps_save_disabled(tk_root):
    collect = FakeCollect(error=RuntimeError("boom"))
    window = make_window(tk_root, collect=collect)
    window.refresh()
    assert pump(tk_root, lambda: window._message_dialog is not None)
    assert window.status_var.get() == tr("status.collection_failed", error="boom")
    assert window.snapshot is None
    assert window.save_button.instate(["disabled"])
    assert window.refresh_button.instate(["!disabled"])
    window._message_dialog.window.destroy()
    window.close()


def test_start_collection_on_init(tk_root, sample_result):
    window = make_window(tk_root, collect=FakeCollect(result=sample_result), start_collection=True)
    assert pump(tk_root, lambda: window.snapshot is not None)
    assert window.snapshot is sample_result.snapshot
    window.close()


def test_collection_worker_error_with_empty_message(tk_root):
    window = make_window(tk_root, collect=FakeCollect(error=RuntimeError()))
    window._collection_worker()
    assert window._events.get_nowait() == ("collect", None, "RuntimeError")
    window.close()


def test_collection_finished_without_result_and_event_handling(tk_root):
    window = make_window(tk_root)
    window._collection_running = True
    window._on_collection_finished(None, None)
    assert not window._collection_running
    assert window.snapshot is None
    window._handle_event(("unknown",))
    window._closing = True
    window._poll_events()
    window._closing = False

    def close_on_event(event):
        window._closing = True

    window._handle_event = close_on_event
    window._events.put(("any",))
    window._closing = False
    window._poll_events()
    assert window._closing
    window._closing = False
    window.close()
    window.close()


def test_save_report_flow(tk_root, sample_result, tmp_path, monkeypatch):
    store = MemorySettingsStore(Settings(language="en", check_updates=True))
    export = ExportTxtReport(FileReportWriter())
    window = make_window(tk_root, export=export, store=store)
    calls = []
    monkeypatch.setattr(
        mw.filedialog,
        "asksaveasfilename",
        lambda **kwargs: calls.append(kwargs) or "",
    )
    window.save_report()
    assert calls == []

    window.apply_collection_result(sample_result)
    window.save_report()
    assert len(calls) == 1
    assert calls[0]["initialfile"] == suggest_report_filename(
        "test-host", sample_result.snapshot.host.captured_at
    )
    assert calls[0]["defaultextension"] == ".txt"

    destination = tmp_path / "report.txt"
    monkeypatch.setattr(
        mw.filedialog,
        "asksaveasfilename",
        lambda **kwargs: str(destination),
    )
    window.save_report()
    assert destination.exists()
    text = destination.read_text(encoding="utf-8")
    assert "System Info" in text
    assert "test-host" in text
    assert window.status_var.get() == tr("status.saved", path=str(destination))
    window.close()


def test_save_report_error_shows_dialog(tk_root, sample_result, monkeypatch):
    export = FakeExport(error=OSError("disk full"))
    window = make_window(tk_root, export=export)
    window.apply_collection_result(sample_result)
    monkeypatch.setattr(
        mw.filedialog, "asksaveasfilename", lambda **kwargs: "/tmp/out.txt"
    )
    window.save_report()
    assert window._message_dialog is not None
    window._message_dialog.window.destroy()
    window.close()


def test_language_selection_and_update_preference(tk_root):
    store = MemorySettingsStore(Settings(language="en", check_updates=True))
    window = make_window(tk_root, store=store)

    window.language_var.set("ru")
    window._on_language_selected()
    assert store.saved[-1] == Settings(language="ru", check_updates=True)
    assert window._message_dialog is not None
    window._message_dialog.window.destroy()

    window.check_updates_var.set(False)
    window._on_toggle_check_updates()
    assert store.saved[-1] == Settings(language="ru", check_updates=False)

    window._settings_store = MemorySettingsStore(
        Settings(language="en", check_updates=True), save_error=OSError("read-only")
    )
    window._on_toggle_check_updates()
    window.close()


def test_show_about(tk_root):
    window = make_window(tk_root)
    window.show_about()
    assert window._about_dialog is not None
    assert window._about_dialog.window.winfo_exists()
    window._about_dialog.window.destroy()
    window.close()


def test_update_result_branches(tk_root):
    info = UpdateInfo("0.2.0", "https://example.test/setup.exe", "https://github.com/release")
    window = make_window(tk_root)

    window._update_check_running = True
    window._on_update_result(False, None, None)
    assert not window._update_check_running
    assert window._message_dialog is None and window._update_dialog is None

    window._on_update_result(False, info, None)
    assert isinstance(window._update_dialog, UpdateDialog)
    window._update_dialog.window.destroy()
    window._update_dialog = None

    window._on_update_result(False, None, "offline")
    assert window._message_dialog is None

    window.status_var.set(tr("status.ready"))
    window._on_update_result(True, None, "offline")
    assert window.status_var.get() == tr("status.ready")
    assert window._message_dialog is not None
    window._message_dialog.window.destroy()
    window._message_dialog = None

    window.status_var.set(tr("status.checking_updates"))
    window._on_update_result(True, None, None)
    assert window.status_var.get() == tr("status.ready")
    assert window._message_dialog is not None
    window._message_dialog.window.destroy()
    window._message_dialog = None

    window.status_var.set(tr("status.checking_updates"))
    window._on_update_result(True, info, None)
    assert window.status_var.get() == tr("status.ready")
    assert isinstance(window._update_dialog, UpdateDialog)
    window._update_dialog.window.destroy()
    window.close()


def test_manual_update_check_thread(tk_root):
    info = UpdateInfo("0.2.0", "https://example.test/setup.exe", "https://github.com/release")
    gate = threading.Event()
    check = FakeCheck(info=info, gate=gate)
    window = make_window(tk_root, check=check)
    window.check_updates_now()
    assert window.status_var.get() == tr("status.checking_updates")
    window.check_updates_now()
    assert check.calls == 1
    gate.set()
    assert pump(tk_root, lambda: window._update_dialog is not None)
    assert window.status_var.get() == tr("status.ready")
    assert not window._update_check_running
    window._update_dialog.window.destroy()
    window.close()


def test_manual_update_check_errors(tk_root):
    check = FakeCheck(error=RuntimeError("offline"))
    window = make_window(tk_root, check=check)
    window.check_updates_now()
    assert pump(tk_root, lambda: window._message_dialog is not None)
    assert window.status_var.get() == tr("status.ready")
    window._message_dialog.window.destroy()
    check.error = RuntimeError()
    window._update_worker(manual=True)
    assert window._events.get_nowait() == ("update", True, None, "RuntimeError")
    window.close()


def test_automatic_update_check_and_disabled(tk_root):
    check = FakeCheck(error=RuntimeError("offline"))
    window = make_window(tk_root, check=check)
    window.check_updates_var.set(False)
    window._maybe_check_updates()
    window._start_update_check(manual=False)
    assert check.calls == 0
    assert window._message_dialog is None

    window.check_updates_var.set(True)
    window._start_update_check(manual=False)
    assert pump(tk_root, lambda: not window._update_check_running)
    assert check.calls == 1
    assert window._message_dialog is None and window._update_dialog is None
    window.close()


def test_startup_update_check_scheduling(tk_root, monkeypatch):
    monkeypatch.setattr(mw.config, "update_check_startup_delay_ms", 10)
    info = UpdateInfo("0.2.0", "https://example.test/setup.exe", "https://github.com/release")
    check = FakeCheck(info=info)
    store = MemorySettingsStore(Settings(language="en", check_updates=True))
    window = make_window(
        tk_root,
        check=check,
        store=store,
        schedule_startup_check=True,
    )
    assert window._startup_check_id is not None
    assert pump(tk_root, lambda: window._update_dialog is not None)
    assert check.calls == 1
    window._update_dialog.window.destroy()
    window.close()


def test_startup_update_check_disabled(tk_root):
    store = MemorySettingsStore(Settings(language="en", check_updates=False))
    window = make_window(tk_root, store=store, schedule_startup_check=True)
    assert window._startup_check_id is None
    window.close()


def test_uses_native_menubar_by_platform(monkeypatch):
    monkeypatch.setattr(mw.sys, "platform", "win32")
    assert mw.uses_native_menubar()
    monkeypatch.setattr(mw.sys, "platform", "darwin")
    assert mw.uses_native_menubar()
    monkeypatch.setattr(mw.sys, "platform", "linux")
    assert not mw.uses_native_menubar()


def test_native_menubar_on_windows_and_macos(tk_root, monkeypatch):
    monkeypatch.setattr(mw, "uses_native_menubar", lambda: True)
    window = make_window(tk_root)
    assert window._native_menu
    assert tk_root.cget("menu")
    assert window._file_menu.entrycget(0, "state") == "disabled"
    assert window._menubar.entrycget(0, "label") == tr("menu.file")
    window.close()


def test_embedded_menubar_fallback(tk_root, monkeypatch):
    monkeypatch.setattr(mw, "uses_native_menubar", lambda: False)
    window = make_window(tk_root)
    assert not window._native_menu
    assert not tk_root.cget("menu")
    assert window._menubar.winfo_exists()
    window.close()
