from datetime import datetime, timezone

from system_info.application.report import (
    format_bytes,
    format_uptime,
    render_txt_report,
    suggest_report_filename,
)
from system_info.domain.models import (
    CpuInfo,
    Display,
    Driver,
    FirmwareInfo,
    GraphicsAdapter,
    HardwareDevice,
    HostInfo,
    NetworkAdapter,
    Partition,
    Printer,
    SystemDetails,
    SystemSnapshot,
)


def test_report_contains_header_and_all_sections(sample_snapshot, sample_notes):
    text = render_txt_report(sample_snapshot, sample_notes, app_version="9.9.9")
    assert text.startswith("System Info 9.9.9 - System Report\n")
    assert "Generated: 2026-12-16 09:05:07+00:00" in text
    assert "Host: test-host" in text
    assert "OS: Linux 6.8.0" in text
    for title in (
        "SYSTEM",
        "CPU",
        "MEMORY",
        "PARTITIONS",
        "DISKS",
        "GRAPHICS",
        "DISPLAYS",
        "NETWORK",
        "DEVICES",
        "PRINTERS",
        "DRIVERS",
        "FIRMWARE",
        "NOTES",
    ):
        assert f"\n{title}\n" in text
    assert "Ubuntu 24.04 LTS" in text
    assert "Intel(R) Core(TM) i7" in text
    assert "16.0 GB" in text
    assert "/dev/sda2" in text
    assert "Samsung SSD 860" in text
    assert "NVIDIA GTX" in text
    assert "1920x1080" in text
    assert "00:11:22:33:44:55" in text
    assert "VGA controller" in text
    assert "HP_LaserJet" in text
    assert "nvidia_drm" in text
    assert "American Megatrends" in text
    assert "- [Printers] lpstat missing" in text
    assert text.endswith("\n")


def test_report_empty_snapshot_marks_sections_none(empty_snapshot):
    text = render_txt_report(empty_snapshot, (), app_version="1.0.0")
    for section in ("PARTITIONS", "DISKS", "GRAPHICS", "DISPLAYS", "NETWORK", "DEVICES", "PRINTERS", "DRIVERS"):
        marker = f"\n{section}\n" + "=" * 80 + "\n(none)\n"
        assert marker in text
    assert "\nNOTES\n" + "=" * 80 + "\n(none)\n" in text
    assert "Uptime" in text
    assert "Swap total" in text


def test_report_optional_values_render_dashes():
    host = HostInfo("h", "Linux", "", datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc))
    snapshot = SystemSnapshot(
        host=host,
        system=SystemDetails(),
        cpu=CpuInfo(),
        partitions=(Partition("/dev/sda1", "/", filesystem="", percent=0.0),),
        graphics=(GraphicsAdapter("GPU", vendor="", memory_bytes=0),),
        displays=(Display("D", resolution="", refresh_hz=None, primary=False),),
        network=(NetworkAdapter("lo", is_up=False),),
        devices=(HardwareDevice("USB", "Device"),),
        printers=(Printer("P"),),
        drivers=(Driver("mod"),),
        firmware=FirmwareInfo(),
    )
    text = render_txt_report(snapshot, ())
    assert "Boot time" in text and "Uptime" in text
    assert "0 B" in text
    assert "1920" not in text
    assert "down" in text
    assert "-" in text
    # Header without OS version must not leave a trailing space.
    assert "\nOS: Linux\n" in text


def test_format_bytes_units():
    assert format_bytes(-5) == "0 B"
    assert format_bytes(0) == "0 B"
    assert format_bytes(500) == "500 B"
    assert format_bytes(1024) == "1.0 KB"
    assert format_bytes(1536) == "1.5 KB"
    assert format_bytes(1024**2) == "1.0 MB"
    assert format_bytes(1024**3) == "1.0 GB"
    assert format_bytes(1024**4) == "1.0 TB"
    assert format_bytes(1024**5) == "1.0 PB"
    assert format_bytes(1024**6) == "1024.0 PB"


def test_format_uptime_variants():
    assert format_uptime(None) == "-"
    assert format_uptime(-10) == "0s"
    assert format_uptime(0) == "0s"
    assert format_uptime(45) == "45s"
    assert format_uptime(90) == "1m"
    assert format_uptime(3900) == "1h 5m"
    assert format_uptime(90061) == "1d 1h 1m"


def test_suggest_report_filename_sanitizes_host():
    moment = datetime(2026, 12, 16, 9, 5, 7, tzinfo=timezone.utc)
    assert suggest_report_filename("my-pc", moment) == "system-info-my-pc-20261216-090507.txt"
    assert (
        suggest_report_filename("  bad host/name!  ", moment)
        == "system-info-bad-host-name-20261216-090507.txt"
    )
    assert suggest_report_filename("   ", moment) == "system-info-host-20261216-090507.txt"
