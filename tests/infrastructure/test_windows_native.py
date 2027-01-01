import ctypes
import struct
import sys
from types import SimpleNamespace

from system_info.domain.models import (
    DiskDevice,
    Display,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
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
    monkeypatch.setattr(
        wn.ctypes,
        "windll",
        SimpleNamespace(user32=user32),
        raising=False,
    )
    assert wn._load_user32() is user32

    monkeypatch.setattr(wn.ctypes, "windll", SimpleNamespace(), raising=False)
    assert wn._load_user32() is None


def test_load_kernel32_and_cfgmgr_branches(monkeypatch):
    monkeypatch.setattr(wn.os, "name", "posix")
    assert wn._load_kernel32() is None
    assert wn._load_cfgmgr() is None

    def fake(*args):
        return 0

    kernel32 = SimpleNamespace(
        CreateFileW=lambda *args: 0,
        DeviceIoControl=lambda *args: 0,
        CloseHandle=lambda *args: 0,
        GetSystemFirmwareTable=lambda *args: 0,
    )
    cfgmgr = SimpleNamespace()
    monkeypatch.setattr(wn.os, "name", "nt")
    monkeypatch.setattr(
        wn.ctypes,
        "windll",
        SimpleNamespace(kernel32=kernel32, cfgmgr32=cfgmgr),
        raising=False,
    )
    assert wn._load_kernel32() is kernel32
    assert wn._load_cfgmgr() is cfgmgr
    assert kernel32.CreateFileW.restype is ctypes.c_void_p

    monkeypatch.setattr(wn.ctypes, "windll", SimpleNamespace(), raising=False)
    assert wn._load_kernel32() is None
    assert wn._load_cfgmgr() is None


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
    monkeypatch.setattr(wn, "_load_kernel32", lambda: None)
    monkeypatch.setattr(wn, "_load_cfgmgr", lambda: None)
    probe = wn.WindowsNativeProbe.load()
    assert probe._winreg is registry
    assert probe._user32 is user32
    assert probe._disk_backend is None
    assert probe._cfgmgr is None
    assert probe._kernel32 is None
    assert probe.read_cpu_identity() == ("", "")
    assert probe.read_firmware() == FirmwareInfo()
    assert probe.read_graphics() == ((), (Display("DISPLAY1", "800x600", primary=True),))
    assert probe.read_printers() == ()
    assert probe.read_disks() == ()
    assert probe.read_devices() == ()


def test_probe_load_with_backends(monkeypatch):
    registry = FakeWinReg()
    kernel32 = SimpleNamespace(
        GetSystemFirmwareTable=lambda *args: 0
    )
    cfgmgr = SimpleNamespace()
    monkeypatch.setattr(wn, "_load_winreg", lambda: registry)
    monkeypatch.setattr(wn, "_load_user32", lambda: None)
    monkeypatch.setattr(wn, "_load_kernel32", lambda: kernel32)
    monkeypatch.setattr(wn, "_load_cfgmgr", lambda: cfgmgr)
    probe = wn.WindowsNativeProbe.load()
    assert isinstance(probe._disk_backend, wn._Kernel32Backend)
    assert isinstance(probe._cfgmgr, wn._CfgMgrBackend)
    assert probe._kernel32 is kernel32


def _smbios_table(records):
    payload = bytearray()
    for record_type, body, strings in records:
        length = 4 + len(body)
        payload.extend(bytes([record_type, length, 0, 0]) + body)
        for text in strings:
            payload.extend(text.encode("latin-1") + b"\x00")
        payload.extend(b"\x00" if strings else b"\x00\x00")
    return bytes([0, 3, 2, 0]) + len(payload).to_bytes(4, "little") + bytes(payload)


class FakeFirmwareKernel32:
    def __init__(self, data=b"", size=None, written=None, error=False):
        self.data = data
        self.size = len(data) if size is None else size
        self.written = len(data) if written is None else written
        self.error = error

    def GetSystemFirmwareTable(self, provider, table_id, buffer, size):
        if self.error:
            raise RuntimeError("denied")
        if buffer is None:
            return self.size
        if self.written > 0:
            ctypes.memmove(buffer, self.data, self.written)
        return self.written


def test_parse_smbios_full_and_malformed():
    data = _smbios_table(
        [
            (0, bytes([1, 2, 0, 3]), ["American Megatrends", "5.0", "05/12/2023"]),
            (1, bytes([1, 2, 3, 4]), ["Dell Inc.", "Latitude 7400", "1.0", "SYSTEM-SN"]),
            (2, bytes([1, 2, 3]), ["ASUSTeK", "X570", "Rev 1.0"]),
            (4, b"\x00", []),
            (127, b"", []),
        ]
    )
    assert wn.parse_smbios(data) == FirmwareInfo(
        bios_vendor="American Megatrends",
        bios_version="5.0",
        bios_date="2023-05-12",
        board_vendor="ASUSTeK",
        board_name="X570",
        board_version="Rev 1.0",
        product_name="Latitude 7400",
        serial="SYSTEM-SN",
    )
    assert wn.parse_smbios(b"short") == FirmwareInfo()
    truncated = bytes([0, 3, 2, 0]) + (255).to_bytes(4, "little") + bytes([0, 2, 0, 0])
    assert wn.parse_smbios(truncated) == FirmwareInfo()
    bad_record = bytes([0, 3, 2, 0]) + (4).to_bytes(4, "little") + bytes([0, 9, 0, 0])
    assert wn.parse_smbios(bad_record) == FirmwareInfo()
    short_body = bytes([0, 3, 2, 0]) + (4).to_bytes(4, "little") + bytes([0, 4, 0, 0])
    assert wn.parse_smbios(short_body) == FirmwareInfo()
    no_terminator = (
        bytes([0, 3, 2, 0])
        + (13).to_bytes(4, "little")
        + bytes([1, 8, 0, 0])
        + bytes([1, 1, 9, 0])
        + b"One\x00"
    )
    parsed = wn.parse_smbios(no_terminator)
    assert parsed.bios_vendor == ""
    assert parsed.product_name == "One"
    assert parsed.serial == ""


def test_smbios_value_branches():
    assert wn._smbios_value(b"\x01", ["A"], 4) == ""
    assert wn._smbios_value(b"\x00\x00\x00\x00\x01", ["A"], 4) == "A"
    assert wn._smbios_value(b"\x00\x00\x00\x00\x09", ["A"], 4) == ""


def test_read_firmware_merges_smbios_and_registry():
    smbios = _smbios_table(
        [
            (0, bytes([1, 2, 0, 3]), ["SMBIOS Vendor", "9.9", "01/02/2024"]),
            (1, bytes([1, 2, 3, 4]), ["Dell Inc.", "Latitude 7400", "1.0", "SM-SERIAL"]),
        ]
    )
    firmware = wn.read_firmware(None, FakeFirmwareKernel32(smbios))
    assert firmware.bios_vendor == "SMBIOS Vendor"
    assert firmware.bios_version == "9.9"
    assert firmware.bios_date == "2024-01-02"
    assert firmware.product_name == "Latitude 7400"
    assert firmware.serial == "SM-SERIAL"

    key = ("HKLM", wn._FIRMWARE_KEY)
    registry = FakeWinReg(
        values={
            key: {
                "BIOSVendor": "Registry Vendor",
                "BaseBoardManufacturer": "ASUSTeK",
                "BaseBoardProduct": "X570",
                "BaseBoardVersion": "Rev 1.0",
                "SystemProductName": "Registry PC",
            }
        }
    )
    merged = wn.read_firmware(registry, FakeFirmwareKernel32(smbios))
    assert merged.bios_vendor == "SMBIOS Vendor"
    assert merged.board_vendor == "ASUSTeK"
    assert merged.board_name == "X570"
    assert merged.board_version == "Rev 1.0"
    assert merged.product_name == "Latitude 7400"
    assert merged.serial == "SM-SERIAL"

    assert wn.read_firmware(None, FakeFirmwareKernel32(smbios, size=0)) == FirmwareInfo()
    assert wn.read_firmware(None, FakeFirmwareKernel32(smbios, written=0)) == FirmwareInfo()
    assert wn.read_firmware(None, FakeFirmwareKernel32(smbios, error=True)) == FirmwareInfo()


def test_kernel32_backend_ioctl_and_handles():
    state = {"fail_open": True, "fail_io": False}
    responses = {0x123: b"abc"}
    closed = []

    def create_file_w(path, *args):
        assert path.value == r"\\.\PhysicalDrive0"
        return -1 if state["fail_open"] else 7

    def device_io_control(
        handle, code, in_buf, in_len, out_buf, out_size, ret_ptr, overlapped
    ):
        if state["fail_io"]:
            return 0
        data = responses[code]
        ctypes.memmove(out_buf, data, len(data))
        ctypes.cast(ret_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = len(
            data
        )
        return 1

    def close_handle(handle):
        closed.append(handle)
        return 1

    backend = wn._Kernel32Backend(
        SimpleNamespace(
            CreateFileW=create_file_w,
            DeviceIoControl=device_io_control,
            CloseHandle=close_handle,
        )
    )
    assert backend.open_device(r"\\.\PhysicalDrive0") is None
    state["fail_open"] = False
    handle = backend.open_device(r"\\.\PhysicalDrive0")
    assert handle == 7
    assert backend.ioctl(handle, 0x123, b"query", 8) == b"abc"
    state["fail_io"] = True
    assert backend.ioctl(handle, 0x456, b"", 8) == b""
    backend.close(handle)
    assert closed == [7]


def _descriptor(
    vendor=b"Vendor", product=b"Samsung SSD", serial=b"SER123", removable=0
):
    data = bytearray(32)
    data[10] = removable
    blob = bytearray(data)
    offsets = {}
    for name, value in (
        ("vendor", vendor),
        ("product", product),
        ("serial", serial),
    ):
        offsets[name] = len(blob) if value else 0
        if value:
            blob.extend(value + b"\x00")
    struct.pack_into("<I", blob, 12, offsets["vendor"])
    struct.pack_into("<I", blob, 16, offsets["product"])
    struct.pack_into("<I", blob, 24, offsets["serial"])
    return bytes(blob)


class FakeDiskBackend:
    def __init__(self, devices):
        self.devices = devices
        self.closed = []

    def open_device(self, path):
        number = int(path.rsplit("Drive", 1)[1])
        return number + 100 if number in self.devices else None

    def close(self, handle):
        self.closed.append(handle)

    def ioctl(self, handle, code, in_buffer, out_size):
        descriptor, length, seek = self.devices[handle - 100]
        if code == wn._IOCTL_DISK_GET_LENGTH_INFO:
            return length
        property_id = struct.unpack_from("<I", in_buffer, 0)[0]
        if property_id == wn._STORAGE_DEVICE_PROPERTY:
            return descriptor
        return seek


def test_read_disks_variants():
    assert wn.read_disks(None) == ()
    assert wn._ascii_at(b"abc", 0) == ""
    assert wn._ascii_at(b"abc", 9) == ""
    assert wn._ascii_at(b"abc", 1) == "bc"
    assert wn._parse_storage_descriptor(b"short") == ("", "", "", False)

    backend = FakeDiskBackend(
        {
            0: (
                _descriptor(),
                (500 * 1024**3).to_bytes(8, "little"),
                b"\x00" * 8 + b"\x00",
            ),
            2: (
                _descriptor(vendor=b"Vendor Only", product=b"", serial=b"", removable=1),
                b"",
                b"",
            ),
            3: (
                b"",
                b"\x05\x00\x00\x00\x00\x00\x00\x00",
                b"\x00" * 8 + b"\x01",
            ),
            4: (
                _descriptor(vendor=b"V", product=b"P", serial=b"S", removable=0),
                b"\x00" * 8,
                b"short",
            ),
            5: (
                bytes(32),
                b"\x00" * 8,
                b"\x00" * 8 + b"\x00",
            ),
        }
    )
    disks = wn.read_disks(backend)
    assert disks == (
        DiskDevice("Disk 0", "Samsung SSD", "SER123", 500 * 1024**3, "SSD"),
        DiskDevice("Disk 2", "Vendor Only", "", 0, "Removable"),
        DiskDevice("Disk 3", "", "", 5, "HDD"),
        DiskDevice("Disk 4", "P", "S", 0, ""),
        DiskDevice("Disk 5", "", "", 0, "SSD"),
    )
    assert backend.closed == [100, 102, 103, 104, 105]


class FakeCfgMgr:
    def __init__(self, size=0, size_status=0, data=b"", list_status=0):
        self.size = size
        self.size_status = size_status
        self.data = data
        self.list_status = list_status

    def CM_Get_Device_ID_List_SizeW(self, length_ptr, filter_name, flags):
        ctypes.cast(length_ptr, ctypes.POINTER(ctypes.c_uint32)).contents.value = (
            self.size
        )
        return self.size_status

    def CM_Get_Device_ID_ListW(self, filter_name, buffer, length, flags):
        if self.list_status == 0:
            ctypes.memmove(buffer, self.data, len(self.data))
        return self.list_status


def test_cfgmgr_backend_device_ids():
    assert wn._CfgMgrBackend(FakeCfgMgr(size=10, size_status=1)).present_device_ids() == ()
    assert wn._CfgMgrBackend(FakeCfgMgr(size=1)).present_device_ids() == ()
    assert (
        wn._CfgMgrBackend(
            FakeCfgMgr(size=10, data=b"", list_status=1)
        ).present_device_ids()
        == ()
    )
    encoded = "USB\\VID_1\\2\x00PCI\\VEN_1\\3\x00\x00".encode("utf-16-le")
    backend = FakeCfgMgr(
        size=len(encoded) // 2 + 1,
        data=encoded,
    )
    assert wn._CfgMgrBackend(backend).present_device_ids() == (
        "USB\\VID_1\\2",
        "PCI\\VEN_1\\3",
    )


def test_read_devices_variants():
    usb_id = "USB\\VID_046D&PID_C52B\\1"
    pci_id = "PCI\\VEN_10DE&DEV_139B\\0000"
    acpi_id = "ACPI\\PNP0C0A\\2"
    ids = (usb_id, pci_id, acpi_id, "USB\\GONE\\9")
    values = {
        ("HKLM", f"{wn._ENUM_KEY}\\{usb_id}"): {
            "FriendlyName": "USB Mouse",
            "Service": "HidUsb",
        },
        ("HKLM", f"{wn._ENUM_KEY}\\{pci_id}"): {
            "DeviceDesc": "@oem.inf,%dev%;PCI GPU",
            "Service": "nvlddmkm",
        },
        ("HKLM", f"{wn._ENUM_KEY}\\{acpi_id}"): {
            "DeviceDesc": "ACPI Thing",
        },
    }
    registry = FakeWinReg(values=values)
    cfgmgr = SimpleNamespace(present_device_ids=lambda: ids)
    assert wn.read_devices(None, cfgmgr) == ()
    assert wn.read_devices(registry, None) == ()
    assert (
        wn.read_devices(
            registry, SimpleNamespace(present_device_ids=lambda: ())
        )
        == ()
    )
    assert wn.read_devices(registry, cfgmgr) == (
        HardwareDevice(
            "ACPI",
            "ACPI Thing",
            status="OK",
            detail=acpi_id,
        ),
        HardwareDevice(
            "PCI",
            "PCI GPU",
            vendor_id="10de",
            product_id="139b",
            driver="nvlddmkm",
            status="OK",
            detail=pci_id,
        ),
        HardwareDevice(
            "USB",
            "USB Mouse",
            vendor_id="046d",
            product_id="c52b",
            driver="HidUsb",
            status="OK",
            detail=usb_id,
        ),
    )
    assert wn._device_ids("HID\\VID_0A12&PID_0001\\5") == ("0a12", "0001")
    assert wn._device_ids("OTHER\\X") == ("", "")
    assert wn._device_description("@x,-1;Name") == "Name"
    assert wn._device_description("Plain") == "Plain"
