"""Immutable domain models describing one system snapshot.

Nothing in this module touches psutil, Tkinter, subprocesses, or the filesystem.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Tuple


@dataclass(frozen=True)
class HostInfo:
    """Information about the machine that produced the snapshot."""

    hostname: str
    os_name: str
    os_version: str
    captured_at: datetime


@dataclass(frozen=True)
class SystemDetails:
    """Operating-system details beyond the snapshot header."""

    name: str = ""
    kernel: str = ""
    architecture: str = ""
    build: str = ""
    boot_time: Optional[datetime] = None
    uptime_seconds: Optional[int] = None
    username: str = ""
    timezone: str = ""
    locale: str = ""
    logged_in_users: Tuple[str, ...] = ()


@dataclass(frozen=True)
class CpuInfo:
    """Processor model, topology, frequency, and current load."""

    model: str = ""
    vendor: str = ""
    physical_cores: int = 0
    logical_cores: int = 0
    frequency_mhz: float = 0.0
    max_frequency_mhz: float = 0.0
    usage_percent: float = 0.0
    architecture: str = ""


@dataclass(frozen=True)
class MemoryInfo:
    """Physical memory and swap usage."""

    total_bytes: int = 0
    available_bytes: int = 0
    used_bytes: int = 0
    free_bytes: int = 0
    percent: float = 0.0
    swap_total_bytes: int = 0
    swap_used_bytes: int = 0
    swap_free_bytes: int = 0
    swap_percent: float = 0.0


@dataclass(frozen=True)
class Partition:
    """A mounted filesystem and its space usage."""

    device: str
    mountpoint: str
    filesystem: str = ""
    total_bytes: int = 0
    used_bytes: int = 0
    free_bytes: int = 0
    percent: float = 0.0


@dataclass(frozen=True)
class DiskDevice:
    """A physical storage device."""

    name: str
    model: str = ""
    serial: str = ""
    size_bytes: int = 0
    kind: str = ""


@dataclass(frozen=True)
class GraphicsAdapter:
    """A graphics adapter (GPU)."""

    name: str
    vendor: str = ""
    memory_bytes: int = 0
    driver: str = ""
    driver_version: str = ""


@dataclass(frozen=True)
class Display:
    """A display attached to the machine."""

    name: str
    resolution: str = ""
    refresh_hz: Optional[int] = None
    primary: bool = False


@dataclass(frozen=True)
class NetworkAdapter:
    """A network interface with its addresses."""

    name: str
    mac_address: str = ""
    mtu: int = 0
    speed_mbps: int = 0
    is_up: bool = False
    ipv4: Tuple[str, ...] = ()
    ipv6: Tuple[str, ...] = ()


@dataclass(frozen=True)
class HardwareDevice:
    """A device on a system bus (USB, PCI, PnP)."""

    bus: str
    name: str
    vendor_id: str = ""
    product_id: str = ""
    driver: str = ""
    status: str = ""
    detail: str = ""


@dataclass(frozen=True)
class Printer:
    """A configured printer."""

    name: str
    driver: str = ""
    port: str = ""
    status: str = ""
    is_default: bool = False
    is_shared: bool = False


@dataclass(frozen=True)
class Driver:
    """A loaded kernel module or signed device driver."""

    name: str
    version: str = ""
    provider: str = ""
    date: str = ""
    used_by: str = ""


@dataclass(frozen=True)
class FirmwareInfo:
    """BIOS/UEFI, baseboard, and system identity."""

    bios_vendor: str = ""
    bios_version: str = ""
    bios_date: str = ""
    board_vendor: str = ""
    board_name: str = ""
    board_version: str = ""
    product_name: str = ""
    serial: str = ""


@dataclass(frozen=True)
class SystemSnapshot:
    """A point-in-time picture of the machine's operating system and hardware."""

    host: HostInfo
    system: SystemDetails = field(default_factory=SystemDetails)
    cpu: CpuInfo = field(default_factory=CpuInfo)
    memory: MemoryInfo = field(default_factory=MemoryInfo)
    partitions: Tuple[Partition, ...] = ()
    disks: Tuple[DiskDevice, ...] = ()
    graphics: Tuple[GraphicsAdapter, ...] = ()
    displays: Tuple[Display, ...] = ()
    network: Tuple[NetworkAdapter, ...] = ()
    devices: Tuple[HardwareDevice, ...] = ()
    printers: Tuple[Printer, ...] = ()
    drivers: Tuple[Driver, ...] = ()
    firmware: FirmwareInfo = field(default_factory=FirmwareInfo)


@dataclass(frozen=True)
class CollectionNote:
    """A section that could not be fully collected and why."""

    section: str
    message: str


@dataclass(frozen=True)
class CollectionResult:
    """A snapshot plus notes about partially failed sections."""

    snapshot: SystemSnapshot
    notes: Tuple[CollectionNote, ...] = ()
