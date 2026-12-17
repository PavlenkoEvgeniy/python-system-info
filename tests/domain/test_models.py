from dataclasses import FrozenInstanceError

import pytest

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
    MemoryInfo,
    NetworkAdapter,
    Partition,
    Printer,
    SystemDetails,
    SystemSnapshot,
)


def test_snapshot_defaults_are_empty(sample_host):
    snapshot = SystemSnapshot(host=sample_host)
    assert snapshot.system == SystemDetails()
    assert snapshot.cpu == CpuInfo()
    assert snapshot.memory == MemoryInfo()
    assert snapshot.partitions == ()
    assert snapshot.disks == ()
    assert snapshot.graphics == ()
    assert snapshot.displays == ()
    assert snapshot.network == ()
    assert snapshot.devices == ()
    assert snapshot.printers == ()
    assert snapshot.drivers == ()
    assert snapshot.firmware == FirmwareInfo()


def test_collection_result_defaults_to_no_notes(sample_host):
    snapshot = SystemSnapshot(host=sample_host)
    result = CollectionResult(snapshot)
    assert result.snapshot is snapshot
    assert result.notes == ()
    note = CollectionNote("CPU", "failed")
    assert (note.section, note.message) == ("CPU", "failed")


def test_value_objects_are_immutable():
    disk = DiskDevice("sda")
    with pytest.raises(FrozenInstanceError):
        disk.name = "sdb"  # type: ignore[misc]


def test_optional_value_objects_hold_fields():
    details = SystemDetails(kernel="6.8.0", logged_in_users=("alice",))
    partition = Partition("/dev/sda1", "/", "ext4", 10, 4, 6, 40.0)
    display = Display("HDMI-1", "1920x1080", 60, False)
    adapter = GraphicsAdapter("GPU", "Vendor", 1024, "driver", "1.0")
    device = HardwareDevice("USB", "Mouse", "046d", "c52b")
    printer = Printer("Printer", "Driver", "port", "idle", True, True)
    driver = Driver("module", "1.0", "provider", "date", "user")
    network = NetworkAdapter("eth0", "00:00:00:00:00:00", 1500, 1000, True, ("1.2.3.4",), ())
    firmware = FirmwareInfo(bios_vendor="Vendor", serial="SN")
    assert details.kernel == "6.8.0"
    assert partition.mountpoint == "/"
    assert display.refresh_hz == 60
    assert adapter.memory_bytes == 1024
    assert device.product_id == "c52b"
    assert printer.is_shared
    assert driver.used_by == "user"
    assert network.ipv4 == ("1.2.3.4",)
    assert firmware.serial == "SN"
