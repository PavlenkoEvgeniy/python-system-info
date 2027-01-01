"""Read Windows hardware identity without PowerShell or WMI.

Only the standard library is used: ``winreg`` on Windows, ``ctypes`` for
Win32 calls, and the standard ``driverquery`` utility for driver dates.
Modules are injected for tests and loaded lazily at runtime.
"""

from __future__ import annotations

import ctypes
import os
import re
import struct
from typing import Any, Dict, List, Tuple

from ..domain.models import (
    DiskDevice,
    Display,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    Printer,
)
from .parsers import normalize_registry_date

_FIRMWARE_KEY = r"HARDWARE\DESCRIPTION\System\BIOS"
_PROCESSOR_KEY = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"
_DISPLAY_CLASS_KEY = (
    r"SYSTEM\CurrentControlSet\Control\Class"
    r"\{4d36e968-e325-11ce-bfc1-08002be10318}"
)
_PRINTERS_KEY = r"SYSTEM\CurrentControlSet\Control\Print\Printers"
_DEFAULT_PRINTER_KEY = r"Software\Microsoft\Windows NT\CurrentVersion\Windows"
_ENUM_KEY = r"SYSTEM\CurrentControlSet\Enum"
_FIRMWARE_VALUES = (
    "BIOSVendor",
    "BIOSVersion",
    "BIOSReleaseDate",
    "BaseBoardManufacturer",
    "BaseBoardProduct",
    "BaseBoardVersion",
    "SystemProductName",
)
_MAX_DISKS = 32
_IOCTL_STORAGE_QUERY_PROPERTY = 0x002D1400
_IOCTL_DISK_GET_LENGTH_INFO = 0x0007405C
_STORAGE_DEVICE_PROPERTY = 0
_STORAGE_SEEK_PENALTY_PROPERTY = 7
_CM_GETIDLIST_FILTER_PRESENT = 0x00000100
_SMBIOS_PROVIDER = 0x52534D42
_VID_PID_RE = re.compile(
    r"VID_([0-9A-Fa-f]{4}).*?PID_([0-9A-Fa-f]{4})", re.IGNORECASE
)
_PCI_IDS_RE = re.compile(
    r"VEN_([0-9A-Fa-f]{4}).*?DEV_([0-9A-Fa-f]{4})", re.IGNORECASE
)


def _load_winreg() -> Any:
    try:
        import winreg
    except ImportError:
        return None
    return winreg


def _load_user32() -> Any:
    if os.name != "nt":
        return None
    try:
        return ctypes.windll.user32
    except Exception:
        return None


def _load_kernel32() -> Any:
    if os.name != "nt":
        return None
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateFileW.restype = ctypes.c_void_p
        kernel32.DeviceIoControl.restype = ctypes.c_int
        kernel32.CloseHandle.restype = ctypes.c_int
        kernel32.GetSystemFirmwareTable.restype = ctypes.c_uint32
        return kernel32
    except Exception:
        return None


def _load_cfgmgr() -> Any:
    if os.name != "nt":
        return None
    try:
        return ctypes.windll.cfgmgr32
    except Exception:
        return None


class _Kernel32Backend:
    """Thin kernel32 wrapper for physical-drive DeviceIoControl queries."""

    def __init__(self, kernel32: Any) -> None:
        self._kernel32 = kernel32

    def open_device(self, path: str) -> Any:
        handle = self._kernel32.CreateFileW(
            ctypes.c_wchar_p(path), 0, 3, None, 3, 0, None
        )
        if handle in (None, 0, -1, ctypes.c_void_p(-1).value):
            return None
        return int(handle)

    def close(self, handle: Any) -> None:
        self._kernel32.CloseHandle(handle)

    def ioctl(
        self, handle: Any, code: int, in_buffer: bytes, out_size: int
    ) -> bytes:
        input_buffer = (
            ctypes.create_string_buffer(in_buffer) if in_buffer else None
        )
        output = ctypes.create_string_buffer(out_size)
        returned = ctypes.c_uint32(0)
        ok = self._kernel32.DeviceIoControl(
            handle,
            code,
            input_buffer,
            len(in_buffer),
            output,
            out_size,
            ctypes.byref(returned),
            None,
        )
        if not ok:
            return b""
        return output.raw[: returned.value]


