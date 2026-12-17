"""Main System Info window and its background workers."""

from __future__ import annotations

import logging
import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .. import __version__
from ..application.check_for_updates import CheckForUpdates
from ..application.collect_system_snapshot import CollectSystemSnapshot
from ..application.export_report import ExportTxtReport
from ..application.report import (
    format_bytes,
    format_uptime,
    suggest_report_filename,
)
from ..config import config
from ..domain.models import (
    CollectionNote,
    CollectionResult,
    SystemSnapshot,
)
from ..infrastructure.settings_store import Settings, SettingsStore
from .dialogs import AboutDialog, MessageDialog, UpdateDialog
from .i18n import LANGUAGE_NAMES, detect_system_language, set_language, tr
from .icon import load_window_icon
from .table import Column, SortableTable

logger = logging.getLogger(__name__)

POLL_INTERVAL_MS = 100


def uses_native_menubar() -> bool:
    """Return True on platforms where the native Tk menu bar renders reliably.

    Linux desktop environments (notably GNOME under XWayland) may hide the
    native Tk menu bar, so Linux keeps the embedded menu buttons.
    """
    return sys.platform.startswith("win") or sys.platform == "darwin"


def _or_dash(value: object) -> str:
    text = str(value)
    return text if text else "-"


def _yes_no(value: bool) -> str:
    return tr("common.yes") if value else tr("common.no")


TAB_SPECS: List[Dict[str, Any]] = [
    {
        "key": "summary",
        "title": "tab.summary",
        "tables": [
            {
                "key": "summary",
                "caption": None,
                "columns": [
                    Column("field", "column.summary.field", 220),
                    Column("value", "column.summary.value", 860),
                ],
            }
        ],
    },
    {
        "key": "system",
        "title": "tab.system",
        "tables": [
            {
                "key": "system",
                "caption": None,
                "columns": [
                    Column("field", "column.summary.field", 220),
                    Column("value", "column.summary.value", 860),
                ],
            }
        ],
    },
    {
        "key": "cpu",
        "title": "tab.cpu",
        "tables": [
            {
                "key": "cpu",
                "caption": None,
                "columns": [
                    Column("field", "column.summary.field", 220),
                    Column("value", "column.summary.value", 860),
                ],
            }
        ],
    },
    {
        "key": "memory",
        "title": "tab.memory",
        "tables": [
            {
                "key": "memory",
                "caption": None,
                "columns": [
                    Column("field", "column.summary.field", 220),
                    Column("value", "column.summary.value", 860),
                ],
            }
        ],
    },
    {
        "key": "storage",
        "title": "tab.storage",
        "tables": [
            {
                "key": "partitions",
                "caption": "caption.partitions",
                "columns": [
                    Column("device", "column.partition.device", 130),
                    Column("mountpoint", "column.partition.mountpoint", 140),
                    Column("filesystem", "column.partition.filesystem", 100),
                    Column("total", "column.partition.total", 100),
                    Column("used", "column.partition.used", 100),
                    Column("free", "column.partition.free", 100),
                    Column("percent", "column.partition.percent", 80),
                ],
            },
            {
                "key": "disks",
                "caption": "caption.disks",
                "columns": [
                    Column("name", "column.disk.name", 110),
                    Column("model", "column.disk.model", 220),
                    Column("serial", "column.disk.serial", 170),
                    Column("size", "column.disk.size", 100),
                    Column("type", "column.disk.type", 90),
                ],
            },
        ],
    },
    {
        "key": "graphics",
        "title": "tab.graphics",
        "tables": [
            {
                "key": "graphics",
                "caption": "caption.graphics_adapters",
                "columns": [
                    Column("name", "column.graphics.name", 260),
                    Column("vendor", "column.graphics.vendor", 150),
                    Column("memory", "column.graphics.memory", 100),
                    Column("driver", "column.graphics.driver", 150),
                    Column("driver_version", "column.graphics.driver_version", 160),
                ],
            },
            {
                "key": "displays",
                "caption": "caption.displays",
                "columns": [
                    Column("name", "column.display.name", 260),
                    Column("resolution", "column.display.resolution", 130),
                    Column("refresh", "column.display.refresh", 110, numeric=True),
                    Column("primary", "column.display.primary", 90),
                ],
            },
        ],
    },
    {
        "key": "network",
        "title": "tab.network",
        "tables": [
            {
                "key": "network",
                "caption": None,
                "columns": [
                    Column("name", "column.network.name", 110),
                    Column("mac", "column.network.mac", 140),
                    Column("ipv4", "column.network.ipv4", 150),
                    Column("ipv6", "column.network.ipv6", 190),
                    Column("mtu", "column.network.mtu", 70, numeric=True),
                    Column("speed", "column.network.speed", 110, numeric=True),
                    Column("state", "column.network.state", 90),
                ],
            }
        ],
    },
    {
        "key": "devices",
        "title": "tab.devices",
        "tables": [
            {
                "key": "devices",
                "caption": None,
                "columns": [
                    Column("bus", "column.device.bus", 70),
                    Column("name", "column.device.name", 260),
                    Column("vendor_id", "column.device.vendor_id", 100),
                    Column("product_id", "column.device.product_id", 100),
                    Column("driver", "column.device.driver", 140),
                    Column("status", "column.device.status", 100),
                    Column("detail", "column.device.detail", 180),
                ],
            }
        ],
    },
    {
        "key": "printers",
        "title": "tab.printers",
        "tables": [
            {
                "key": "printers",
                "caption": None,
                "columns": [
                    Column("name", "column.printer.name", 220),
                    Column("driver", "column.printer.driver", 200),
                    Column("port", "column.printer.port", 180),
                    Column("status", "column.printer.status", 100),
                    Column("default", "column.printer.default", 90),
                    Column("shared", "column.printer.shared", 80),
                ],
            }
        ],
    },
    {
        "key": "drivers",
        "title": "tab.drivers",
        "tables": [
            {
                "key": "drivers",
                "caption": None,
                "columns": [
                    Column("name", "column.driver.name", 220),
                    Column("version", "column.driver.version", 140),
                    Column("provider", "column.driver.provider", 180),
                    Column("date", "column.driver.date", 140),
                    Column("used_by", "column.driver.used_by", 220),
                ],
            }
        ],
    },
    {
        "key": "firmware",
        "title": "tab.firmware",
        "tables": [
            {
                "key": "firmware",
                "caption": None,
                "columns": [
                    Column("field", "column.summary.field", 220),
                    Column("value", "column.summary.value", 860),
                ],
            }
        ],
    },
]


