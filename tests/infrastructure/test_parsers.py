import json

from system_info.domain.models import (
    DiskDevice,
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    Printer,
)
from system_info.infrastructure import parsers
from system_info.infrastructure.parsers import (
    normalize_mac,
    parse_lpstat,
    parse_lsblk_disks,
    parse_lsmod,
    parse_lsusb,
    parse_macos_displays,
    parse_macos_drivers,
    parse_macos_hardware,
    parse_macos_pci,
    parse_macos_usb,
    parse_os_release,
    parse_pci_devices,
    parse_pci_graphics,
    parse_proc_cpuinfo,
    parse_sw_vers,
    parse_windows_cpu,
    parse_windows_devices,
    parse_windows_disks,
    parse_windows_drivers,
    parse_windows_firmware,
    parse_windows_graphics,
    parse_windows_printers,
    parse_xrandr_monitors,
)


def test_normalize_mac_variants():
    assert normalize_mac("AA:BB:CC:DD:EE:FF") == "aa:bb:cc:dd:ee:ff"
    assert normalize_mac("AA-BB-CC-DD-EE-FF") == "aa:bb:cc:dd:ee:ff"
    assert normalize_mac("a:b:c:d:e:f") == "0a:0b:0c:0d:0e:0f"
    assert normalize_mac("") == ""
    assert normalize_mac(None) == ""  # type: ignore[arg-type]
    assert normalize_mac("(incomplete)") == ""
    assert normalize_mac("aa:bb:cc") == ""
    assert normalize_mac("aa::cc:dd:ee:ff") == ""
    assert normalize_mac("aaa:bb:cc:dd:ee:ff") == ""
    assert normalize_mac("gg:bb:cc:dd:ee:ff") == ""


def test_parse_os_release_variants():
    assert (
        parse_os_release('garbage\nPRETTY_NAME="Ubuntu 24.04"\nID=ubuntu\n')
        == "Ubuntu 24.04"
    )
    assert parse_os_release("NAME=Arch\nVERSION_ID=2024\n") == "Arch 2024"
    assert parse_os_release("NAME=Arch\n") == "Arch"
    assert parse_os_release("") == ""


def test_parse_sw_vers_variants():
    text = "ProductName:\tmacOS\nProductVersion:\t15.2\nBuildVersion:\t24C101\ngarbage\n"
    assert parse_sw_vers(text) == "macOS 15.2"
    assert parse_sw_vers("ProductName: macOS\n") == "macOS"
    assert parse_sw_vers("") == ""


def test_parse_proc_cpuinfo_variants():
    text = (
        "garbage\n"
        "model name\t: Intel(R) Core(TM) i7\n"
        "model name\t: Duplicate\n"
        "vendor_id\t: GenuineIntel\n"
        "vendor_id\t: OtherVendor\n"
        "flags\t\t: fpu vme\n"
    )
    assert parse_proc_cpuinfo(text) == ("Intel(R) Core(TM) i7", "GenuineIntel")
    assert parse_proc_cpuinfo("Hardware\t: BCM2711\n") == ("BCM2711", "")
    assert parse_proc_cpuinfo("") == ("", "")


def test_parse_windows_cpu_variants():
    assert parse_windows_cpu('{"Name": "AMD Ryzen", "Manufacturer": "AMD"}') == (
        "AMD Ryzen",
        "AMD",
    )
    items = json.dumps(
        [
            {"Name": "First", "Manufacturer": "Vendor"},
            {"Name": "Second", "Manufacturer": "Other"},
        ]
    )
    assert parse_windows_cpu(items) == ("First", "Vendor")
    assert parse_windows_cpu("[]") == ("", "")
    assert parse_windows_cpu("5") == ("", "")
    assert parse_windows_cpu("not json") == ("", "")
    assert parse_windows_cpu('[1, {"Name": 5, "Manufacturer": null}]') == ("", "")
    assert parse_windows_cpu("\ufeff" + '{"Name": "BOM", "Manufacturer": "V"}') == (
        "BOM",
        "V",
    )
    assert parse_windows_cpu(None) == ("", "")