class _CfgMgrBackend:
    """Thin cfgmgr32 wrapper listing present PnP device instance IDs."""

    def __init__(self, cfgmgr: Any) -> None:
        self._cfgmgr = cfgmgr

    def present_device_ids(self) -> Tuple[str, ...]:
        length = ctypes.c_uint32(0)
        status = self._cfgmgr.CM_Get_Device_ID_List_SizeW(
            ctypes.byref(length), None, _CM_GETIDLIST_FILTER_PRESENT
        )
        if int(status) != 0 or length.value <= 1:
            return ()
        buffer = ctypes.create_string_buffer(length.value * 2)
        status = self._cfgmgr.CM_Get_Device_ID_ListW(
            None,
            buffer,
            length.value,
            _CM_GETIDLIST_FILTER_PRESENT,
        )
        if int(status) != 0:
            return ()
        text = buffer.raw.decode("utf-16-le", errors="ignore")
        return tuple(part for part in text.split("\x00") if part)


def _open_key(winreg_module: Any, root_name: str, path: str) -> Any:
    try:
        return winreg_module.OpenKey(getattr(winreg_module, root_name), path)
    except OSError:
        return None


def _query(winreg_module: Any, key: Any, name: str) -> Any:
    try:
        value, _kind = winreg_module.QueryValueEx(key, name)
    except OSError:
        return None
    return value


def _text(value: Any) -> str:
    return value.strip() if isinstance(value, str) else ""


def _subkeys(winreg_module: Any, key: Any) -> List[str]:
    names: List[str] = []
    index = 0
    while True:
        try:
            names.append(winreg_module.EnumKey(key, index))
        except OSError:
            break
        index += 1
    return names


def _memory_bytes(winreg_module: Any, key: Any) -> int:
    for name in (
        "HardwareInformation.qwMemorySize",
        "HardwareInformation.MemorySize",
    ):
        value = _query(winreg_module, key, name)
        if isinstance(value, bytes):
            return int.from_bytes(value[:8], "little")
        if isinstance(value, int) and not isinstance(value, bool) and value > 0:
            return value
    return 0


def _read_smbios(kernel32: Any) -> bytes:
    if kernel32 is None:
        return b""
    try:
        size = int(kernel32.GetSystemFirmwareTable(_SMBIOS_PROVIDER, 0, None, 0))
        if size <= 0:
            return b""
        buffer = ctypes.create_string_buffer(size)
        written = int(
            kernel32.GetSystemFirmwareTable(
                _SMBIOS_PROVIDER, 0, buffer, size
            )
        )
        if written <= 0:
            return b""
        return buffer.raw[:written]
    except Exception:
        return b""


def _smbios_value(
    formatted: bytes, strings: List[str], index_offset: int
) -> str:
    if index_offset >= len(formatted):
        return ""
    index = formatted[index_offset]
    if 1 <= index <= len(strings):
        return strings[index - 1].strip()
    return ""


def parse_smbios(data: bytes) -> FirmwareInfo:
    """Parse a raw SMBIOS table (GetSystemFirmwareTable 'RSMB')."""
    if len(data) < 8:
        return FirmwareInfo()
    length = int.from_bytes(data[4:8], "little")
    table = data[8 : 8 + length]
    if len(table) < length:
        table = data[8:]
    fields: Dict[int, Dict[str, str]] = {}
    offset = 0
    while offset + 4 <= len(table):
        record_type = table[offset]
        record_length = table[offset + 1]
        if record_length < 4 or offset + record_length > len(table):
            break
        formatted = table[offset : offset + record_length]
        strings_start = offset + record_length
        end = table.find(b"\x00\x00", strings_start)
        if end == -1:
            string_block = table[strings_start:]
            next_offset = len(table)
        else:
            string_block = table[strings_start:end]
            next_offset = end + 2
        strings = (
            [
                part.decode("latin-1", errors="replace")
                for part in string_block.split(b"\x00")
            ]
            if string_block
            else []
        )
        if record_type == 0:
            fields[0] = {
                "bios_vendor": _smbios_value(formatted, strings, 4),
                "bios_version": _smbios_value(formatted, strings, 5),
                "bios_date": normalize_registry_date(
                    _smbios_value(formatted, strings, 7)
                ),
            }
        elif record_type == 1:
            fields[1] = {
                "product_name": _smbios_value(formatted, strings, 5),
                "serial": _smbios_value(formatted, strings, 7),
            }
        elif record_type == 2:
            fields[2] = {
                "board_vendor": _smbios_value(formatted, strings, 4),
                "board_name": _smbios_value(formatted, strings, 5),
                "board_version": _smbios_value(formatted, strings, 6),
            }
        elif record_type == 127:
            break
        offset = next_offset
    bios = fields.get(0, {})
    system = fields.get(1, {})
    board = fields.get(2, {})
    return FirmwareInfo(
        bios_vendor=bios.get("bios_vendor", ""),
        bios_version=bios.get("bios_version", ""),
        bios_date=bios.get("bios_date", ""),
        board_vendor=board.get("board_vendor", ""),
        board_name=board.get("board_name", ""),
        board_version=board.get("board_version", ""),
        product_name=system.get("product_name", ""),
        serial=system.get("serial", ""),
    )