class MainWindow:
    """Application main window."""

    def __init__(
        self,
        root: tk.Tk,
        collect_use_case: CollectSystemSnapshot,
        export_report: ExportTxtReport,
        check_for_updates: CheckForUpdates,
        settings_store: SettingsStore,
        *,
        start_collection: bool = True,
        schedule_startup_check: bool = True,
    ) -> None:
        self.root = root
        self._collect_use_case = collect_use_case
        self._export_report = export_report
        self._check_for_updates = check_for_updates
        self._settings_store = settings_store

        self._settings = settings_store.load()
        effective_language = self._settings.language or detect_system_language()
        self.language = set_language(effective_language)

        self.snapshot: Optional[SystemSnapshot] = None
        self.notes: Tuple[CollectionNote, ...] = ()
        self._events: "queue.Queue[Tuple[Any, ...]]" = queue.Queue()
        self._collection_running = False
        self._update_check_running = False
        self._closing = False
        self._startup_check_id: Optional[str] = None
        self._poll_id: Optional[str] = None
        self._about_dialog: Optional[AboutDialog] = None
        self._update_dialog: Optional[UpdateDialog] = None
        self._message_dialog: Optional[MessageDialog] = None

        self.root.title(f"{tr('app.title')} {__version__}")
        self.root.geometry(f"{config.window_width}x{config.window_height}")
        self.root.minsize(800, 500)
        self.root.columnconfigure(0, weight=1)
        ttk.Style(self.root).theme_use("clam")

        self._icon_photo = load_window_icon(root)
        self.status_var = tk.StringVar(master=root, value=tr("status.ready"))
        self.check_updates_var = tk.BooleanVar(
            master=root, value=self._settings.check_updates
        )
        self.language_var = tk.StringVar(master=root, value=self.language)

        self._build_menu()
        self._row_offset = 0 if self._native_menu else 1
        self.root.rowconfigure(self._row_offset + 1, weight=1)
        self._build_toolbar()
        self._build_status()
        self._build_tabs()
        self._set_save_enabled(False)
        self._set_refresh_enabled(True)

        self.root.protocol("WM_DELETE_WINDOW", self.close)
        self.root.bind("<F5>", lambda event: self.refresh())
        self.root.bind("<Control-s>", lambda event: self.save_report())
        self.root.bind("<Control-S>", lambda event: self.save_report())
        self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_events)

        if start_collection:
            self.refresh()
        if schedule_startup_check and self.check_updates_var.get():
            self._startup_check_id = self.root.after(
                config.update_check_startup_delay_ms, self._maybe_check_updates
            )

    # --- Construction ---

    def _build_menu(self) -> None:
        self._native_menu = uses_native_menubar()
        if self._native_menu:
            self._menubar = tk.Menu(self.root, tearoff=0)
            menu_parent = self._menubar
        else:
            self._menubar = ttk.Frame(self.root, padding=(4, 2))
            self._menubar.grid(row=0, column=0, sticky="ew")
            menu_parent = self.root

        self._file_menu = tk.Menu(menu_parent, tearoff=0)
        self._file_menu.add_command(
            label=tr("menu.file.save"), command=self.save_report
        )
        language_menu = tk.Menu(self._file_menu, tearoff=0)
        for code, name in LANGUAGE_NAMES:
            language_menu.add_radiobutton(
                label=name,
                value=code,
                variable=self.language_var,
                command=self._on_language_selected,
            )
        self._file_menu.add_cascade(label=tr("menu.file.language"), menu=language_menu)
        self._file_menu.add_separator()
        self._file_menu.add_command(label=tr("menu.file.exit"), command=self.close)
        if self._native_menu:
            self._menubar.add_cascade(label=tr("menu.file"), menu=self._file_menu)
        else:
            ttk.Menubutton(
                self._menubar, text=tr("menu.file"), menu=self._file_menu
            ).pack(side=tk.LEFT)

        self._view_menu = tk.Menu(menu_parent, tearoff=0)
        self._view_menu.add_command(label=tr("menu.view.refresh"), command=self.refresh)
        if self._native_menu:
            self._menubar.add_cascade(label=tr("menu.view"), menu=self._view_menu)
        else:
            ttk.Menubutton(
                self._menubar, text=tr("menu.view"), menu=self._view_menu
            ).pack(side=tk.LEFT)

        self._help_menu = tk.Menu(menu_parent, tearoff=0)
        self._help_menu.add_command(
            label=tr("menu.help.check_updates"), command=self.check_updates_now
        )
        self._help_menu.add_checkbutton(
            label=tr("menu.help.check_updates_auto"),
            variable=self.check_updates_var,
            command=self._on_toggle_check_updates,
        )
        self._help_menu.add_separator()
        self._help_menu.add_command(label=tr("menu.help.about"), command=self.show_about)
        if self._native_menu:
            self._menubar.add_cascade(label=tr("menu.help"), menu=self._help_menu)
            self.root.config(menu=self._menubar)
        else:
            ttk.Menubutton(
                self._menubar, text=tr("menu.help"), menu=self._help_menu
            ).pack(side=tk.LEFT)

    def _build_toolbar(self) -> None:
        toolbar = ttk.Frame(self.root, padding=(8, 6))
        toolbar.grid(row=self._row_offset, column=0, sticky="ew")
        self.refresh_button = ttk.Button(
            toolbar, text=tr("toolbar.refresh"), command=self.refresh
        )
        self.refresh_button.pack(side=tk.LEFT)
        self.save_button = ttk.Button(
            toolbar, text=tr("toolbar.save"), command=self.save_report
        )
        self.save_button.pack(side=tk.LEFT, padx=(8, 0))

    def _build_status(self) -> None:
        statusbar = ttk.Frame(self.root, padding=(8, 4))
        statusbar.grid(row=self._row_offset + 2, column=0, sticky="ew")
        self.status_label = ttk.Label(
            statusbar, textvariable=self.status_var, anchor="w"
        )
        self.status_label.pack(fill=tk.X, expand=True)

    def _build_tabs(self) -> None:
        self.notebook = ttk.Notebook(self.root)
        self.notebook.grid(
            row=self._row_offset + 1, column=0, sticky="nsew", padx=8, pady=(0, 6)
        )
        self.tables: Dict[str, SortableTable] = {}
        for spec in TAB_SPECS:
            frame = ttk.Frame(self.notebook, padding=(6, 6))
            self.notebook.add(frame, text=tr(spec["title"]))
            frame.columnconfigure(0, weight=1)
            groups = spec["tables"]
            for row_index, group in enumerate(groups):
                if len(groups) > 1:
                    ttk.Label(frame, text=tr(group["caption"])).grid(
                        row=row_index * 2, column=0, sticky="w", pady=(0, 2)
                    )
                frame.rowconfigure(row_index * 2 + 1, weight=1)
                table = SortableTable(frame, group["columns"])
                table.grid(
                    row=row_index * 2 + 1,
                    column=0,
                    sticky="nsew",
                    pady=(0, 6),
                )
                self.tables[group["key"]] = table

    # --- Enable/disable ---

    def _set_save_enabled(self, enabled: bool) -> None:
        self.save_button.state(["!disabled"] if enabled else ["disabled"])
        self._file_menu.entryconfigure(
            0, state=tk.NORMAL if enabled else tk.DISABLED
        )

    def _set_refresh_enabled(self, enabled: bool) -> None:
        self.refresh_button.state(["!disabled"] if enabled else ["disabled"])

    # --- Collection ---

    def refresh(self) -> None:
        """Start a background snapshot collection."""
        if self._collection_running:
            return
        self._collection_running = True
        self._set_refresh_enabled(False)
        self.status_var.set(tr("status.collecting"))
        threading.Thread(target=self._collection_worker, daemon=True).start()

    def _collection_worker(self) -> None:
        try:
            result = self._collect_use_case.execute()
        except Exception as exc:
            logger.info("Collection failed: %s", exc)
            self._events.put(("collect", None, str(exc) or exc.__class__.__name__))
            return
        self._events.put(("collect", result, None))

    def _poll_events(self) -> None:
        if self._closing:
            return
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            self._handle_event(event)
        if not self._closing:
            self._poll_id = self.root.after(POLL_INTERVAL_MS, self._poll_events)

    def _handle_event(self, event: Tuple[Any, ...]) -> None:
        kind = event[0]
        if kind == "collect":
            _, result, error = event
            self._on_collection_finished(result, error)
        elif kind == "update":
            _, manual, info, error = event
            self._on_update_result(manual, info, error)

    def _on_collection_finished(
        self, result: Optional[CollectionResult], error: Optional[str]
    ) -> None:
        self._collection_running = False
        self._set_refresh_enabled(True)
        if error:
            self.status_var.set(tr("status.collection_failed", error=error))
            self._message_dialog = MessageDialog.show_error(
                tr("dialog.error.collect_title"),
                tr("dialog.error.collect_message", error=error),
                parent=self.root,
            )
            return
        if result is not None:
            self.apply_collection_result(result)

    def apply_collection_result(self, result: CollectionResult) -> None:
        """Render a completed snapshot and enable export."""
        self.snapshot = result.snapshot
        self.notes = result.notes
        self._render_snapshot(result.snapshot, result.notes)
        self._set_save_enabled(True)
        self.status_var.set(
            tr(
                "status.collected",
                time=result.snapshot.host.captured_at.strftime("%H:%M:%S"),
                devices=len(result.snapshot.devices),
                printers=len(result.snapshot.printers),
            )
        )

    # --- Rendering ---

    def _set_table_rows(self, key: str, rows: Sequence[Sequence[str]]) -> None:
        table = self.tables[key]
        if not rows:
            cells = [tr("common.none")] + [""] * (len(table.columns) - 1)
            table.set_rows([cells])
        else:
            table.set_rows(rows)

    def _render_snapshot(
        self, snapshot: SystemSnapshot, notes: Sequence[CollectionNote]
    ) -> None:
        host = snapshot.host
        details = snapshot.system
        cpu = snapshot.cpu
        memory = snapshot.memory

        summary_rows: List[Tuple[str, str]] = [
            (tr("summary.hostname"), host.hostname),
            (tr("summary.os"), f"{host.os_name} {host.os_version}".strip()),
            (
                tr("summary.captured"),
                host.captured_at.isoformat(sep=" ", timespec="seconds"),
            ),
            (
                tr("summary.cpu_cores"),
                tr(
                    "summary.cpu_cores_value",
                    physical=cpu.physical_cores,
                    logical=cpu.logical_cores,
                ),
            ),
            (tr("summary.memory"), format_bytes(memory.total_bytes)),
            (tr("summary.partitions"), str(len(snapshot.partitions))),
            (tr("summary.disks"), str(len(snapshot.disks))),
            (tr("summary.graphics"), str(len(snapshot.graphics))),
            (tr("summary.displays"), str(len(snapshot.displays))),
            (tr("summary.network"), str(len(snapshot.network))),
            (tr("summary.devices"), str(len(snapshot.devices))),
            (tr("summary.printers"), str(len(snapshot.printers))),
            (tr("summary.drivers"), str(len(snapshot.drivers))),
            (tr("summary.notes"), str(len(notes))),
        ]
        for note in notes:
            summary_rows.append(
                (tr("summary.note_row", section=note.section), note.message)
            )
        self._set_table_rows("summary", summary_rows)

        boot_time = (
            details.boot_time.isoformat(sep=" ", timespec="seconds")
            if details.boot_time is not None
            else ""
        )
        system_rows = [
            (tr("system.name"), _or_dash(details.name)),
            (tr("system.kernel"), _or_dash(details.kernel)),
            (tr("system.architecture"), _or_dash(details.architecture)),
            (tr("system.build"), _or_dash(details.build)),
            (tr("system.boot_time"), _or_dash(boot_time)),
            (tr("system.uptime"), format_uptime(details.uptime_seconds)),
            (tr("system.user"), _or_dash(details.username)),
            (
                tr("system.users"),
                ", ".join(details.logged_in_users) or tr("common.none"),
            ),
            (tr("system.timezone"), _or_dash(details.timezone)),
            (tr("system.locale"), _or_dash(details.locale)),
        ]
        self._set_table_rows("system", system_rows)

        cpu_rows = [
            (tr("cpu.model"), _or_dash(cpu.model)),
            (tr("cpu.vendor"), _or_dash(cpu.vendor)),
            (tr("cpu.physical_cores"), str(cpu.physical_cores)),
            (tr("cpu.logical_cores"), str(cpu.logical_cores)),
            (tr("cpu.frequency"), f"{cpu.frequency_mhz:.0f}"),
            (tr("cpu.max_frequency"), f"{cpu.max_frequency_mhz:.0f}"),
            (tr("cpu.usage"), f"{cpu.usage_percent:.1f}"),
            (tr("cpu.architecture"), _or_dash(cpu.architecture)),
        ]
        self._set_table_rows("cpu", cpu_rows)

        memory_rows = [
            (tr("memory.total"), format_bytes(memory.total_bytes)),
            (tr("memory.available"), format_bytes(memory.available_bytes)),
            (tr("memory.used"), format_bytes(memory.used_bytes)),
            (tr("memory.free"), format_bytes(memory.free_bytes)),
            (tr("memory.usage"), f"{memory.percent:.1f}"),
            (tr("memory.swap_total"), format_bytes(memory.swap_total_bytes)),
            (tr("memory.swap_used"), format_bytes(memory.swap_used_bytes)),
            (tr("memory.swap_free"), format_bytes(memory.swap_free_bytes)),
            (tr("memory.swap_usage"), f"{memory.swap_percent:.1f}"),
        ]
        self._set_table_rows("memory", memory_rows)

        partition_rows = [
            (
                partition.device,
                partition.mountpoint,
                _or_dash(partition.filesystem),
                format_bytes(partition.total_bytes),
                format_bytes(partition.used_bytes),
                format_bytes(partition.free_bytes),
                f"{partition.percent:.1f}%",
            )
            for partition in snapshot.partitions
        ]
        self._set_table_rows("partitions", partition_rows)

        disk_rows = [
            (
                disk.name,
                _or_dash(disk.model),
                _or_dash(disk.serial),
                format_bytes(disk.size_bytes),
                _or_dash(disk.kind),
            )
            for disk in snapshot.disks
        ]
        self._set_table_rows("disks", disk_rows)

        graphics_rows = [
            (
                adapter.name,
                _or_dash(adapter.vendor),
                format_bytes(adapter.memory_bytes)
                if adapter.memory_bytes
                else "-",
                _or_dash(adapter.driver),
                _or_dash(adapter.driver_version),
            )
            for adapter in snapshot.graphics
        ]
        self._set_table_rows("graphics", graphics_rows)

        display_rows = [
            (
                display.name,
                _or_dash(display.resolution),
                str(display.refresh_hz)
                if display.refresh_hz is not None
                else "-",
                _yes_no(display.primary),
            )
            for display in snapshot.displays
        ]
        self._set_table_rows("displays", display_rows)

        network_rows = [
            (
                adapter.name,
                _or_dash(adapter.mac_address),
                ", ".join(adapter.ipv4) or "-",
                ", ".join(adapter.ipv6) or "-",
                str(adapter.mtu),
                str(adapter.speed_mbps),
                tr("state.up") if adapter.is_up else tr("state.down"),
            )
            for adapter in snapshot.network
        ]
        self._set_table_rows("network", network_rows)

        device_rows = [
            (
                device.bus,
                device.name,
                _or_dash(device.vendor_id),
                _or_dash(device.product_id),
                _or_dash(device.driver),
                _or_dash(device.status),
                _or_dash(device.detail),
            )
            for device in snapshot.devices
        ]
        self._set_table_rows("devices", device_rows)

        printer_rows = [
            (
                printer.name,
                _or_dash(printer.driver),
                _or_dash(printer.port),
                _or_dash(printer.status),
                _yes_no(printer.is_default),
                _yes_no(printer.is_shared),
            )
            for printer in snapshot.printers
        ]
        self._set_table_rows("printers", printer_rows)

        driver_rows = [
            (
                driver.name,
                _or_dash(driver.version),
                _or_dash(driver.provider),
                _or_dash(driver.date),
                _or_dash(driver.used_by),
            )
            for driver in snapshot.drivers
        ]
        self._set_table_rows("drivers", driver_rows)

        firmware = snapshot.firmware
        firmware_rows = [
            (tr("firmware.bios_vendor"), _or_dash(firmware.bios_vendor)),
            (tr("firmware.bios_version"), _or_dash(firmware.bios_version)),
            (tr("firmware.bios_date"), _or_dash(firmware.bios_date)),
            (tr("firmware.board_vendor"), _or_dash(firmware.board_vendor)),
            (tr("firmware.board_name"), _or_dash(firmware.board_name)),
            (tr("firmware.board_version"), _or_dash(firmware.board_version)),
            (tr("firmware.product_name"), _or_dash(firmware.product_name)),
            (tr("firmware.serial"), _or_dash(firmware.serial)),
        ]
        self._set_table_rows("firmware", firmware_rows)

    # --- Export ---

    def save_report(self) -> None:
        """Ask for a destination and export the current snapshot."""
        if self.snapshot is None:
            return
        initial = suggest_report_filename(
            self.snapshot.host.hostname, self.snapshot.host.captured_at
        )
        chosen = filedialog.asksaveasfilename(
            parent=self.root,
            title=tr("dialog.save.title"),
            initialfile=initial,
            defaultextension=".txt",
            filetypes=[
                (tr("dialog.save.filetype_txt"), "*.txt"),
                (tr("dialog.save.filetype_all"), "*.*"),
            ],
        )
        if not chosen:
            return
        try:
            destination = self._export_report.execute(
                self.snapshot, self.notes, Path(chosen)
            )
        except Exception as exc:
            logger.info("Could not save the report: %s", exc)
            self._message_dialog = MessageDialog.show_error(
                tr("dialog.error.save_title"),
                tr("dialog.error.save_message", error=exc),
                parent=self.root,
            )
            return
        self.status_var.set(tr("status.saved", path=str(destination)))

    # --- Settings and menus ---

    def _save_settings(self) -> None:
        try:
            self._settings_store.save(self._settings)
        except OSError as exc:
            logger.warning("Could not save settings: %s", exc)

    def _on_language_selected(self) -> None:
        selected = self.language_var.get()
        self._settings = Settings(
            language=selected,
            check_updates=bool(self.check_updates_var.get()),
        )
        self._save_settings()
        self._message_dialog = MessageDialog.show_info(
            tr("dialog.language.title"),
            tr("dialog.language.message"),
            parent=self.root,
        )

    def _on_toggle_check_updates(self) -> None:
        self._settings = Settings(
            language=self._settings.language,
            check_updates=bool(self.check_updates_var.get()),
        )
        self._save_settings()

    def show_about(self) -> None:
        """Show the About dialog."""
        self._about_dialog = AboutDialog(self.root)

    # --- Update checks ---

    def _maybe_check_updates(self) -> None:
        if not self.check_updates_var.get():
            return
        self._start_update_check(manual=False)

    def check_updates_now(self) -> None:
        """Run an update check requested from the Help menu."""
        self._start_update_check(manual=True)

    def _start_update_check(self, manual: bool) -> None:
        if self._update_check_running:
            return
        if not manual and not self.check_updates_var.get():
            return
        self._update_check_running = True
        if manual:
            self.status_var.set(tr("status.checking_updates"))
        threading.Thread(
            target=self._update_worker, args=(manual,), daemon=True
        ).start()

    def _update_worker(self, manual: bool) -> None:
        try:
            info = self._check_for_updates.execute()
        except Exception as exc:
            logger.info("Update check failed: %s", exc)
            self._events.put(("update", manual, None, str(exc) or exc.__class__.__name__))
            return
        self._events.put(("update", manual, info, None))

    def _on_update_result(self, manual: bool, info, error: Optional[str]) -> None:
        self._update_check_running = False
        checking_text = tr("status.checking_updates")
        if manual and self.status_var.get() == checking_text:
            self.status_var.set(tr("status.ready"))
        if error:
            if manual:
                self._message_dialog = MessageDialog.show_warning(
                    tr("dialog.update_failed.title"),
                    tr("dialog.update_failed.message", error=error),
                    parent=self.root,
                )
            return
        if info is not None:
            self._update_dialog = UpdateDialog(self.root, info)
        elif manual:
            self._message_dialog = MessageDialog.show_info(
                tr("dialog.update_latest.title"),
                tr("dialog.update_latest.message", version=__version__),
                parent=self.root,
            )

    # --- Lifecycle ---

    def close(self) -> None:
        """Cancel scheduled callbacks and destroy the window."""
        if self._closing:
            return
        self._closing = True
        for after_id in (self._startup_check_id, self._poll_id):
            if after_id is not None:
                self.root.after_cancel(after_id)
        self.root.destroy()
