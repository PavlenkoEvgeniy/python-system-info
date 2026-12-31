import sys
from types import SimpleNamespace

from system_info.domain.models import (
    Display,
    FirmwareInfo,
    GraphicsAdapter,
    Printer,
)
from system_info.infrastructure import windows_native as wn


class FakeWinReg:
    HKEY_LOCAL_MACHINE = "HKLM"
    HKEY_CURRENT_USER = "HKCU"

    def __init__(self, values=None, subkeys=None):
        self.values = values or {}
        self.subkeys = subkeys or {}
        self.closed = []

    def OpenKey(self, root, path):
        key = (root, path)
        if key not in self.values and key not in self.subkeys:
            raise OSError(f"missing key: {key}")
        return key

    def QueryValueEx(self, key, name):
        try:
            return self.values[key][name], 1
        except KeyError:
            raise OSError(f"missing value: {name}")

    def EnumKey(self, key, index):
        names = self.subkeys.get(key, [])
        if index >= len(names):
            raise OSError("no more subkeys")
        return names[index]

    def CloseKey(self, key):
        self.closed.append(key)


def test_load_winreg_success_and_failure(monkeypatch):
    fake = SimpleNamespace()
    monkeypatch.setitem(sys.modules, "winreg", fake)
    assert wn._load_winreg() is fake
    monkeypatch.setitem(sys.modules, "winreg", None)
    assert wn._load_winreg() is None


def test_load_user32_branches(monkeypatch):
    monkeypatch.setattr(wn.os, "name", "posix")
    assert wn._load_user32() is None

    user32 = SimpleNamespace(GetSystemMetrics=lambda index: 100)
    monkeypatch.setattr(wn.os, "name", "nt")
    monkeypatch.setitem(
        sys.modules,
        "ctypes",
        SimpleNamespace(windll=SimpleNamespace(user32=user32)),
    )
    assert wn._load_user32() is user32

    monkeypatch.setitem(sys.modules, "ctypes", SimpleNamespace())
    assert wn._load_user32() is None


def test_read_cpu_identity_variants():
    missing = FakeWinReg()
    assert wn.read_cpu_identity(None) == ("", "")
    assert wn.read_cpu_identity(missing) == ("", "")

    key = ("HKLM", wn._PROCESSOR_KEY)
    values = {
        key: {
            "ProcessorNameString": "  Intel Core i7  ",
            "VendorIdentifier": "GenuineIntel",
        }
    }
    assert wn.read_cpu_identity(FakeWinReg(values=values)) == (
        "Intel Core i7",
        "GenuineIntel",
    )

    partial = FakeWinReg(
        values={key: {"ProcessorNameString": 123, "VendorIdentifier": None}}
    )
    assert wn.read_cpu_identity(partial) == ("", "")


def test_read_firmware_variants():
    assert wn.read_firmware(None) == FirmwareInfo()
    assert wn.read_firmware(FakeWinReg()) == FirmwareInfo()

    key = ("HKLM", wn._FIRMWARE_KEY)
    values = {
        key: {
            "BIOSVendor": "American Megatrends",
            "BIOSVersion": "5.0",
            "BIOSReleaseDate": "05/12/2023",
            "BaseBoardManufacturer": "ASUSTeK",
            "BaseBoardProduct": "X570",
            "BaseBoardVersion": "Rev 1.0",
            "SystemProductName": "Custom PC",
        }
    }
    registry = FakeWinReg(values=values)
    assert wn.read_firmware(registry) == FirmwareInfo(
        bios_vendor="American Megatrends",
        bios_version="5.0",
        bios_date="2023-05-12",
        board_vendor="ASUSTeK",
        board_name="X570",
        board_version="Rev 1.0",
        product_name="Custom PC",
    )
    assert registry.closed == [key]
    assert wn.read_firmware(FakeWinReg(values={key: {}})) == FirmwareInfo()


