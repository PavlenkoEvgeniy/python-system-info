"""Read Windows hardware identity without PowerShell or WMI.

Only the standard library is used: ``winreg`` on Windows and ``ctypes`` for
screen metrics. Modules are injected for tests and loaded lazily at runtime.
"""

from __future__ import annotations

import os
from typing import Any, List, Tuple

from ..domain.models import (
    Display,
    FirmwareInfo,
    GraphicsAdapter,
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
_FIRMWARE_VALUES = (
    "BIOSVendor",
    "BIOSVersion",
    "BIOSReleaseDate",
    "BaseBoardManufacturer",
    "BaseBoardProduct",
    "BaseBoardVersion",
    "SystemProductName",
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
        import ctypes

        return ctypes.windll.user32
    except Exception:
        return None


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


def read_firmware(winreg_module: Any) -> FirmwareInfo:
    """Return firmware identity from the Windows BIOS registry key."""
    if winreg_module is None:
        return FirmwareInfo()
    key = _open_key(winreg_module, "HKEY_LOCAL_MACHINE", _FIRMWARE_KEY)
    if key is None:
        return FirmwareInfo()
    try:
        values = {
            name: _text(_query(winreg_module, key, name))
            for name in _FIRMWARE_VALUES
        }
    finally:
        winreg_module.CloseKey(key)
    return FirmwareInfo(
        bios_vendor=values["BIOSVendor"],
        bios_version=values["BIOSVersion"],
        bios_date=normalize_registry_date(values["BIOSReleaseDate"]),
        board_vendor=values["BaseBoardManufacturer"],
        board_name=values["BaseBoardProduct"],
        board_version=values["BaseBoardVersion"],
        product_name=values["SystemProductName"],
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


class WindowsNativeProbe:
    """Registry and Win32 fallback probe used when PowerShell is unavailable."""

    def __init__(self, winreg_module: Any = None, user32: Any = None) -> None:
        self._winreg = winreg_module
        self._user32 = user32

    @classmethod
    def load(cls) -> "WindowsNativeProbe":
        """Load platform modules lazily for the running Windows host."""
        return cls(_load_winreg(), _load_user32())

    def read_cpu_identity(self) -> Tuple[str, str]:
        return read_cpu_identity(self._winreg)

    def read_firmware(self) -> FirmwareInfo:
        return read_firmware(self._winreg)

    def read_graphics(
        self,
    ) -> Tuple[Tuple[GraphicsAdapter, ...], Tuple[Display, ...]]:
        return read_graphics(self._winreg, self._user32)

    def read_printers(self) -> Tuple[Printer, ...]:
        return read_printers(self._winreg)
