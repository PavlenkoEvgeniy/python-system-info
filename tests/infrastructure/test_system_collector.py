import json
import socket
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest

from system_info.domain.models import (
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HostInfo,
    Printer,
)
from system_info.infrastructure import system_collector as sc
from system_info.infrastructure.command_runner import CommandError
from system_info.infrastructure.system_collector import SystemInfoCollector

HOST = HostInfo("host", "Linux", "6.8.0", datetime(2026, 12, 16, 9, 5, 7, tzinfo=timezone.utc))
# AF_PACKET exists only on Linux; tests must run on Windows and macOS too.
PACKET_FAMILY = getattr(socket, "AF_PACKET", 17)


class FakeRunner:
    def __init__(self, responses=None, errors=None):
        self.responses = responses or {}
        self.errors = errors or {}
        self.calls = []

    def run(self, args, timeout=5.0):
        key = tuple(args)
        self.calls.append((key, timeout))
        if key in self.errors:
            error = self.errors[key]
            if isinstance(error, Exception):
                raise error
            raise CommandError(error)
        if key not in self.responses:
            raise CommandError(f"unexpected command: {key}")
        return self.responses[key]


def fake_platform(**overrides):
    values = {
        "system": lambda: "Linux",
        "release": lambda: "6.8.0",
        "version": lambda: "#1 SMP",
        "machine": lambda: "x86_64",
        "processor": lambda: "x86_64",
        "win32_ver": lambda: ("11", "10.0.22631", "", ""),
        "win32_edition": lambda: "Professional",
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def make_psutil(**overrides):
    values = {
        "boot_time": lambda: 1765900000.0,
        "cpu_count": lambda logical=True: 8 if logical else 4,
        "cpu_freq": lambda: SimpleNamespace(current=2600.0, max=3500.0),
        "cpu_percent": lambda interval=None: 12.5,
        "virtual_memory": lambda: SimpleNamespace(
            total=16 * 1024**3,
            available=8 * 1024**3,
            used=8 * 1024**3,
            free=4 * 1024**3,
            percent=50.0,
        ),
        "swap_memory": lambda: SimpleNamespace(
            total=2 * 1024**3,
            used=512 * 1024**2,
            free=1536 * 1024**2,
            percent=25.0,
        ),
        "disk_partitions": lambda all=False: [
            SimpleNamespace(device="/dev/sda2", mountpoint="/", fstype="ext4")
        ],
        "disk_usage": lambda mount: SimpleNamespace(
            total=100, used=40, free=60, percent=40.0
        ),
        "net_if_addrs": lambda: {
            "eth0": [
                SimpleNamespace(family=socket.AF_INET, address="192.168.1.10"),
                SimpleNamespace(family=socket.AF_INET6, address="fe80::1"),
                SimpleNamespace(family=PACKET_FAMILY, address="00:11:22:33:44:55"),
            ]
        },
        "net_if_stats": lambda: {
            "eth0": SimpleNamespace(mtu=1500, speed=1000, isup=True)
        },
        "users": lambda: [SimpleNamespace(name="alice")],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def ps_key(script):
    return tuple(sc.POWERSHELL_ARGS) + (script,)


LINUX_RESPONSES = {
    ("lsblk", "-J", "-b", "-d", "-o", "NAME,MODEL,SERIAL,SIZE,TYPE"): json.dumps(
        {
            "blockdevices": [
                {
                    "name": "sda",
                    "model": "Samsung SSD",
                    "serial": "S123",
                    "size": 500107862016,
                    "type": "disk",
                },
                {"name": "loop0", "model": "", "serial": "", "size": 1, "type": "loop"},
            ]
        }
    ),
    ("lspci", "-nnk"): (
        "00:02.0 VGA compatible controller [0300]: Intel Corporation HD Graphics 530 "
        "[8086:191b] (rev 06)\n"
        "\tKernel driver in use: i915\n"
        "00:1f.3 Audio device [0403]: Intel Corporation HD Audio [8086:a170]\n"
        "\tKernel driver in use: snd_hda_intel\n"
    ),
    ("xrandr", "--listmonitors"): (
        "Monitors: 2\n"
        " 0: +*eDP-1 1920/344x1080/193+0+0  eDP-1\n"
        " 1: +HDMI-1 2560/600x1440/340+1920+0  HDMI-1\n"
    ),
    ("lsusb",): "Bus 001 Device 002: ID 046d:c52b Logitech Mouse\n",
    ("lpstat", "-lp"): (
        "printer HP_LaserJet is idle.  enabled since Tue\n"
        "\tDescription: HP LaserJet 1020\n"
    ),
    ("lpstat", "-v"): "device for HP_LaserJet: ipp://printer\n",
    ("lpstat", "-d"): "system default destination: HP_LaserJet\n",
    ("lsmod",): (
        "Module                  Size  Used by\n"
        "nvidia              123 5 nvidia_drm\n"
        "binfmt_misc          20480 0\n"
    ),
}


def test_default_constructor_uses_system_values(monkeypatch):
    collector = SystemInfoCollector()
    assert collector._platform == sc.platform.system()
    assert collector._host_provider is sc._host_info
    monkeypatch.setattr(sc.platform, "node", lambda: "my-host")
    monkeypatch.setattr(sc.platform, "system", lambda: "Linux")
    monkeypatch.setattr(sc.platform, "release", lambda: "6.8.0")
    host = sc._host_info()
    assert host.hostname == "my-host"
    assert host.os_name == "Linux"
    assert host.os_version == "6.8.0"


def test_collect_linux_happy_path(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    (proc / "cpuinfo").write_text(
        "processor : 0\nmodel name : Intel(R) Core(TM) i7\nvendor_id : GenuineIntel\n",
        encoding="utf-8",
    )
    os_release = tmp_path / "os-release"
    os_release.write_text('PRETTY_NAME="Ubuntu 24.04 LTS"\n', encoding="utf-8")
    dmi = tmp_path / "dmi"
    dmi.mkdir()
    (dmi / "bios_vendor").write_text("American Megatrends\n", encoding="utf-8")
    (dmi / "bios_version").write_text("1.2.3\n", encoding="utf-8")
    (dmi / "board_name").write_text("GL752VW\n", encoding="utf-8")
    (dmi / "product_name").write_text("GL752VW\n", encoding="utf-8")
    (dmi / "product_serial").write_text("SN123\n", encoding="utf-8")
    modules = tmp_path / "modules"
    (modules / "nvidia").mkdir(parents=True)
    (modules / "nvidia" / "version").write_text("580.1\n", encoding="utf-8")

    collector = SystemInfoCollector(
        runner=FakeRunner(LINUX_RESPONSES),
        platform_name="Linux",
        proc_root=proc,
        os_release=os_release,
        dmi_root=dmi,
        module_root=modules,
        psutil_module=make_psutil(),
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    result = collector.collect()
    snapshot = result.snapshot
    assert result.notes == ()

    assert snapshot.system.name == "Ubuntu 24.04 LTS"
    assert snapshot.system.kernel == "6.8.0"
    assert snapshot.system.architecture == "x86_64"
    assert snapshot.system.build == "#1 SMP"
    assert snapshot.system.boot_time is not None
    assert snapshot.system.username == "alice"
    assert snapshot.system.logged_in_users == ("alice",)

    assert snapshot.cpu.model == "Intel(R) Core(TM) i7"
    assert snapshot.cpu.vendor == "GenuineIntel"
    assert snapshot.cpu.physical_cores == 4
    assert snapshot.cpu.logical_cores == 8
    assert snapshot.cpu.frequency_mhz == 2600.0
    assert snapshot.cpu.max_frequency_mhz == 3500.0
    assert snapshot.cpu.usage_percent == 12.5

    assert snapshot.memory.total_bytes == 16 * 1024**3
    assert snapshot.memory.swap_percent == 25.0

    assert len(snapshot.partitions) == 1
    assert snapshot.partitions[0].device == "/dev/sda2"
    assert snapshot.partitions[0].filesystem == "ext4"

    assert len(snapshot.disks) == 1
    assert snapshot.disks[0].name == "sda"

    assert len(snapshot.graphics) == 1
    assert snapshot.graphics[0].name == "Intel Corporation HD Graphics 530"
    assert snapshot.graphics[0].driver == "i915"
    assert snapshot.displays[0].name == "eDP-1"
    assert snapshot.displays[0].resolution == "1920x1080"
    assert snapshot.displays[0].primary is True

    assert snapshot.network[0].name == "eth0"
    assert snapshot.network[0].mac_address == "00:11:22:33:44:55"
    assert snapshot.network[0].ipv4 == ("192.168.1.10",)
    assert snapshot.network[0].ipv6 == ("fe80::1",)
    assert snapshot.network[0].mtu == 1500
    assert snapshot.network[0].speed_mbps == 1000
    assert snapshot.network[0].is_up is True

    buses = [device.bus for device in snapshot.devices]
    assert buses == ["USB", "PCI", "PCI"]
    assert snapshot.devices[0].name == "Logitech Mouse"
    assert snapshot.devices[1].driver == "i915"

    assert len(snapshot.printers) == 1
    assert snapshot.printers[0].name == "HP_LaserJet"
    assert snapshot.printers[0].is_default is True
    assert snapshot.printers[0].port == "ipp://printer"

    drivers = {driver.name: driver for driver in snapshot.drivers}
    assert drivers["nvidia"].version == "580.1"
    assert drivers["nvidia"].used_by == "nvidia_drm"
    assert drivers["binfmt_misc"].version == ""

    assert snapshot.firmware.bios_vendor == "American Megatrends"
    assert snapshot.firmware.bios_version == "1.2.3"
    assert snapshot.firmware.bios_date == ""
    assert snapshot.firmware.board_name == "GL752VW"
    assert snapshot.firmware.serial == "SN123"


WINDOWS_RESPONSES = {
    ps_key(sc.WINDOWS_CPU_SCRIPT): json.dumps(
        {"Name": "Intel(R) Core(TM) i7", "Manufacturer": "GenuineIntel"}
    ),
    ps_key(sc.WINDOWS_DISKS_SCRIPT): json.dumps(
        {
            "Number": 0,
            "FriendlyName": "Samsung SSD",
            "SerialNumber": "SN1",
            "Size": 1000,
            "MediaType": "SSD",
        }
    ),
    ps_key(sc.WINDOWS_GRAPHICS_SCRIPT): json.dumps(
        {
            "Name": "NVIDIA GeForce",
            "AdapterCompatibility": "NVIDIA",
            "AdapterRAM": 4294967296,
            "DriverVersion": "31.0.15",
            "CurrentHorizontalResolution": 1920,
            "CurrentVerticalResolution": 1080,
            "CurrentRefreshRate": 60,
        }
    ),
    ps_key(sc.WINDOWS_DEVICES_SCRIPT): json.dumps(
        {
            "FriendlyName": "USB Mouse",
            "InstanceId": "USB\\VID_046D&PID_C52B\\1",
            "Status": "OK",
            "Class": "Mouse",
        }
    ),
    ps_key(sc.WINDOWS_PRINTERS_SCRIPT): json.dumps(
        {
            "Name": "Microsoft Print to PDF",
            "DriverName": "Microsoft Print To PDF",
            "PortName": "PORTPROMPT:",
            "PrinterStatus": 3,
            "Shared": False,
            "Default": True,
        }
    ),
    ps_key(sc.WINDOWS_DRIVERS_SCRIPT): json.dumps(
        {
            "DeviceName": "NVIDIA GeForce",
            "DriverVersion": "31.0.15",
            "DriverProviderName": "NVIDIA",
            "DriverDate": "2024-01-01T00:00:00",
        }
    ),
    ps_key(sc.WINDOWS_FIRMWARE_SCRIPT): json.dumps(
        {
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
            },
            "System": {"Model": "Latitude 7400"},
        }
    ),
}


def test_collect_windows_happy_path(tmp_path):
    runner = FakeRunner(WINDOWS_RESPONSES)
    collector = SystemInfoCollector(
        runner=runner,
        platform_name="win32",
        proc_root=tmp_path / "proc",
        os_release=tmp_path / "os-release",
        psutil_module=make_psutil(),
        platform_module=fake_platform(
            win32_ver=lambda: ("11", "10.0.22631", "", ""),
            win32_edition=lambda: "Professional",
        ),
        host_provider=lambda: HOST,
    )
    result = collector.collect()
    snapshot = result.snapshot
    assert result.notes == ()
    assert snapshot.system.name == "Windows Professional 11"
    assert snapshot.cpu.model == "Intel(R) Core(TM) i7"
    assert snapshot.cpu.vendor == "GenuineIntel"
    assert snapshot.disks[0].name == "Disk 0"
    assert snapshot.graphics[0].name == "NVIDIA GeForce"
    assert snapshot.displays[0].resolution == "1920x1080"
    assert snapshot.devices[0].name == "USB Mouse"
    assert snapshot.devices[0].bus == "USB"
    assert snapshot.printers[0].name == "Microsoft Print to PDF"
    assert snapshot.drivers[0].name == "NVIDIA GeForce"
    assert snapshot.firmware.bios_date == "2024-01-01"
    assert snapshot.firmware.product_name == "Latitude 7400"
    assert all(
        timeout == sc.COMMAND_TIMEOUT_SECONDS
        for key, timeout in runner.calls
        if key[0] == "powershell"
    )


def test_collect_darwin_happy_path(tmp_path):
    responses = {
        ("sw_vers",): "ProductName:\tmacOS\nProductVersion:\t15.2\n",
        ("sysctl", "-n", "machdep.cpu.brand_string"): "Apple M2\n",
        ("system_profiler", "SPDisplaysDataType", "-json"): json.dumps(
            {
                "SPDisplaysDataType": [
                    {
                        "_name": "Apple M2",
                        "sppci_vendor": "sppci_vendor_Apple",
                        "spdisplays_vram": "16 GB",
                        "spdisplays_ndrvs": [
                            {
                                "_name": "Color LCD",
                                "_spdisplays_pixels": "2560 x 1600",
                                "_spdisplays_resolution": "2560 x 1600 @ 60Hz",
                                "spdisplays_main": "spdisplays_yes",
                            }
                        ],
                    }
                ]
            }
        ),
        ("system_profiler", "SPUSBDataType", "-json"): json.dumps(
            {
                "SPUSBDataType": [
                    {
                        "_items": [
                            {
                                "_name": "Receiver",
                                "vendor_id": "0x046d",
                                "product_id": "0xc52b",
                            }
                        ]
                    }
                ]
            }
        ),
        ("system_profiler", "SPPCIDataType", "-json"): json.dumps(
            {
                "SPPCIDataType": [
                    {
                        "_name": "Wi-Fi",
                        "sppci_vendor": "Apple",
                        "sppci_device_id": "0x1234",
                        "sppci_device_type": "Network",
                    }
                ]
            }
        ),
        ("system_profiler", "SPHardwareDataType", "-json"): json.dumps(
            {
                "SPHardwareDataType": [
                    {
                        "model_name": "MacBook Pro",
                        "model_identifier": "Mac14,6",
                        "chip_type": "Apple M2",
                        "boot_rom_version": "10151.61.4",
                        "serial_number": "SERIAL",
                    }
                ]
            }
        ),
        ("kmutil", "showloaded", "--list-only"): (
            "Index Refs Address Size Wired Name (Version) UUID\n"
            "    1   92 0xffffff 0x1000 0x0 com.apple.kpi.bsd (24.0.0) ABC\n"
        ),
        ("lpstat", "-lp"): "",
        ("lpstat", "-v"): "",
        ("lpstat", "-d"): "",
    }
    collector = SystemInfoCollector(
        runner=FakeRunner(responses),
        platform_name="darwin",
        proc_root=tmp_path / "proc",
        os_release=tmp_path / "os-release",
        psutil_module=make_psutil(),
        platform_module=fake_platform(
            system=lambda: "Darwin",
            release=lambda: "24.1.0",
            version=lambda: "24C101",
            machine=lambda: "arm64",
            processor=lambda: "arm64",
        ),
        host_provider=lambda: HOST,
    )
    result = collector.collect()
    snapshot = result.snapshot
    assert result.notes == ()
    assert snapshot.system.name == "macOS 15.2"
    assert snapshot.cpu.model == "Apple M2"
    assert snapshot.cpu.vendor == ""
    assert snapshot.disks == ()
    assert snapshot.graphics[0].name == "Apple M2"
    assert snapshot.graphics[0].vendor == "Apple"
    assert snapshot.graphics[0].memory_bytes == 16 * 1024**3
    assert snapshot.displays[0].name == "Color LCD"
    assert snapshot.displays[0].refresh_hz == 60
    assert [device.bus for device in snapshot.devices] == ["USB", "PCI"]
    assert snapshot.drivers == (Driver("com.apple.kpi.bsd", "24.0.0"),)
    assert snapshot.firmware.product_name == "MacBook Pro"
    assert snapshot.printers == ()


def test_os_name_fallback_branches(tmp_path):
    runner = FakeRunner({}, {("sw_vers",): "sw_vers failed"})
    linux_platform = fake_platform()
    assert sc._os_name("linux", runner, tmp_path / "missing", linux_platform) == "Linux 6.8.0"

    empty_release = tmp_path / "empty"
    empty_release.write_text("NAME=\n", encoding="utf-8")
    assert sc._os_name("linux", runner, empty_release, linux_platform) == "Linux 6.8.0"

    windows_platform = fake_platform(
        win32_ver=lambda: ("11", "10.0", "", ""),
        win32_edition=lambda: None,
    )
    assert sc._os_name("win32", runner, empty_release, windows_platform) == "Windows 11"

    darwin_platform = fake_platform(
        system=lambda: "Darwin", release=lambda: "24.1.0"
    )
    assert sc._os_name("darwin", runner, empty_release, darwin_platform) == "macOS 24.1.0"

    empty_runner = FakeRunner({("sw_vers",): "garbage\n"})
    assert sc._os_name("darwin", empty_runner, empty_release, darwin_platform) == "macOS 24.1.0"


def test_cpu_identity_branches(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    platform_module = fake_platform(processor=lambda: "FallbackCPU")
    cpuinfo = proc / "cpuinfo"
    cpuinfo.write_text("flags : fpu\n", encoding="utf-8")
    assert sc._cpu_identity("linux", FakeRunner(), proc, platform_module) == (
        "FallbackCPU",
        "",
    )
    assert sc._cpu_identity("linux", FakeRunner(), tmp_path / "none", platform_module) == (
        "FallbackCPU",
        "",
    )

    win_platform = fake_platform(processor=lambda: "FallbackCPU")
    win_empty = FakeRunner({ps_key(sc.WINDOWS_CPU_SCRIPT): "[]"})
    assert sc._cpu_identity("win32", win_empty, proc, win_platform) == ("FallbackCPU", "")
    win_error = FakeRunner({}, {ps_key(sc.WINDOWS_CPU_SCRIPT): "powershell failed"})
    assert sc._cpu_identity("win32", win_error, proc, win_platform) == ("FallbackCPU", "")

    darwin_platform = fake_platform(processor=lambda: "FallbackCPU")
    darwin_empty = FakeRunner({("sysctl", "-n", "machdep.cpu.brand_string"): "\n"})
    assert sc._cpu_identity("darwin", darwin_empty, proc, darwin_platform) == (
        "FallbackCPU",
        "",
    )
    darwin_error = FakeRunner(
        {}, {("sysctl", "-n", "machdep.cpu.brand_string"): "sysctl failed"}
    )
    assert sc._cpu_identity("darwin", darwin_error, proc, darwin_platform) == (
        "FallbackCPU",
        "",
    )


def test_collect_cpu_optional_values(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    (proc / "cpuinfo").write_text("model name : CPU\n", encoding="utf-8")

    def cpu_count(logical=True):
        return None

    psutil = make_psutil(
        cpu_count=cpu_count,
        cpu_freq=lambda: None,
        cpu_percent=lambda interval=None: None,
    )
    collector = SystemInfoCollector(
        runner=FakeRunner(),
        platform_name="Linux",
        proc_root=proc,
        os_release=tmp_path / "os-release",
        psutil_module=psutil,
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    cpu = collector._collect_cpu()
    assert cpu.physical_cores == 0
    assert cpu.logical_cores == 0
    assert cpu.frequency_mhz == 0.0
    assert cpu.max_frequency_mhz == 0.0
    assert cpu.usage_percent == 0.0

    psutil_zero = make_psutil(
        cpu_freq=lambda: SimpleNamespace(current=None),
    )
    collector._psutil = psutil_zero
    cpu = collector._collect_cpu()
    assert cpu.frequency_mhz == 0.0
    assert cpu.max_frequency_mhz == 0.0


def test_collect_system_users_and_locale_fallbacks(tmp_path, monkeypatch):
    platform_module = fake_platform()
    psutil_error = make_psutil(users=lambda: (_ for _ in ()).throw(RuntimeError("denied")))
    collector = SystemInfoCollector(
        runner=FakeRunner(),
        platform_name="Linux",
        proc_root=tmp_path / "proc",
        os_release=tmp_path / "os-release",
        psutil_module=psutil_error,
        platform_module=platform_module,
        host_provider=lambda: HOST,
    )
    monkeypatch.setattr(sc.getpass, "getuser", lambda: "fallback-user")
    monkeypatch.setattr(sc.locale, "getlocale", lambda: (None, None))
    details = collector._collect_system()
    assert details.username == "fallback-user"
    assert details.logged_in_users == ()
    assert details.locale == ""
    assert details.name == "Linux 6.8.0"

    def broken_getuser():
        raise KeyError("no user")

    def broken_locale():
        raise ValueError("broken locale")

    monkeypatch.setattr(sc.getpass, "getuser", broken_getuser)
    monkeypatch.setattr(sc.locale, "getlocale", broken_locale)
    details = collector._collect_system()
    assert details.username == ""
    assert details.locale == ""

    assert sc._safe_users(SimpleNamespace(users=lambda: [
        SimpleNamespace(name="alice"),
        SimpleNamespace(name="alice"),
        SimpleNamespace(name=""),
    ])) == ("alice",)
    assert sc._safe_users(SimpleNamespace(
        users=lambda: (_ for _ in ()).throw(RuntimeError("denied"))
    )) == ()


def test_partitions_skip_pseudo_and_unavailable(tmp_path):
    partitions = [
        SimpleNamespace(device="/dev/loop0", mountpoint="/snap/x", fstype="squashfs"),
        SimpleNamespace(device="/dev/sda3", mountpoint="/snap/y", fstype="squashfs"),
        SimpleNamespace(device="/dev/sda4", mountpoint="/mnt/broken", fstype="ext4"),
        SimpleNamespace(device="/dev/sda1", mountpoint="/boot", fstype=None),
        SimpleNamespace(device="/dev/sda2", mountpoint="/", fstype="ext4"),
    ]

    def disk_usage(mount):
        if mount == "/mnt/broken":
            raise OSError("permission denied")
        return SimpleNamespace(total=100, used=40, free=60, percent=40.0)

    psutil = make_psutil(disk_partitions=lambda all=False: partitions, disk_usage=disk_usage)
    collector = SystemInfoCollector(
        runner=FakeRunner(),
        platform_name="Linux",
        psutil_module=psutil,
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    result = collector._collect_partitions()
    assert [partition.mountpoint for partition in result] == ["/", "/boot"]
    assert result[0].filesystem == "ext4"
    assert result[1].filesystem == ""


def test_network_edge_cases():
    addrs = {
        "eth0": [
            SimpleNamespace(family=PACKET_FAMILY, address="(incomplete)"),
            SimpleNamespace(family=PACKET_FAMILY, address="aa:bb:cc:dd:ee:ff"),
            SimpleNamespace(family=PACKET_FAMILY, address="11:22:33:44:55:66"),
            SimpleNamespace(family=socket.AF_INET, address="10.0.0.2"),
        ],
        "stats-only": [],
    }
    stats = {
        "eth0": SimpleNamespace(mtu=None, speed=None, isup=False),
        "stats-only": None,
    }
    psutil = make_psutil(net_if_addrs=lambda: addrs, net_if_stats=lambda: stats)
    collector = SystemInfoCollector(
        runner=FakeRunner(),
        platform_name="Linux",
        psutil_module=psutil,
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    adapters = collector._collect_network()
    eth0 = next(adapter for adapter in adapters if adapter.name == "eth0")
    assert eth0.mac_address == "aa:bb:cc:dd:ee:ff"
    assert eth0.ipv4 == ("10.0.0.2",)
    assert eth0.ipv6 == ()
    assert eth0.mtu == 0
    assert eth0.speed_mbps == 0
    assert eth0.is_up is False
    stats_only = next(adapter for adapter in adapters if adapter.name == "stats-only")
    assert stats_only.mac_address == ""
    assert stats_only.mtu == 0
    assert stats_only.is_up is False


def test_best_effort_helper():
    assert sc._best_effort(lambda: 5, 0) == 5
    assert sc._best_effort(lambda: (_ for _ in ()).throw(RuntimeError()), 0) == 0


def test_linux_graphics_xrandr_failure_is_silent():
    runner = FakeRunner(
        {("lspci", "-nnk"): LINUX_RESPONSES[("lspci", "-nnk")]},
        {("xrandr", "--list-monitors"): "xrandr missing"},
    )
    collector = SystemInfoCollector(
        runner=runner,
        platform_name="Linux",
        psutil_module=make_psutil(),
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    graphics, displays = collector._collect_graphics()
    assert len(graphics) == 1
    assert displays == ()


def test_linux_devices_lsusb_failure_is_ignored():
    runner = FakeRunner(
        {("lspci", "-nnk"): LINUX_RESPONSES[("lspci", "-nnk")]},
        {("lsusb",): "lsusb missing"},
    )
    collector = SystemInfoCollector(
        runner=runner,
        platform_name="Linux",
        psutil_module=make_psutil(),
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    devices = collector._collect_devices()
    assert [device.bus for device in devices] == ["PCI", "PCI"]


def test_linux_printers_lpstat_failures():
    collector = SystemInfoCollector(
        runner=FakeRunner({}, {("lpstat", "-lp"): "no destinations"}),
        platform_name="Linux",
        psutil_module=make_psutil(),
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    assert collector._collect_printers() == ()

    runner = FakeRunner(
        {("lpstat", "-lp"): LINUX_RESPONSES[("lpstat", "-lp")]},
        {
            ("lpstat", "-v"): "no devices",
            ("lpstat", "-d"): "no default",
        },
    )
    collector._runner = runner
    printers = collector._collect_printers()
    assert printers[0].port == ""
    assert printers[0].is_default is False


def test_section_failures_become_notes(tmp_path, monkeypatch):
    runner = FakeRunner(
        {("lpstat", "-lp"): LINUX_RESPONSES[("lpstat", "-lp")]},
        {
            ("lsblk", "-J", "-b", "-d", "-o", "NAME,MODEL,SERIAL,SIZE,TYPE"): "lsblk missing",
            ("lspci", "-nnk"): "lspci missing",
            ("lsusb",): "lsusb missing",
            ("xrandr", "--list-monitors"): "xrandr missing",
        },
    )
    psutil = make_psutil(
        disk_partitions=lambda all=False: [
            SimpleNamespace(device="/dev/sda2", mountpoint="/", fstype="ext4")
        ],
        users=lambda: [],
    )
    collector = SystemInfoCollector(
        runner=runner,
        platform_name="Linux",
        proc_root=tmp_path / "proc",
        os_release=tmp_path / "os-release",
        dmi_root=tmp_path / "dmi",
        module_root=tmp_path / "modules",
        psutil_module=psutil,
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
    )
    monkeypatch.setattr(
        collector,
        "_collect_cpu",
        lambda: (_ for _ in ()).throw(RuntimeError()),
    )
    result = collector.collect()
    notes = {note.section: note.message for note in result.notes}
    assert notes["Disks"] == "lsblk missing"
    assert notes["Graphics"] == "lspci missing"
    assert notes["Devices"] == "lspci missing"
    assert notes["CPU"] == "RuntimeError"
    assert result.snapshot.cpu.model == ""
    assert result.snapshot.disks == ()
    assert result.snapshot.graphics == ()
    assert result.snapshot.displays == ()
    assert result.snapshot.devices == ()
    assert len(result.snapshot.partitions) == 1
    assert result.snapshot.firmware.bios_vendor == ""


def test_windows_scripts_project_properties_and_have_fallbacks():
    assert sc.COMMAND_TIMEOUT_SECONDS >= 30.0
    assert "Encoding]::UTF8" in sc.POWERSHELL_PREAMBLE
    assert "-Property" in sc.WINDOWS_CPU_SCRIPT
    assert "-Property" in sc.WINDOWS_GRAPHICS_SCRIPT
    assert "Get-PnpDevice -Class Display" in sc.WINDOWS_GRAPHICS_SCRIPT
    assert "-Property" in sc.WINDOWS_DRIVERS_SCRIPT
    assert "HKLM:\\HARDWARE\\DESCRIPTION\\System\\BIOS" in sc.WINDOWS_FIRMWARE_SCRIPT


class FakeNative:
    def __init__(self, cpu=("", ""), graphics=((), ()), printers=(), firmware=None):
        self.cpu = cpu
        self.graphics = graphics
        self.printers = printers
        self.firmware = FirmwareInfo() if firmware is None else firmware

    def read_cpu_identity(self):
        return self.cpu

    def read_graphics(self):
        return self.graphics

    def read_printers(self):
        return self.printers

    def read_firmware(self):
        return self.firmware


def make_windows_collector(runner, native=None):
    return SystemInfoCollector(
        runner=runner,
        platform_name="win32",
        psutil_module=make_psutil(),
        platform_module=fake_platform(),
        host_provider=lambda: HOST,
        native_probe=native,
    )


def test_windows_native_probe_is_loaded_lazily(monkeypatch):
    native = FakeNative()
    monkeypatch.setattr(
        sc.WindowsNativeProbe, "load", classmethod(lambda cls: native)
    )
    lazy = make_windows_collector(FakeRunner())
    assert lazy._windows_native() is native
    injected = make_windows_collector(FakeRunner(), native)
    assert injected._windows_native() is native


def test_cpu_identity_uses_native_fallback(tmp_path):
    proc = tmp_path / "proc"
    proc.mkdir()
    win_platform = fake_platform(processor=lambda: "FallbackCPU")
    runner_err = FakeRunner({}, {ps_key(sc.WINDOWS_CPU_SCRIPT): "blocked"})
    assert sc._cpu_identity(
        "win32",
        runner_err,
        proc,
        win_platform,
        native=FakeNative(cpu=("Native CPU", "Native Vendor")),
    ) == ("Native CPU", "Native Vendor")
    assert sc._cpu_identity(
        "win32",
        runner_err,
        proc,
        win_platform,
        native=FakeNative(),
    ) == ("FallbackCPU", "")
    runner_empty = FakeRunner({ps_key(sc.WINDOWS_CPU_SCRIPT): "[]"})
    assert sc._cpu_identity(
        "win32",
        runner_empty,
        proc,
        win_platform,
        native=FakeNative(cpu=("Native CPU", "")),
    ) == ("Native CPU", "")


def test_collect_cpu_windows_uses_native_probe():
    collector = make_windows_collector(
        FakeRunner({}, {ps_key(sc.WINDOWS_CPU_SCRIPT): "denied"}),
        FakeNative(cpu=("Native CPU", "Vendor")),
    )
    cpu = collector._collect_cpu()
    assert cpu.model == "Native CPU"
    assert cpu.vendor == "Vendor"


def test_windows_graphics_native_fallback():
    native_graphics = (
        (GraphicsAdapter("Native GPU"),),
        (Display("DISPLAY1", "1920x1080", primary=True),),
    )
    runner_err = FakeRunner(
        {}, {ps_key(sc.WINDOWS_GRAPHICS_SCRIPT): "powershell blocked"}
    )
    collector = make_windows_collector(
        runner_err, FakeNative(graphics=native_graphics)
    )
    assert collector._collect_graphics() == native_graphics

    collector._runner = FakeRunner({ps_key(sc.WINDOWS_GRAPHICS_SCRIPT): "[]"})
    assert collector._collect_graphics() == native_graphics

    with pytest.raises(CommandError):
        make_windows_collector(runner_err, FakeNative())._collect_graphics()


def test_windows_printers_native_fallback():
    native_printers = (Printer("Native Printer", "Driver", "PORT"),)
    runner_err = FakeRunner(
        {}, {ps_key(sc.WINDOWS_PRINTERS_SCRIPT): "powershell blocked"}
    )
    collector = make_windows_collector(
        runner_err, FakeNative(printers=native_printers)
    )
    assert collector._collect_printers() == native_printers

    collector._runner = FakeRunner({ps_key(sc.WINDOWS_PRINTERS_SCRIPT): "[]"})
    assert collector._collect_printers() == native_printers

    with pytest.raises(CommandError):
        make_windows_collector(runner_err, FakeNative())._collect_printers()


def test_windows_firmware_native_fallback():
    native_firmware = FirmwareInfo(bios_vendor="AMI", bios_version="1.0")
    runner_err = FakeRunner(
        {}, {ps_key(sc.WINDOWS_FIRMWARE_SCRIPT): "powershell blocked"}
    )
    collector = make_windows_collector(
        runner_err, FakeNative(firmware=native_firmware)
    )
    assert collector._collect_firmware() == native_firmware

    collector._runner = FakeRunner({ps_key(sc.WINDOWS_FIRMWARE_SCRIPT): "{}"})
    assert collector._collect_firmware() == native_firmware

    with pytest.raises(CommandError):
        make_windows_collector(runner_err, FakeNative())._collect_firmware()


def test_collect_windows_runtime_platform_name(tmp_path):
    runner = FakeRunner(WINDOWS_RESPONSES)
    collector = SystemInfoCollector(
        runner=runner,
        platform_name="Windows",
        proc_root=tmp_path / "proc",
        os_release=tmp_path / "os-release",
        psutil_module=make_psutil(),
        platform_module=fake_platform(
            system=lambda: "Windows",
            win32_ver=lambda: ("11", "10.0.26200", "", ""),
            win32_edition=lambda: "Professional",
        ),
        host_provider=lambda: HOST,
    )
    result = collector.collect()
    assert result.notes == ()
    assert result.snapshot.system.name == "Windows Professional 11"
    assert result.snapshot.cpu.model == "Intel(R) Core(TM) i7"
    assert result.snapshot.disks[0].name == "Disk 0"
    assert result.snapshot.graphics[0].name == "NVIDIA GeForce"
    assert result.snapshot.devices[0].name == "USB Mouse"
    assert result.snapshot.printers[0].name == "Microsoft Print to PDF"
    assert result.snapshot.drivers[0].name == "NVIDIA GeForce"
    assert result.snapshot.firmware.bios_vendor == "Dell Inc."
    assert not any(
        key[0] in ("lsblk", "lspci", "lsmod") for key, _timeout in runner.calls
    )


def test_is_windows_accepts_platform_names():
    assert sc._is_windows("Windows")
    assert sc._is_windows("win32")
    assert not sc._is_windows("Linux")
    assert not sc._is_windows("Darwin")


def test_resolve_powershell_prefers_path(monkeypatch):
    monkeypatch.setattr(
        sc.shutil,
        "which",
        lambda name: "found" if name == "powershell" else None,
    )
    assert sc._resolve_powershell() == "powershell"


def test_resolve_powershell_uses_system_root_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(sc.shutil, "which", lambda name: None)
    monkeypatch.setattr(sc.os, "name", "nt")
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    system32 = (
        tmp_path / "System32" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    )
    system32.parent.mkdir(parents=True)
    system32.write_text("", encoding="utf-8")
    assert sc._resolve_powershell() == str(system32)

    system32.unlink()
    sysnative = (
        tmp_path / "Sysnative" / "WindowsPowerShell" / "v1.0" / "powershell.exe"
    )
    sysnative.parent.mkdir(parents=True)
    sysnative.write_text("", encoding="utf-8")
    assert sc._resolve_powershell() == str(sysnative)


def test_resolve_powershell_falls_back_to_pwsh_then_default(monkeypatch, tmp_path):
    monkeypatch.setattr(sc.os, "name", "nt")
    monkeypatch.setenv("SystemRoot", str(tmp_path))
    monkeypatch.setattr(
        sc.shutil,
        "which",
        lambda name: "/usr/bin/pwsh" if name == "pwsh" else None,
    )
    assert sc._resolve_powershell() == "pwsh"
    monkeypatch.setattr(sc.shutil, "which", lambda name: None)
    assert sc._resolve_powershell() == "powershell"


def test_resolve_powershell_skips_windows_paths_on_posix(monkeypatch):
    monkeypatch.setattr(sc.os, "name", "posix")
    monkeypatch.setattr(sc.shutil, "which", lambda name: None)
    assert sc._resolve_powershell() == "powershell"
