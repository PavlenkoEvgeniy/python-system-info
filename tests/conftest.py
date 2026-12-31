import gc
from datetime import datetime, timezone

import pytest
import tkinter as tk

from system_info.domain.models import (
    CollectionNote,
    CollectionResult,
    CpuInfo,
    DiskDevice,
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    HostInfo,
    MemoryInfo,
    NetworkAdapter,
    Partition,
    Printer,
    SystemDetails,
    SystemSnapshot,
)
from system_info.ui.i18n import set_language


@pytest.fixture(autouse=True)
def reset_language():
    set_language("en")
    yield
    set_language("en")


@pytest.fixture
def tk_root():
    try:
        root = tk.Tk()
    except tk.TclError as exc:  # pragma: no cover - headless environment without xvfb
        pytest.skip(f"Tk unavailable: {exc}")
    root.withdraw()
    yield root
    try:
        root.destroy()
    except tk.TclError:
        pass
    gc.collect()


@pytest.fixture
def sample_host():
    return HostInfo(
        hostname="test-host",
        os_name="Linux",
        os_version="6.8.0",
        captured_at=datetime(2026, 12, 16, 9, 5, 7, tzinfo=timezone.utc),
    )


@pytest.fixture
def sample_snapshot(sample_host):
    return SystemSnapshot(
        host=sample_host,
        system=SystemDetails(
            name="Ubuntu 24.04 LTS",
            kernel="6.8.0",
            architecture="x86_64",
            build="#1 SMP",
            boot_time=datetime(2026, 12, 16, 8, 0, 0, tzinfo=timezone.utc),
            uptime_seconds=3900,
            username="alice",
            timezone="UTC",
            locale="en_US",
            logged_in_users=("alice", "bob"),
        ),
        cpu=CpuInfo(
            model="Intel(R) Core(TM) i7",
            vendor="GenuineIntel",
            physical_cores=4,
            logical_cores=8,
            frequency_mhz=2600.0,
            max_frequency_mhz=3500.0,
            usage_percent=12.5,
            architecture="x86_64",
        ),
        memory=MemoryInfo(
            total_bytes=16 * 1024**3,
            available_bytes=8 * 1024**3,
            used_bytes=8 * 1024**3,
            free_bytes=4 * 1024**3,
            percent=50.0,
            swap_total_bytes=2 * 1024**3,
            swap_used_bytes=512 * 1024**2,
            swap_free_bytes=1536 * 1024**2,
            swap_percent=25.0,
        ),
        partitions=(
            Partition(
                "/dev/sda2",
                "/",
                "ext4",
                100 * 1024**3,
                40 * 1024**3,
                60 * 1024**3,
                40.0,
            ),
        ),
        disks=(
            DiskDevice("sda", "Samsung SSD 860", "S123", 500 * 1024**3, "disk"),
        ),
        graphics=(
            GraphicsAdapter("NVIDIA GTX", "NVIDIA", 4 * 1024**3, "nvidia", "580.1"),
        ),
        displays=(
            Display("eDP-1", "1920x1080", 60, True),
            Display("HDMI-1", "2560x1440", None, False),
        ),
        network=(
            NetworkAdapter(
                "eth0",
                "00:11:22:33:44:55",
                1500,
                1000,
                True,
                ("192.168.1.10",),
                ("fe80::1",),
            ),
        ),
        devices=(
            HardwareDevice(
                "PCI", "VGA controller", "10de", "139b", "nvidia", "OK", "01:00.0"
            ),
            HardwareDevice("USB", "Mouse", "046d", "c52b", "", "", "Bus 001 Device 003"),
        ),
        printers=(
            Printer(
                "HP_LaserJet",
                "HP LaserJet 1020",
                "ipp://printer",
                "idle",
                True,
                False,
            ),
            Printer("PDF", "", "", "disabled", False, True),
        ),
        drivers=(
            Driver("nvidia", "580.1", "NVIDIA", "2026-01-01", "nvidia_drm"),
        ),
        firmware=FirmwareInfo(
            "American Megatrends",
            "1.2.3",
            "04/29/2019",
            "ASUSTeK",
            "GL752VW",
            "1.0",
            "GL752VW",
            "SN123",
        ),
    )


@pytest.fixture
def empty_snapshot(sample_host):
    return SystemSnapshot(host=sample_host)


@pytest.fixture
def sample_notes():
    return (CollectionNote("Printers", "lpstat missing"),)


@pytest.fixture
def sample_result(sample_snapshot, sample_notes):
    return CollectionResult(sample_snapshot, sample_notes)