def test_parse_lsblk_disks_filters_pseudo_devices():
    payload = {
        "blockdevices": [
            {
                "name": "sda",
                "model": "Samsung SSD",
                "serial": "S1",
                "size": "500107862016",
                "type": "disk",
            },
            {
                "name": "nvme0n1",
                "model": None,
                "serial": None,
                "size": "not-a-number",
                "type": "disk",
            },
            {"name": "loop0", "model": "loop", "size": 1, "type": "loop"},
            {"name": "ram0"},
            {"model": "nameless"},
            "junk",
            {"name": ""},
        ]
    }
    assert parse_lsblk_disks(json.dumps(payload)) == (
        DiskDevice("sda", "Samsung SSD", "S1", 500107862016, "disk"),
        DiskDevice("nvme0n1", "", "", 0, "disk"),
    )
    assert parse_lsblk_disks("not json") == ()
    assert parse_lsblk_disks("[]") == ()
    assert parse_lsblk_disks('{"blockdevices": "no"}') == ()


def test_parse_windows_disks_variants():
    payload = [
        {
            "Number": 0,
            "FriendlyName": "Samsung SSD",
            "SerialNumber": "SN1",
            "Size": 1000,
            "MediaType": "SSD",
        },
        {"FriendlyName": "Only Friendly"},
        {"Number": "1"},
        {"Number": 2},
    ]
    assert parse_windows_disks(json.dumps(payload)) == (
        DiskDevice("Disk 0", "Samsung SSD", "SN1", 1000, "SSD"),
        DiskDevice("Only Friendly", "Only Friendly", "", 0, ""),
        DiskDevice("Disk 2", "", "", 0, ""),
    )
    assert parse_windows_disks("broken") == ()


PCI_TEXT = (
    "\tKernel driver in use: orphan\n"
    "00:02.0 VGA compatible controller [0300]: Intel Corporation HD Graphics 530 "
    "[8086:191b] (rev 06)\n"
    "\tSubsystem: Dell Device [1028:06a5]\n"
    "\tKernel driver in use: i915\n"
    "\tKernel modules: i915\n"
    "\n"
    "garbage line without slot\n"
    "00:1f.3 Audio device [0403]: Intel Corporation HD Audio [8086:a170] (rev 31)\n"
    "\tno-colon-line\n"
    "\tKernel driver in use: snd_hda_intel\n"
    "01:00.0 3D controller [0302]: NVIDIA Corporation GM107M [GeForce GTX 960M] "
    "[10de:139b] (rev a2)\n"
    "02:00.0 Display controller [0380]: Some Vendor Device [1234:5678]\n"
    "00:1c.0 PCI bridge [0604]: Intel Corporation Device\n"
    "00:16.0 Device: [8086:1111]\n"
    "0000:03:00.0 Ethernet controller [0200]: Realtek RTL8111 [10ec:8168]\n"
    "\tKernel driver in use: r8169\n"
)


def test_parse_pci_devices_and_graphics():
    devices = parse_pci_devices(PCI_TEXT)
    assert devices[0] == HardwareDevice(
        "PCI",
        "Intel Corporation HD Graphics 530",
        "8086",
        "191b",
        "i915",
        "",
        "00:02.0",
    )
    assert devices[1] == HardwareDevice(
        "PCI",
        "Intel Corporation HD Audio",
        "8086",
        "a170",
        "snd_hda_intel",
        "",
        "00:1f.3",
    )
    assert devices[2].name == "NVIDIA Corporation GM107M [GeForce GTX 960M]"
    assert devices[2].driver == ""
    assert devices[3].name == "Some Vendor Device"
    bridge = devices[4]
    assert bridge.vendor_id == ""
    assert bridge.product_id == ""
    assert devices[5].name == "Realtek RTL8111"
    assert devices[5].driver == "r8169"
    assert all(device.bus == "PCI" for device in devices)
    assert len(devices) == 6

    graphics = parse_pci_graphics(PCI_TEXT)
    assert graphics == (
        GraphicsAdapter("Intel Corporation HD Graphics 530", driver="i915"),
        GraphicsAdapter("NVIDIA Corporation GM107M [GeForce GTX 960M]"),
        GraphicsAdapter("Some Vendor Device"),
    )
    assert parse_pci_devices("") == ()