def test_read_graphics_registry_and_display():
    class_key = ("HKLM", wn._DISPLAY_CLASS_KEY)
    gpu_a = ("HKLM", wn._DISPLAY_CLASS_KEY + "\\0000")
    gpu_b = ("HKLM", wn._DISPLAY_CLASS_KEY + "\\0002")
    gpu_c = ("HKLM", wn._DISPLAY_CLASS_KEY + "\\0003")
    gpu_d = ("HKLM", wn._DISPLAY_CLASS_KEY + "\\0004")
    values = {
        gpu_a: {
            "DriverDesc": "GPU A",
            "ProviderName": "Vendor A",
            "DriverVersion": "1.2.3",
            "HardwareInformation.qwMemorySize": (8 * 1024**3).to_bytes(
                8, "little"
            ),
        },
        gpu_b: {
            "DriverDesc": "GPU B",
            "ProviderName": 42,
            "HardwareInformation.MemorySize": 1024**3,
        },
        gpu_c: {"DriverDesc": ""},
        gpu_d: {
            "DriverDesc": "GPU D",
            "HardwareInformation.MemorySize": True,
        },
    }
    subkeys = {
        class_key: ["0000", "0001", "0002", "0003", "0004", "Properties"]
    }
    registry = FakeWinReg(values=values, subkeys=subkeys)
    user32 = SimpleNamespace(
        GetSystemMetrics=lambda index: 2560 if index == 0 else 1440
    )
    adapters, displays = wn.read_graphics(registry, user32)
    assert adapters == (
        GraphicsAdapter(
            "GPU A",
            "Vendor A",
            8 * 1024**3,
            driver_version="1.2.3",
        ),
        GraphicsAdapter("GPU B", memory_bytes=1024**3),
        GraphicsAdapter("GPU D"),
    )
    assert displays == (Display("GPU A", "2560x1440", primary=True),)
    assert class_key in registry.closed
    assert gpu_a in registry.closed


def test_read_graphics_without_registry_or_metrics():
    user32 = SimpleNamespace(
        GetSystemMetrics=lambda index: 1920 if index == 0 else 1080
    )
    adapters, displays = wn.read_graphics(None, user32)
    assert adapters == ()
    assert displays == (Display("DISPLAY1", "1920x1080", primary=True),)

    assert wn.read_graphics(None, None) == ((), ())

    def broken(index):
        raise RuntimeError("no display")

    broken_user32 = SimpleNamespace(GetSystemMetrics=broken)
    assert wn.read_graphics(None, broken_user32) == ((), ())

    zero_user32 = SimpleNamespace(GetSystemMetrics=lambda index: 0)
    assert wn.read_graphics(None, zero_user32) == ((), ())

    assert wn.read_graphics(FakeWinReg(), user32)[0] == ()


def test_read_printers_variants():
    assert wn.read_printers(None) == ()
    assert wn.read_printers(FakeWinReg()) == ()

    default_key = ("HKCU", wn._DEFAULT_PRINTER_KEY)
    printers_key = ("HKLM", wn._PRINTERS_KEY)
    pdf_key = ("HKLM", wn._PRINTERS_KEY + "\\PDF")
    fax_key = ("HKLM", wn._PRINTERS_KEY + "\\Fax")
    connections_key = ("HKLM", wn._PRINTERS_KEY + "\\Connections")
    values = {
        default_key: {"Device": "PDF,winspool,Ne00:"},
        pdf_key: {
            "Port": "PORTPROMPT:",
            "PrinterDriver": "Microsoft Print To PDF",
        },
        connections_key: {},
        fax_key: {
            "Name": "Fax Display",
            "Port": "SHRFAX:",
            "PrinterDriver": "Fax Driver",
            "Share Name": "SharedFax",
        },
    }
    subkeys = {
        printers_key: ["PDF", "Missing", "Connections", "Fax"],
    }
    registry = FakeWinReg(values=values, subkeys=subkeys)
    assert wn.read_printers(registry) == (
        Printer(
            "Fax Display",
            "Fax Driver",
            "SHRFAX:",
            is_default=False,
            is_shared=True,
        ),
        Printer(
            "PDF",
            "Microsoft Print To PDF",
            "PORTPROMPT:",
            is_default=True,
            is_shared=False,
        ),
    )
    assert printers_key in registry.closed


def test_read_printers_without_default_key():
    printers_key = ("HKLM", wn._PRINTERS_KEY)
    pdf_key = ("HKLM", wn._PRINTERS_KEY + "\\PDF")
    registry = FakeWinReg(
        values={
            pdf_key: {
                "Name": "PDF",
                "Port": "PORTPROMPT:",
                "PrinterDriver": "Driver",
            }
        },
        subkeys={printers_key: ["PDF"]},
    )
    assert wn.read_printers(registry) == (
        Printer("PDF", "Driver", "PORTPROMPT:"),
    )


def test_probe_load_and_delegation(monkeypatch):
    registry = FakeWinReg()
    user32 = SimpleNamespace(GetSystemMetrics=lambda index: 800 if index == 0 else 600)
    monkeypatch.setattr(wn, "_load_winreg", lambda: registry)
    monkeypatch.setattr(wn, "_load_user32", lambda: user32)
    probe = wn.WindowsNativeProbe.load()
    assert probe._winreg is registry
    assert probe._user32 is user32
    assert probe.read_cpu_identity() == ("", "")
    assert probe.read_firmware() == FirmwareInfo()
    assert probe.read_graphics() == ((), (Display("DISPLAY1", "800x600", primary=True),))
    assert probe.read_printers() == ()
