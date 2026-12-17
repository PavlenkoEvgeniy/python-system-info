"""Pure plain-text report rendering over a system snapshot."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Iterable, List, Optional, Sequence, Tuple

from .. import __version__
from ..domain.models import (
    CollectionNote,
    CpuInfo,
    FirmwareInfo,
    MemoryInfo,
    SystemSnapshot,
)

SEPARATOR = "=" * 80


def format_bytes(value: int) -> str:
    """Format a byte count with binary units and one decimal place."""
    size = float(max(0, int(value)))
    if size < 1024:
        return f"{int(size)} B"
    for unit in ("KB", "MB", "GB", "TB", "PB"):
        size /= 1024.0
        if size < 1024.0 or unit == "PB":
            return f"{size:.1f} {unit}"
    return f"{size:.1f} PB"  # pragma: no cover - the loop always returns


def format_uptime(seconds: Optional[int]) -> str:
    """Format an uptime in seconds as a short d/h/m/s string."""
    if seconds is None:
        return "-"
    days, remainder = divmod(max(0, int(seconds)), 86400)
    hours, remainder = divmod(remainder, 3600)
    minutes, secs = divmod(remainder, 60)
    parts: List[str] = []
    if days:
        parts.append(f"{days}d")
    if days or hours:
        parts.append(f"{hours}h")
    if days or hours or minutes:
        parts.append(f"{minutes}m")
    if not parts:
        parts.append(f"{secs}s")
    return " ".join(parts)


def _table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> List[str]:
    row_list = [[str(cell) for cell in row] for row in rows]
    widths = [
        max([len(str(header))] + [len(row[index]) for row in row_list])
        for index, header in enumerate(headers)
    ]
    all_rows = [[str(header) for header in headers]] + row_list
    lines = [
        "  ".join(cell.ljust(widths[index]) for index, cell in enumerate(row)).rstrip()
        for row in all_rows
    ]
    rule = "  ".join("-" * width for width in widths)
    lines.insert(1, rule)
    return lines


def _section(title: str) -> List[str]:
    return [SEPARATOR, title.upper(), SEPARATOR]


def _or_dash(value: object) -> str:
    text = str(value)
    return text if text else "-"


def _yes_no(value: bool) -> str:
    return "yes" if value else "no"


def _percent(value: float) -> str:
    return f"{value:.1f}%"


def _render_fields(pairs: Sequence[Tuple[str, str]]) -> List[str]:
    return _table(["Field", "Value"], [[label, _or_dash(value)] for label, value in pairs])


def _render_system(snapshot: SystemSnapshot) -> List[str]:
    details = snapshot.system
    boot = (
        details.boot_time.isoformat(sep=" ", timespec="seconds")
        if details.boot_time is not None
        else ""
    )
    return _render_fields(
        [
            ("Name", details.name),
            ("Kernel", details.kernel),
            ("Architecture", details.architecture),
            ("Build", details.build),
            ("Boot time", boot),
            ("Uptime", format_uptime(details.uptime_seconds)),
            ("User", details.username),
            ("Logged-in users", ", ".join(details.logged_in_users)),
            ("Timezone", details.timezone),
            ("Locale", details.locale),
        ]
    )


def _render_cpu(cpu: CpuInfo) -> List[str]:
    return _render_fields(
        [
            ("Model", cpu.model),
            ("Vendor", cpu.vendor),
            ("Physical cores", str(cpu.physical_cores)),
            ("Logical cores", str(cpu.logical_cores)),
            ("Current frequency (MHz)", f"{cpu.frequency_mhz:.0f}"),
            ("Max frequency (MHz)", f"{cpu.max_frequency_mhz:.0f}"),
            ("Usage (%)", f"{cpu.usage_percent:.1f}"),
            ("Architecture", cpu.architecture),
        ]
    )


def _render_memory(memory: MemoryInfo) -> List[str]:
    return _render_fields(
        [
            ("Total", format_bytes(memory.total_bytes)),
            ("Available", format_bytes(memory.available_bytes)),
            ("Used", format_bytes(memory.used_bytes)),
            ("Free", format_bytes(memory.free_bytes)),
            ("Usage (%)", f"{memory.percent:.1f}"),
            ("Swap total", format_bytes(memory.swap_total_bytes)),
            ("Swap used", format_bytes(memory.swap_used_bytes)),
            ("Swap free", format_bytes(memory.swap_free_bytes)),
            ("Swap usage (%)", f"{memory.swap_percent:.1f}"),
        ]
    )


def _render_partitions(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.partitions:
        return ["(none)"]
    rows = [
        [
            partition.device,
            partition.mountpoint,
            _or_dash(partition.filesystem),
            format_bytes(partition.total_bytes),
            format_bytes(partition.used_bytes),
            format_bytes(partition.free_bytes),
            _percent(partition.percent),
        ]
        for partition in snapshot.partitions
    ]
    return _table(
        ["Device", "Mountpoint", "Filesystem", "Total", "Used", "Free", "Use %"],
        rows,
    )


def _render_disks(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.disks:
        return ["(none)"]
    rows = [
        [
            disk.name,
            _or_dash(disk.model),
            _or_dash(disk.serial),
            format_bytes(disk.size_bytes),
            _or_dash(disk.kind),
        ]
        for disk in snapshot.disks
    ]
    return _table(["Name", "Model", "Serial", "Size", "Type"], rows)


def _render_graphics(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.graphics:
        return ["(none)"]
    rows = [
        [
            adapter.name,
            _or_dash(adapter.vendor),
            format_bytes(adapter.memory_bytes) if adapter.memory_bytes else "-",
            _or_dash(adapter.driver),
            _or_dash(adapter.driver_version),
        ]
        for adapter in snapshot.graphics
    ]
    return _table(["Name", "Vendor", "Memory", "Driver", "Driver version"], rows)


def _render_displays(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.displays:
        return ["(none)"]
    rows = [
        [
            display.name,
            _or_dash(display.resolution),
            str(display.refresh_hz) if display.refresh_hz is not None else "-",
            _yes_no(display.primary),
        ]
        for display in snapshot.displays
    ]
    return _table(["Name", "Resolution", "Refresh (Hz)", "Primary"], rows)


def _render_network(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.network:
        return ["(none)"]
    rows = [
        [
            adapter.name,
            _or_dash(adapter.mac_address),
            ", ".join(adapter.ipv4) or "-",
            ", ".join(adapter.ipv6) or "-",
            str(adapter.mtu),
            str(adapter.speed_mbps),
            "up" if adapter.is_up else "down",
        ]
        for adapter in snapshot.network
    ]
    return _table(
        ["Name", "MAC", "IPv4", "IPv6", "MTU", "Speed (Mbps)", "State"], rows
    )


def _render_devices(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.devices:
        return ["(none)"]
    rows = [
        [
            device.bus,
            device.name,
            _or_dash(device.vendor_id),
            _or_dash(device.product_id),
            _or_dash(device.driver),
            _or_dash(device.status),
            _or_dash(device.detail),
        ]
        for device in snapshot.devices
    ]
    return _table(
        ["Bus", "Name", "Vendor ID", "Product ID", "Driver", "Status", "Detail"], rows
    )


def _render_printers(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.printers:
        return ["(none)"]
    rows = [
        [
            printer.name,
            _or_dash(printer.driver),
            _or_dash(printer.port),
            _or_dash(printer.status),
            _yes_no(printer.is_default),
            _yes_no(printer.is_shared),
        ]
        for printer in snapshot.printers
    ]
    return _table(["Name", "Driver", "Port", "Status", "Default", "Shared"], rows)


def _render_drivers(snapshot: SystemSnapshot) -> List[str]:
    if not snapshot.drivers:
        return ["(none)"]
    rows = [
        [
            driver.name,
            _or_dash(driver.version),
            _or_dash(driver.provider),
            _or_dash(driver.date),
            _or_dash(driver.used_by),
        ]
        for driver in snapshot.drivers
    ]
    return _table(["Name", "Version", "Provider", "Date", "Used by"], rows)


def _render_firmware(firmware: FirmwareInfo) -> List[str]:
    return _render_fields(
        [
            ("BIOS vendor", firmware.bios_vendor),
            ("BIOS version", firmware.bios_version),
            ("BIOS date", firmware.bios_date),
            ("Board vendor", firmware.board_vendor),
            ("Board name", firmware.board_name),
            ("Board version", firmware.board_version),
            ("Product name", firmware.product_name),
            ("Serial number", firmware.serial),
        ]
    )


def _render_notes(notes: Sequence[CollectionNote]) -> List[str]:
    if not notes:
        return ["(none)"]
    return [f"- [{note.section}] {note.message}" for note in notes]


def render_txt_report(
    snapshot: SystemSnapshot,
    notes: Sequence[CollectionNote] = (),
    app_version: str = __version__,
) -> str:
    """Render the complete snapshot as a plain-text report."""
    host = snapshot.host
    lines: List[str] = [
        f"System Info {app_version} - System Report",
        f"Generated: {host.captured_at.isoformat(sep=' ', timespec='seconds')}",
        f"Host: {host.hostname}",
        (f"OS: {host.os_name} {host.os_version}").rstrip(),
    ]
    sections = [
        ("System", _render_system(snapshot)),
        ("CPU", _render_cpu(snapshot.cpu)),
        ("Memory", _render_memory(snapshot.memory)),
        ("Partitions", _render_partitions(snapshot)),
        ("Disks", _render_disks(snapshot)),
        ("Graphics", _render_graphics(snapshot)),
        ("Displays", _render_displays(snapshot)),
        ("Network", _render_network(snapshot)),
        ("Devices", _render_devices(snapshot)),
        ("Printers", _render_printers(snapshot)),
        ("Drivers", _render_drivers(snapshot)),
        ("Firmware", _render_firmware(snapshot.firmware)),
        ("Notes", _render_notes(notes)),
    ]
    for title, body in sections:
        lines.append("")
        lines.extend(_section(title))
        lines.extend(body)
    return "\n".join(lines) + "\n"


def suggest_report_filename(hostname: str, moment: datetime) -> str:
    """Build a safe timestamped default report filename."""
    safe = re.sub(r"[^A-Za-z0-9._-]+", "-", hostname.strip()).strip("-") or "host"
    return f"system-info-{safe}-{moment.strftime('%Y%m%d-%H%M%S')}.txt"