def test_parse_lsusb_variants():
    text = (
        "Bus 001 Device 002: ID 1D6B:0002 Linux Foundation 2.0 root hub\n"
        "Bus 001 Device 003: ID 046D:C52B\n"
        "garbage\n"
    )
    assert parse_lsusb(text) == (
        HardwareDevice(
            "USB",
            "Linux Foundation 2.0 root hub",
            "1d6b",
            "0002",
            detail="Bus 001 Device 002",
        ),
        HardwareDevice(
            "USB",
            "Unknown USB device",
            "046d",
            "c52b",
            detail="Bus 001 Device 003",
        ),
    )
    assert parse_lsusb("") == ()


def test_parse_lsmod_variants():
    text = (
        "Module                  Size  Used by\n"
        "nvidia              123 5 nvidia_drm,nvidia_modeset\n"
        "binfmt_misc          20480 0\n"
        "oddline\n"
    )
    assert parse_lsmod(text) == (
        Driver("nvidia", used_by="nvidia_drm,nvidia_modeset"),
        Driver("binfmt_misc", used_by=""),
    )
    assert parse_lsmod(
        "nvidia 123 5 nvidia_drm\nbinfmt_misc 20480 0\n",
        version_for=lambda name: "580.1" if name == "nvidia" else "",
    ) == (
        Driver("nvidia", version="580.1", used_by="nvidia_drm"),
        Driver("binfmt_misc", version="", used_by=""),
    )


LPSTAT_PRINTERS = (
    "\tDescription: Orphan\n"
    "printer HP_LaserJet is idle.  enabled since Tue\n"
    "\tDescription: HP LaserJet 1020\n"
    "\tLocation: Office\n"
    "\tno colon line\n"
    "printer Busy now printing Busy-1.\n"
    "printer Broken disabled since yesterday\n"
    "printer Weird something else\n"
)
LPSTAT_DEVICES = (
    "device for HP_LaserJet: ipp://printer\n"
    "device for Busy: usb://busy\n"
    "device for Broken: socket://broken\n"
    "bad line\n"
)
LPSTAT_DEFAULT = "system default destination: HP_LaserJet\n"


def test_parse_lpstat_combines_printers_devices_and_default():
    printers = parse_lpstat(LPSTAT_PRINTERS, LPSTAT_DEVICES, LPSTAT_DEFAULT)
    assert printers == (
        Printer(
            "HP_LaserJet",
            "HP LaserJet 1020",
            "ipp://printer",
            "idle",
            True,
            False,
        ),
        Printer("Busy", "", "usb://busy", "printing", False, False),
        Printer("Broken", "", "socket://broken", "disabled", False, False),
        Printer("Weird", "", "", "unknown", False, False),
    )
    assert parse_lpstat("") == ()


def test_parse_windows_printers_variants():
    payload = [
        {
            "Name": "Microsoft Print to PDF",
            "DriverName": "Microsoft Print To PDF",
            "PortName": "PORTPROMPT:",
            "PrinterStatus": 3,
            "Default": True,
            "Shared": False,
        },
        {
            "Name": "Shared Printer",
            "DriverName": "Generic",
            "PortName": "IP_1",
            "PrinterStatus": "Normal",
            "Default": False,
            "Shared": True,
        },
        {
            "Name": "Other Status",
            "PrinterStatus": 99,
        },
        {
            "Name": "Boolean Status",
            "PrinterStatus": True,
        },
        {"DriverName": "No name"},
        "junk",
    ]
    assert parse_windows_printers(json.dumps(payload)) == (
        Printer(
            "Microsoft Print to PDF",
            "Microsoft Print To PDF",
            "PORTPROMPT:",
            "idle",
            True,
            False,
        ),
        Printer("Shared Printer", "Generic", "IP_1", "Normal", False, True),
        Printer("Other Status", status=""),
        Printer("Boolean Status", status=""),
    )
    assert parse_windows_printers("broken") == ()