def read_cpu_identity(winreg_module: Any) -> Tuple[str, str]:
    """Return (model, vendor) from the processor registry key."""
    if winreg_module is None:
        return "", ""
    key = _open_key(winreg_module, "HKEY_LOCAL_MACHINE", _PROCESSOR_KEY)
    if key is None:
        return "", ""
    try:
        model = _text(_query(winreg_module, key, "ProcessorNameString"))
        vendor = _text(_query(winreg_module, key, "VendorIdentifier"))
    finally:
        winreg_module.CloseKey(key)
    return model, vendor


def read_firmware(winreg_module: Any, kernel32: Any = None) -> FirmwareInfo:
    """Return firmware identity from SMBIOS and the Windows BIOS registry key."""
    values: Dict[str, str] = {}
    if winreg_module is not None:
        key = _open_key(winreg_module, "HKEY_LOCAL_MACHINE", _FIRMWARE_KEY)
        if key is not None:
            try:
                values = {
                    name: _text(_query(winreg_module, key, name))
                    for name in _FIRMWARE_VALUES
                }
            finally:
                winreg_module.CloseKey(key)
    smbios = parse_smbios(_read_smbios(kernel32))
    return FirmwareInfo(
        bios_vendor=smbios.bios_vendor or values.get("BIOSVendor", ""),
        bios_version=smbios.bios_version or values.get("BIOSVersion", ""),
        bios_date=smbios.bios_date
        or normalize_registry_date(values.get("BIOSReleaseDate", "")),
        board_vendor=smbios.board_vendor
        or values.get("BaseBoardManufacturer", ""),
        board_name=smbios.board_name or values.get("BaseBoardProduct", ""),
        board_version=smbios.board_version
        or values.get("BaseBoardVersion", ""),
        product_name=smbios.product_name
        or values.get("SystemProductName", ""),
        serial=smbios.serial,
    )


def read_graphics(
    winreg_module: Any, user32: Any = None
) -> Tuple[Tuple[GraphicsAdapter, ...], Tuple[Display, ...]]:
    """Return graphics adapters and the primary display without PowerShell."""
    adapters: List[GraphicsAdapter] = []
    if winreg_module is not None:
        class_key = _open_key(
            winreg_module, "HKEY_LOCAL_MACHINE", _DISPLAY_CLASS_KEY
        )
        if class_key is not None:
            try:
                for subkey_name in _subkeys(winreg_module, class_key):
                    if not subkey_name.isdigit():
                        continue
                    subkey = _open_key(
                        winreg_module,
                        "HKEY_LOCAL_MACHINE",
                        f"{_DISPLAY_CLASS_KEY}\\{subkey_name}",
                    )
                    if subkey is None:
                        continue
                    try:
                        name = _text(
                            _query(winreg_module, subkey, "DriverDesc")
                        )
                        if name:
                            adapters.append(
                                GraphicsAdapter(
                                    name=name,
                                    vendor=_text(
                                        _query(
                                            winreg_module,
                                            subkey,
                                            "ProviderName",
                                        )
                                    ),
                                    memory_bytes=_memory_bytes(
                                        winreg_module, subkey
                                    ),
                                    driver_version=_text(
                                        _query(
                                            winreg_module,
                                            subkey,
                                            "DriverVersion",
                                        )
                                    ),
                                )
                            )
                    finally:
                        winreg_module.CloseKey(subkey)
            finally:
                winreg_module.CloseKey(class_key)
    displays: List[Display] = []
    if user32 is not None:
        try:
            width = int(user32.GetSystemMetrics(0))
            height = int(user32.GetSystemMetrics(1))
        except Exception:
            width = 0
            height = 0
        if width > 0 and height > 0:
            displays.append(
                Display(
                    name=adapters[0].name if adapters else "DISPLAY1",
                    resolution=f"{width}x{height}",
                    primary=True,
                )
            )
    return tuple(adapters), tuple(displays)


