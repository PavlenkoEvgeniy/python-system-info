"""Pure parsers for platform-specific command and file output."""

from __future__ import annotations

import csv
import io
import json
import re
import string
from typing import Any, Callable, Dict, List, Optional, Tuple

from ..domain.models import (
    DiskDevice,
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    Printer,
)

_PCI_HEADER_RE = re.compile(
    r"^([0-9a-fA-F]{2,4}(?::[0-9a-fA-F]{2}){1,2}\.[0-7])\s+([^:]+):\s+(.+)$"
)
_PCI_ID_RE = re.compile(r"\[([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\]")
_PCI_REV_RE = re.compile(r"\s*\(rev [^)]*\)\s*$")
_LSUSB_RE = re.compile(
    r"^Bus\s+(\d+)\s+Device\s+(\d+):\s+ID\s+([0-9a-fA-F]{4}):([0-9a-fA-F]{4})\s*(.*)$"
)
_LPSTAT_DEFAULT_RE = re.compile(r"default destination:\s*(\S+)")
_LPSTAT_DEVICE_RE = re.compile(r"^device for\s+(\S+):\s*(.*)$")
_LPSTAT_PRINTER_RE = re.compile(r"^printer\s+(\S+)\s+(.*)$")
_XRANDR_MONITOR_RE = re.compile(
    r"^\s*\d+:\s+([+*]*)(\S+)\s+(\d+)/\d+x(\d+)/\d+[+-]\d+[+-]\d+"
)
_MAC_SIZE_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(KB|MB|GB|TB)", re.IGNORECASE)
_MAC_REFRESH_RE = re.compile(r"@\s*(\d+(?:\.\d+)?)\s*Hz", re.IGNORECASE)
_SIZE_UNITS = {"KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4}
_HEX_ID_RE = re.compile(r"0x([0-9a-fA-F]+)")
_KMUTIL_RE = re.compile(
    r"^\s*\d+\s+\d+\s+\S+\s+\S+\s+\S+\s+(\S+)\s+\(([^)]*)\)"
)
_GRAPHICS_CLASSES = (
    "vga compatible controller",
    "3d controller",
    "display controller",
)
def _text(value: object) -> str:
    """Return a stripped string for string values, else an empty string."""
    return value.strip() if isinstance(value, str) else ""


def _int(value: object) -> int:
    """Convert a JSON value to int, returning 0 when it is not numeric."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _json_payload(text: str) -> Any:
    """Decode JSON text, tolerating a leading UTF-8 BOM and invalid input."""
    try:
        return json.loads(text.lstrip("\ufeff"))
    except (AttributeError, TypeError, ValueError):
        return None


def _json_list(text: str, key: str) -> List[Any]:
    """Decode a JSON object and return its list property ``key``."""
    payload = _json_payload(text)
    if not isinstance(payload, dict):
        return []
    value = payload.get(key)
    return value if isinstance(value, list) else []


def normalize_mac(value: str) -> str:
    """Return a lower-case colon MAC address, or an empty string if invalid."""
    text = (value or "").strip()
    if not text or text == "(incomplete)":
        return ""
    parts = re.split(r"[:-]", text)
    if len(parts) != 6:
        return ""
    for part in parts:
        if not part or len(part) > 2 or any(ch not in string.hexdigits for ch in part):
            return ""
    return ":".join(f"{int(part, 16):02x}" for part in parts)


def parse_os_release(text: str) -> str:
    """Return a human-readable distribution name from ``/etc/os-release``."""
    values: Dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition("=")
        if not separator:
            continue
        values[key.strip()] = value.strip().strip('"')
    pretty = values.get("PRETTY_NAME", "")
    if pretty:
        return pretty
    return " ".join(
        part for part in (values.get("NAME", ""), values.get("VERSION_ID", "")) if part
    )


def parse_sw_vers(text: str) -> str:
    """Return ``macOS <version>`` from ``sw_vers`` output."""
    values: Dict[str, str] = {}
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            continue
        normalized = key.strip()
        if normalized in ("ProductName", "ProductVersion"):
            values[normalized] = value.strip()
    return " ".join(
        part
        for part in (values.get("ProductName", ""), values.get("ProductVersion", ""))
        if part
    )


def parse_proc_cpuinfo(text: str) -> Tuple[str, str]:
    """Return (model, vendor) from Linux ``/proc/cpuinfo``."""
    model = ""
    vendor = ""
    for line in text.splitlines():
        key, separator, value = line.partition(":")
        if not separator:
            continue
        key = key.strip()
        clean = value.strip()
        if key == "model name" and not model:
            model = clean
        elif key == "vendor_id" and not vendor:
            vendor = clean
        elif key == "Hardware" and not model:
            model = clean
    return model, vendor


def parse_lsblk_disks(text: str) -> Tuple[DiskDevice, ...]:
    """Parse ``lsblk -J -b -d`` JSON output into physical disks."""
    devices: List[DiskDevice] = []
    for item in _json_list(text, "blockdevices"):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("name"))
        if not name or name.startswith(("loop", "ram")):
            continue
        devices.append(
            DiskDevice(
                name=name,
                model=_text(item.get("model")),
                serial=_text(item.get("serial")),
                size_bytes=_int(item.get("size")),
                kind=_text(item.get("type")),
            )
        )
    return tuple(devices)


def _pci_blocks(text: str) -> List[Dict[str, str]]:
    """Split ``lspci -nnk`` output into per-device dictionaries."""
    blocks: List[Dict[str, str]] = []
    current: Optional[Dict[str, str]] = None
    for raw_line in text.splitlines():
        if not raw_line.strip():
            continue
        if raw_line[0].isspace():
            if current is not None:
                key, separator, value = raw_line.strip().partition(":")
                if separator and key.strip() == "Kernel driver in use":
                    current["driver"] = value.strip()
            continue
        if current is not None:
            blocks.append(current)
            current = None
        match = _PCI_HEADER_RE.match(raw_line)
        if match is None:
            continue
        slot, device_class, raw_name = match.groups()
        name = " ".join(_PCI_REV_RE.sub("", _PCI_ID_RE.sub("", raw_name)).split())
        if not name:
            continue
        id_match = _PCI_ID_RE.search(raw_name)
        vendor_id = id_match.group(1).lower() if id_match else ""
        product_id = id_match.group(2).lower() if id_match else ""
        current = {
            "slot": slot,
            "class": device_class.strip().lower(),
            "name": name,
            "vendor_id": vendor_id,
            "product_id": product_id,
            "driver": "",
        }
    if current is not None:
        blocks.append(current)
    return blocks


def parse_pci_devices(text: str) -> Tuple[HardwareDevice, ...]:
    """Parse ``lspci -nnk`` output into PCI devices."""
    return tuple(
        HardwareDevice(
            bus="PCI",
            name=block["name"],
            vendor_id=block["vendor_id"],
            product_id=block["product_id"],
            driver=block["driver"],
            detail=block["slot"],
        )
        for block in _pci_blocks(text)
    )


def parse_pci_graphics(text: str) -> Tuple[GraphicsAdapter, ...]:
    """Extract VGA/3D/display controllers from ``lspci -nnk`` output."""
    adapters: List[GraphicsAdapter] = []
    for block in _pci_blocks(text):
        if any(token in block["class"] for token in _GRAPHICS_CLASSES):
            adapters.append(
                GraphicsAdapter(name=block["name"], driver=block["driver"])
            )
    return tuple(adapters)


def parse_lsusb(text: str) -> Tuple[HardwareDevice, ...]:
    """Parse ``lsusb`` output into USB devices."""
    devices: List[HardwareDevice] = []
    for line in text.splitlines():
        match = _LSUSB_RE.match(line.strip())
        if match is None:
            continue
        bus, number, vendor_id, product_id, description = match.groups()
        devices.append(
            HardwareDevice(
                bus="USB",
                name=description.strip() or "Unknown USB device",
                vendor_id=vendor_id.lower(),
                product_id=product_id.lower(),
                detail=f"Bus {bus} Device {number}",
            )
        )
    return tuple(devices)


def parse_lsmod(
    text: str, version_for: Optional[Callable[[str], str]] = None
) -> Tuple[Driver, ...]:
    """Parse ``lsmod`` output into kernel modules."""
    drivers: List[Driver] = []
    for line in text.splitlines():
        fields = line.split(None, 3)
        if len(fields) < 2 or fields[0] == "Module":
            continue
        name = fields[0]
        used_by = fields[3].strip() if len(fields) > 3 else ""
        version = version_for(name) if version_for is not None else ""
        drivers.append(Driver(name=name, version=version, used_by=used_by))
    return tuple(drivers)


def _printer_status(text: str) -> str:
    lowered = text.lower()
    if "now printing" in lowered:
        return "printing"
    if "is idle" in lowered:
        return "idle"
    if "disabled" in lowered:
        return "disabled"
    return "unknown"


def parse_lpstat(
    printers_text: str, devices_text: str = "", default_text: str = ""
) -> Tuple[Printer, ...]:
    """Combine ``lpstat -lp``, ``-v`` and ``-d`` output into printers."""
    devices: Dict[str, str] = {}
    for line in devices_text.splitlines():
        match = _LPSTAT_DEVICE_RE.match(line.strip())
        if match is not None:
            devices[match.group(1)] = match.group(2).strip()
    default_match = _LPSTAT_DEFAULT_RE.search(default_text)
    default_name = default_match.group(1) if default_match else ""
    printers: List[Printer] = []
    current: Optional[Dict[str, str]] = None

    def flush() -> None:
        if current is None:
            return
        name = current["name"]
        printers.append(
            Printer(
                name=name,
                driver=current.get("driver", ""),
                port=devices.get(name, ""),
                status=current.get("status", ""),
                is_default=name == default_name,
            )
        )

    for raw_line in printers_text.splitlines():
        match = _LPSTAT_PRINTER_RE.match(raw_line.strip())
        if match is not None:
            flush()
            current = {
                "name": match.group(1),
                "status": _printer_status(match.group(2)),
            }
            continue
        if current is not None and raw_line[:1].isspace():
            key, separator, value = raw_line.strip().partition(":")
            if separator and key.strip() == "Description":
                current["driver"] = value.strip()
    flush()
    return tuple(printers)


def parse_xrandr_monitors(text: str) -> Tuple[Display, ...]:
    """Parse ``xrandr --listmonitors`` output."""
    displays: List[Display] = []
    for line in text.splitlines():
        match = _XRANDR_MONITOR_RE.match(line)
        if match is None:
            continue
        flags, name, width, height = match.groups()
        displays.append(
            Display(
                name=name,
                resolution=f"{width}x{height}",
                primary="*" in flags,
            )
        )
    return tuple(displays)


def _parse_size_text(value: object) -> int:
    match = _MAC_SIZE_RE.search(_text(value))
    if match is None:
        return 0
    number, unit = match.groups()
    return int(float(number) * _SIZE_UNITS[unit.upper()])


def parse_macos_displays(
    text: str,
) -> Tuple[Tuple[GraphicsAdapter, ...], Tuple[Display, ...]]:
    """Parse ``system_profiler SPDisplaysDataType -json`` output."""
    adapters: List[GraphicsAdapter] = []
    displays: List[Display] = []
    for item in _json_list(text, "SPDisplaysDataType"):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("_name")) or _text(item.get("sppci_model"))
        vendor = _text(item.get("spdisplays_vendor")) or _text(item.get("sppci_vendor"))
        for prefix in ("spdisplays_vendor_", "sppci_vendor_"):
            if vendor.startswith(prefix):
                vendor = vendor[len(prefix) :]
        if name:
            adapters.append(
                GraphicsAdapter(
                    name=name,
                    vendor=vendor,
                    memory_bytes=_parse_size_text(item.get("spdisplays_vram")),
                )
            )
        raw_displays = item.get("spdisplays_ndrvs")
        if not isinstance(raw_displays, list):
            continue
        for raw in raw_displays:
            if not isinstance(raw, dict):
                continue
            display_name = _text(raw.get("_name"))
            if not display_name:
                continue
            resolution = _text(raw.get("_spdisplays_pixels"))
            if not resolution:
                resolution = (
                    _text(raw.get("spdisplays_resolution")).split("@")[0].strip()
                )
            refresh_text = _text(raw.get("_spdisplays_resolution")) or _text(
                raw.get("spdisplays_resolution")
            )
            refresh_match = _MAC_REFRESH_RE.search(refresh_text)
            refresh = int(float(refresh_match.group(1))) if refresh_match else None
            displays.append(
                Display(
                    name=display_name,
                    resolution=resolution,
                    refresh_hz=refresh,
                    primary=_text(raw.get("spdisplays_main"))
                    in ("spdisplays_yes", "yes"),
                )
            )
    return tuple(adapters), tuple(displays)


def _mac_hex_id(value: object) -> str:
    match = _HEX_ID_RE.search(_text(value))
    if match is None:
        return ""
    return match.group(1).lower().zfill(4)


def parse_macos_usb(text: str) -> Tuple[HardwareDevice, ...]:
    """Parse ``system_profiler SPUSBDataType -json`` output."""
    devices: List[HardwareDevice] = []

    def walk(items: List[Any]) -> None:
        for item in items:
            if not isinstance(item, dict):
                continue
            vendor_id = _mac_hex_id(item.get("vendor_id"))
            product_id = _mac_hex_id(item.get("product_id"))
            if vendor_id or product_id:
                devices.append(
                    HardwareDevice(
                        bus="USB",
                        name=_text(item.get("_name")) or "USB device",
                        vendor_id=vendor_id,
                        product_id=product_id,
                        detail=_text(item.get("serial_num")),
                    )
                )
            children = item.get("_items")
            if isinstance(children, list):
                walk(children)

    walk(_json_list(text, "SPUSBDataType"))
    return tuple(devices)


def parse_macos_pci(text: str) -> Tuple[HardwareDevice, ...]:
    """Parse ``system_profiler SPPCIDataType -json`` output."""
    devices: List[HardwareDevice] = []
    for item in _json_list(text, "SPPCIDataType"):
        if not isinstance(item, dict):
            continue
        name = _text(item.get("_name"))
        if not name:
            continue
        devices.append(
            HardwareDevice(
                bus="PCI",
                name=name,
                vendor_id=_text(item.get("sppci_vendor")),
                product_id=_text(item.get("sppci_device_id")),
                detail=_text(item.get("sppci_device_type")),
            )
        )
    return tuple(devices)


def parse_macos_hardware(text: str) -> FirmwareInfo:
    """Parse ``system_profiler SPHardwareDataType -json`` output."""
    items = _json_list(text, "SPHardwareDataType")
    if not items or not isinstance(items[0], dict):
        return FirmwareInfo()
    item = items[0]
    return FirmwareInfo(
        bios_vendor="Apple",
        bios_version=_text(item.get("boot_rom_version")),
        board_vendor="Apple",
        board_name=_text(item.get("model_identifier")),
        board_version=_text(item.get("chip_type")),
        product_name=_text(item.get("model_name")) or _text(item.get("machine_name")),
        serial=_text(item.get("serial_number")),
    )


def parse_macos_drivers(text: str) -> Tuple[Driver, ...]:
    """Parse ``kmutil showloaded --list-only`` output."""
    drivers: List[Driver] = []
    for line in text.splitlines():
        match = _KMUTIL_RE.match(line)
        if match is None:
            continue
        drivers.append(
            Driver(name=match.group(1), version=match.group(2).strip())
        )
    return tuple(drivers)


_REGISTRY_DATE_RE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")


def normalize_registry_date(value: object) -> str:
    """Convert a registry ``MM/DD/YYYY`` BIOS date to ISO, else return the text."""
    text = _text(value)
    match = _REGISTRY_DATE_RE.match(text)
    if match is None:
        return text
    month, day, year = match.groups()
    return f"{year}-{int(month):02d}-{int(day):02d}"


def parse_driverquery_csv(text: str) -> Tuple[Driver, ...]:
    """Parse ``driverquery /fo csv`` output into drivers."""
    drivers: List[Driver] = []
    rows = csv.reader(io.StringIO(text))
    next(rows, None)
    for row in rows:
        if len(row) < 4:
            continue
        module = row[0].strip()
        display = row[1].strip()
        link_date = row[3].strip()
        name = display or module
        if not name:
            continue
        drivers.append(Driver(name=name, date=link_date))
    return tuple(drivers)