def test_parse_windows_graphics_variants():
    payload = [
        {
            "Name": "GPU 1",
            "AdapterCompatibility": "NVIDIA",
            "AdapterRAM": 4294967296,
            "DriverVersion": "1.2.3",
            "CurrentHorizontalResolution": 1920,
            "CurrentVerticalResolution": 1080,
            "CurrentRefreshRate": 60,
        },
        {
            "Name": "GPU 2",
            "CurrentHorizontalResolution": 0,
            "CurrentVerticalResolution": 1080,
        },
        {
            "Name": "GPU 3",
            "CurrentHorizontalResolution": 1280,
            "CurrentVerticalResolution": 720,
            "CurrentRefreshRate": 0,
        },
        {
            "Name": "GPU 4",
            "CurrentHorizontalResolution": 800,
            "CurrentVerticalResolution": 600,
            "CurrentRefreshRate": 75,
        },
        {"DriverVersion": "no name"},
    ]
    adapters, displays = parse_windows_graphics(json.dumps(payload))
    assert adapters == (
        GraphicsAdapter("GPU 1", "NVIDIA", 4294967296, driver_version="1.2.3"),
        GraphicsAdapter("GPU 2"),
        GraphicsAdapter("GPU 3"),
        GraphicsAdapter("GPU 4"),
    )
    assert displays == (
        Display("GPU 1", "1920x1080", 60, True),
        Display("GPU 3", "1280x720", None, False),
        Display("GPU 4", "800x600", 75, False),
    )
    assert parse_windows_graphics("broken") == ((), ())


def test_parse_xrandr_monitors_variants():
    text = (
        "Monitors: 2\n"
        " 0: +*eDP-1 1920/344x1080/193+0+0  eDP-1\n"
        " 1: +HDMI-1 2560/600x1440/340+1920+0  HDMI-1\n"
        "garbage\n"
    )
    assert parse_xrandr_monitors(text) == (
        Display("eDP-1", "1920x1080", primary=True),
        Display("HDMI-1", "2560x1440", primary=False),
    )
    assert parse_xrandr_monitors("") == ()


def test_parse_macos_displays_variants():
    payload = {
        "SPDisplaysDataType": [
            {
                "_name": "Apple M2",
                "sppci_vendor": "sppci_vendor_Apple",
                "spdisplays_vram": "16 GB",
                "spdisplays_ndrvs": [
                    {
                        "_name": "Color LCD",
                        "_spdisplays_pixels": "2560 x 1600",
                        "_spdisplays_resolution": "2560 x 1600 @ 60.00Hz",
                        "spdisplays_main": "spdisplays_yes",
                    },
                    {
                        "_name": "External",
                        "spdisplays_resolution": "1920 x 1080 @ 75Hz",
                        "spdisplays_main": "no",
                    },
                    {"_name": 5},
                    "junk",
                    {"_spdisplays_pixels": "1"},
                ],
            },
            {
                "sppci_model": "Second GPU",
                "spdisplays_vendor": "spdisplays_vendor_AMD",
            },
            {"_name": "Third", "spdisplays_vendor": "Realtek"},
            {"_name": "NoDisplays", "spdisplays_vram": "shared"},
            "junk",
            {"_name": ""},
        ]
    }
    adapters, displays = parse_macos_displays(json.dumps(payload))
    assert adapters == (
        GraphicsAdapter("Apple M2", "Apple", 16 * 1024**3),
        GraphicsAdapter("Second GPU", "AMD", 0),
        GraphicsAdapter("Third", "Realtek", 0),
        GraphicsAdapter("NoDisplays", "", 0),
    )
    assert displays == (
        Display("Color LCD", "2560 x 1600", 60, True),
        Display("External", "1920 x 1080", 75, False),
    )
    assert parse_macos_displays("broken") == ((), ())