def _default_printer(winreg_module: Any) -> str:
    key = _open_key(
        winreg_module, "HKEY_CURRENT_USER", _DEFAULT_PRINTER_KEY
    )
    if key is None:
        return ""
    try:
        device = _text(_query(winreg_module, key, "Device"))
    finally:
        winreg_module.CloseKey(key)
    return device.split(",", 1)[0].strip()


def read_printers(winreg_module: Any) -> Tuple[Printer, ...]:
    """Return configured printers from the spooler registry keys."""
    if winreg_module is None:
        return ()
    default_name = _default_printer(winreg_module)
    printers_key = _open_key(
        winreg_module, "HKEY_LOCAL_MACHINE", _PRINTERS_KEY
    )
    if printers_key is None:
        return ()
    printers: List[Printer] = []
    try:
        for subkey_name in _subkeys(winreg_module, printers_key):
            subkey = _open_key(
                winreg_module,
                "HKEY_LOCAL_MACHINE",
                f"{_PRINTERS_KEY}\\{subkey_name}",
            )
            if subkey is None:
                continue
            try:
                port = _text(_query(winreg_module, subkey, "Port"))
                driver = _text(
                    _query(winreg_module, subkey, "PrinterDriver")
                )
                if not port and not driver:
                    continue
                name = (
                    _text(_query(winreg_module, subkey, "Name"))
                    or subkey_name
                )
                shared = bool(
                    _text(_query(winreg_module, subkey, "Share Name"))
                )
            finally:
                winreg_module.CloseKey(subkey)
            printers.append(
                Printer(
                    name=name,
                    driver=driver,
                    port=port,
                    is_default=(
                        name == default_name or subkey_name == default_name
                    ),
                    is_shared=shared,
                )
            )
    finally:
        winreg_module.CloseKey(printers_key)
    printers.sort(key=lambda printer: printer.name.lower())
    return tuple(printers)


def _storage_query(property_id: int) -> bytes:
    return struct.pack("<II", property_id, 0) + b"\x00" * 4


def _ascii_at(data: bytes, offset: int) -> str:
    if offset <= 0 or offset >= len(data):
        return ""
    end = data.find(b"\x00", offset)
    if end == -1:
        end = len(data)
    return data[offset:end].decode("utf-8", errors="replace").strip()


def _parse_storage_descriptor(
    data: bytes,
) -> Tuple[str, str, str, bool]:
    if len(data) < 32:
        return "", "", "", False
    vendor_offset = struct.unpack_from("<I", data, 12)[0]
    product_offset = struct.unpack_from("<I", data, 16)[0]
    serial_offset = struct.unpack_from("<I", data, 24)[0]
    return (
        _ascii_at(data, vendor_offset),
        _ascii_at(data, product_offset),
        _ascii_at(data, serial_offset),
        bool(data[10]),
    )


def read_disks(backend: Any) -> Tuple[DiskDevice, ...]:
    """Return physical disks from DeviceIoControl queries."""
    if backend is None:
        return ()
    devices: List[DiskDevice] = []
    for number in range(_MAX_DISKS):
        handle = backend.open_device(rf"\\.\PhysicalDrive{number}")
        if handle is None:
            continue
        try:
            descriptor = _parse_storage_descriptor(
                backend.ioctl(
                    handle,
                    _IOCTL_STORAGE_QUERY_PROPERTY,
                    _storage_query(_STORAGE_DEVICE_PROPERTY),
                    1024,
                )
            )
            length_data = backend.ioctl(
                handle, _IOCTL_DISK_GET_LENGTH_INFO, b"", 8
            )
            seek_data = backend.ioctl(
                handle,
                _IOCTL_STORAGE_QUERY_PROPERTY,
                _storage_query(_STORAGE_SEEK_PENALTY_PROPERTY),
                32,
            )
        finally:
            backend.close(handle)
        vendor, product, serial, removable = descriptor
        size = (
            int.from_bytes(length_data[:8], "little")
            if len(length_data) >= 8
            else 0
        )
        if len(seek_data) >= 9:
            kind = "HDD" if seek_data[8] else "SSD"
        elif removable:
            kind = "Removable"
        else:
            kind = ""
        devices.append(
            DiskDevice(
                name=f"Disk {number}",
                model=product or vendor,
                serial=serial,
                size_bytes=size,
                kind=kind,
            )
        )
    return tuple(devices)