def test_parse_macos_usb_variants():
    payload = {
        "SPUSBDataType": [
            {
                "_name": "USB 3.1 Bus",
                "host_controller": "x",
                "_items": [
                    {
                        "_name": "Hub",
                        "vendor_id": "0x05e3  (Genesys)",
                        "product_id": "0x0610",
                        "_items": [
                            {
                                "_name": "Keyboard",
                                "vendor_id": "0x046d",
                                "product_id": "0xc31c",
                                "serial_num": "ABC",
                            }
                        ],
                    },
                    {"_name": "No IDs", "_items": "not-a-list"},
                    {"vendor_id": "0x123", "product_id": "nohex"},
                    {"_name": "OnlyProduct", "product_id": "0x0001"},
                    "junk",
                ],
            },
            "junk",
            {"_name": "no ids no items"},
        ]
    }
    assert parse_macos_usb(json.dumps(payload)) == (
        HardwareDevice("USB", "Hub", "05e3", "0610"),
        HardwareDevice("USB", "Keyboard", "046d", "c31c", detail="ABC"),
        HardwareDevice("USB", "USB device", "0123", ""),
        HardwareDevice("USB", "OnlyProduct", "", "0001"),
    )
    assert parse_macos_usb("broken") == ()


def test_parse_macos_pci_variants():
    payload = {
        "SPPCIDataType": [
            {
                "_name": "Wi-Fi",
                "sppci_vendor": "Apple",
                "sppci_device_id": "0x1234",
                "sppci_device_type": "Network",
            },
            {"_name": ""},
            "junk",
        ]
    }
    assert parse_macos_pci(json.dumps(payload)) == (
        HardwareDevice("PCI", "Wi-Fi", "Apple", "0x1234", detail="Network"),
    )
    assert parse_macos_pci("broken") == ()


def test_parse_macos_hardware_variants():
    payload = {
        "SPHardwareDataType": [
            {
                "model_name": "MacBook Pro (16-inch, 2023)",
                "model_identifier": "Mac14,6",
                "chip_type": "Apple M2 Max",
                "boot_rom_version": "10151.61.4",
                "serial_number": "SERIAL",
            }
        ]
    }
    assert parse_macos_hardware(json.dumps(payload)) == FirmwareInfo(
        bios_vendor="Apple",
        bios_version="10151.61.4",
        board_vendor="Apple",
        board_name="Mac14,6",
        board_version="Apple M2 Max",
        product_name="MacBook Pro (16-inch, 2023)",
        serial="SERIAL",
    )
    fallback = {"SPHardwareDataType": [{"machine_name": "Mac mini"}]}
    assert parse_macos_hardware(json.dumps(fallback)).product_name == "Mac mini"
    assert parse_macos_hardware('{"SPHardwareDataType": []}') == FirmwareInfo()
    assert parse_macos_hardware('{"SPHardwareDataType": ["junk"]}') == FirmwareInfo()
    assert parse_macos_hardware("broken") == FirmwareInfo()


def test_parse_windows_devices_variants():
    payload = [
        {
            "FriendlyName": "USB Mouse",
            "InstanceId": "USB\\VID_046D&PID_C52B\\1",
            "Status": "OK",
            "Class": "Mouse",
        },
        {
            "FriendlyName": "PCI GPU",
            "InstanceId": "PCI\\VEN_10DE",
            "Status": "OK",
        },
        {
            "FriendlyName": "No Instance",
            "Class": "Net",
        },
        {"FriendlyName": "Nothing"},
        {"Class": "NoName"},
        "junk",
    ]
    assert parse_windows_devices(json.dumps(payload)) == (
        HardwareDevice("USB", "USB Mouse", status="OK", detail="USB\\VID_046D&PID_C52B\\1"),
        HardwareDevice("PCI", "PCI GPU", status="OK", detail="PCI\\VEN_10DE"),
        HardwareDevice("Net", "No Instance"),
        HardwareDevice("PnP", "Nothing"),
    )
    assert parse_windows_devices("broken") == ()


def test_parse_windows_drivers_variants():
    payload = [
        {
            "DeviceName": "NVIDIA GeForce",
            "DriverVersion": "31.0.15",
            "DriverProviderName": "NVIDIA",
            "DriverDate": "2024-01-01T00:00:00",
        },
        {"DeviceName": "No Version"},
        {"DriverVersion": "no name"},
    ]
    assert parse_windows_drivers(json.dumps(payload)) == (
        Driver("NVIDIA GeForce", "31.0.15", "NVIDIA", "2024-01-01T00:00:00"),
        Driver("No Version"),
    )
    assert parse_windows_drivers("broken") == ()


def test_parse_macos_drivers_variants():
    text = (
        "Index Refs Address            Size       Wired      Name (Version) UUID <Linked Against>\n"
        "    1   92 0xffffff8001a00000 0x1000     0x0        com.apple.kpi.bsd (24.0.0) ABC\n"
        "    2    3 0xffffff8001b00000 0x2000     0x0        com.example.driver (1.2.3) DEF\n"
        "not a driver line\n"
    )
    assert parse_macos_drivers(text) == (
        Driver("com.apple.kpi.bsd", "24.0.0"),
        Driver("com.example.driver", "1.2.3"),
    )
    assert parse_macos_drivers("") == ()


def test_parse_windows_firmware_variants():
    payload = {
        "Bios": {
            "Manufacturer": "Dell Inc.",
            "SMBIOSBIOSVersion": "1.2.3",
            "ReleaseDate": "/Date(1704067200000)/",
            "SerialNumber": "BIOS-SN",
        },
        "Board": {
            "Manufacturer": "Dell Inc.",
            "Product": "0ABC",
            "Version": "A00",
            "SerialNumber": "BOARD-SN",
        },
        "System": {"Model": "Latitude 7400"},
    }
    assert parse_windows_firmware(json.dumps(payload)) == FirmwareInfo(
        bios_vendor="Dell Inc.",
        bios_version="1.2.3",
        bios_date="2024-01-01",
        board_vendor="Dell Inc.",
        board_name="0ABC",
        board_version="A00",
        product_name="Latitude 7400",
        serial="BIOS-SN",
    )
    raw_date = {
        "Bios": {"ReleaseDate": "2023-05-01T00:00:00"},
        "Board": "not-a-dict",
        "System": None,
    }
    assert parse_windows_firmware(json.dumps(raw_date)).bios_date == "2023-05-01T00:00:00"
    huge = {"Bios": {"ReleaseDate": "/Date(999999999999999999999)/"}}
    assert (
        parse_windows_firmware(json.dumps(huge)).bios_date
        == "/Date(999999999999999999999)/"
    )
    assert parse_windows_firmware("broken") == FirmwareInfo()
    assert parse_windows_firmware("[]") == FirmwareInfo()
    assert parse_windows_firmware("{}") == FirmwareInfo()


def test_parse_windows_firmware_registry_fallback():
    payload = {
        "Bios": None,
        "Board": {"Manufacturer": ""},
        "System": {},
        "Registry": {
            "BIOSVendor": "American Megatrends",
            "BIOSVersion": "5.0",
            "BIOSReleaseDate": "05/12/2023",
            "BaseBoardManufacturer": "ASUSTeK",
            "BaseBoardProduct": "X570",
            "BaseBoardVersion": "Rev 1.0",
            "SystemProductName": "Custom PC",
        },
    }
    assert parse_windows_firmware("\ufeff" + json.dumps(payload)) == FirmwareInfo(
        bios_vendor="American Megatrends",
        bios_version="5.0",
        bios_date="2023-05-12",
        board_vendor="ASUSTeK",
        board_name="X570",
        board_version="Rev 1.0",
        product_name="Custom PC",
    )
    other_date = {
        "Registry": {"BIOSReleaseDate": "2023-05-01", "BaseBoardProduct": ""}
    }
    assert parse_windows_firmware(json.dumps(other_date)).bios_date == "2023-05-01"
    assert parse_windows_firmware(json.dumps({"Registry": {}})) == FirmwareInfo()