def _device_ids(instance_id: str) -> Tuple[str, str]:
    match = _VID_PID_RE.search(instance_id) or _PCI_IDS_RE.search(
        instance_id
    )
    if match is None:
        return "", ""
    return match.group(1).lower(), match.group(2).lower()


def _device_description(value: str) -> str:
    return value.rsplit(";", 1)[-1].strip()


def read_devices(
    winreg_module: Any, cfgmgr_backend: Any
) -> Tuple[HardwareDevice, ...]:
    """Return present PnP devices from cfgmgr32 IDs and the Enum registry key."""
    if winreg_module is None or cfgmgr_backend is None:
        return ()
    devices: List[HardwareDevice] = []
    for instance_id in cfgmgr_backend.present_device_ids():
        key = _open_key(
            winreg_module,
            "HKEY_LOCAL_MACHINE",
            f"{_ENUM_KEY}\\{instance_id}",
        )
        if key is None:
            continue
        try:
            friendly = _text(_query(winreg_module, key, "FriendlyName"))
            description = _device_description(
                _text(_query(winreg_module, key, "DeviceDesc"))
            )
            service = _text(_query(winreg_module, key, "Service"))
        finally:
            winreg_module.CloseKey(key)
        vendor_id, product_id = _device_ids(instance_id)
        bus = instance_id.split("\\", 1)[0] or "PnP"
        devices.append(
            HardwareDevice(
                bus=bus,
                name=friendly or description or instance_id,
                vendor_id=vendor_id,
                product_id=product_id,
                driver=service,
                status="OK",
                detail=instance_id,
            )
        )
    devices.sort(
        key=lambda device: (
            device.bus.lower(),
            device.name.lower(),
            device.detail.lower(),
        )
    )
    return tuple(devices)


class WindowsNativeProbe:
    """Registry and Win32 probe used for all Windows collection."""

    def __init__(
        self,
        winreg_module: Any = None,
        user32: Any = None,
        disk_backend: Any = None,
        cfgmgr_backend: Any = None,
        kernel32: Any = None,
    ) -> None:
        self._winreg = winreg_module
        self._user32 = user32
        self._disk_backend = disk_backend
        self._cfgmgr = cfgmgr_backend
        self._kernel32 = kernel32

    @classmethod
    def load(cls) -> "WindowsNativeProbe":
        """Load platform modules lazily for the running Windows host."""
        kernel32 = _load_kernel32()
        cfgmgr = _load_cfgmgr()
        return cls(
            winreg_module=_load_winreg(),
            user32=_load_user32(),
            disk_backend=(
                _Kernel32Backend(kernel32) if kernel32 is not None else None
            ),
            cfgmgr_backend=(
                _CfgMgrBackend(cfgmgr) if cfgmgr is not None else None
            ),
            kernel32=kernel32,
        )

    def read_cpu_identity(self) -> Tuple[str, str]:
        return read_cpu_identity(self._winreg)

    def read_firmware(self) -> FirmwareInfo:
        return read_firmware(self._winreg, self._kernel32)

    def read_graphics(
        self,
    ) -> Tuple[Tuple[GraphicsAdapter, ...], Tuple[Display, ...]]:
        return read_graphics(self._winreg, self._user32)

    def read_printers(self) -> Tuple[Printer, ...]:
        return read_printers(self._winreg)

    def read_disks(self) -> Tuple[DiskDevice, ...]:
        return read_disks(self._disk_backend)

    def read_devices(self) -> Tuple[HardwareDevice, ...]:
        return read_devices(self._winreg, self._cfgmgr)
