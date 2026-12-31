"""Collect a system snapshot from the host using psutil and OS adapters."""

from __future__ import annotations

import getpass
import locale
import os
import platform
import shutil
import socket
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, List, Optional, Tuple

import psutil

from ..domain.models import (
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
from .command_runner import CommandError, CommandRunner, SubprocessRunner
from .windows_native import WindowsNativeProbe
from .parsers import (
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

def _is_windows(platform_name: str) -> bool:
    """Return True for both ``platform.system()`` and ``sys.platform`` values."""
    return platform_name.lower().startswith("win")


def _resolve_powershell() -> str:
    """Find a PowerShell executable, preferring PATH and known Windows paths."""
    if shutil.which("powershell"):
        return "powershell"
    if os.name == "nt":
        windows_root = os.environ.get("SystemRoot") or r"C:\Windows"
        for relative in (
            os.path.join("System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
            os.path.join("Sysnative", "WindowsPowerShell", "v1.0", "powershell.exe"),
        ):
            candidate = os.path.join(windows_root, relative)
            if os.path.exists(candidate):
                return candidate
    if shutil.which("pwsh"):
        return "pwsh"
    return "powershell"


POWERSHELL_ARGS = (
    _resolve_powershell(),
    "-NoProfile",
    "-NonInteractive",
    "-Command",
)
POWERSHELL_PREAMBLE = (
    "$ProgressPreference='SilentlyContinue'; "
    "try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8; "
    "$OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}; "
)
COMMAND_TIMEOUT_SECONDS = 30.0

WINDOWS_CPU_SCRIPT = POWERSHELL_PREAMBLE + (
    "Get-CimInstance -ClassName Win32_Processor -Property Name,Manufacturer "
    "| Select-Object Name,Manufacturer | ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_DISKS_SCRIPT = POWERSHELL_PREAMBLE + (
    "Get-Disk | Select-Object Number,FriendlyName,SerialNumber,Size,MediaType "
    "| ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_GRAPHICS_SCRIPT = POWERSHELL_PREAMBLE + (
    "$gpus = @(Get-CimInstance -ClassName Win32_VideoController -Property "
    "Name,AdapterCompatibility,AdapterRAM,DriverVersion,"
    "CurrentHorizontalResolution,CurrentVerticalResolution,CurrentRefreshRate); "
    "if (-not $gpus) { $gpus = @(Get-PnpDevice -Class Display -PresentOnly "
    "| ForEach-Object { [pscustomobject]@{ Name = $_.FriendlyName } }); }; "
    "$gpus | ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_DEVICES_SCRIPT = POWERSHELL_PREAMBLE + (
    "Get-PnpDevice -PresentOnly | Select-Object Class,FriendlyName,InstanceId,Status "
    "| ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_PRINTERS_SCRIPT = POWERSHELL_PREAMBLE + (
    "Get-CimInstance -ClassName Win32_Printer -Property Name,DriverName,PortName,"
    "PrinterStatus,Shared,Default | Select-Object Name,DriverName,PortName,"
    "PrinterStatus,Shared,Default | ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_DRIVERS_SCRIPT = POWERSHELL_PREAMBLE + (
    "@(Get-CimInstance -ClassName Win32_PnPSignedDriver -Property DeviceName,"
    "DriverVersion,DriverProviderName,DriverDate "
    "| Where-Object { $_.DeviceName }) | ConvertTo-Json -Depth 3 -Compress"
)
WINDOWS_FIRMWARE_SCRIPT = POWERSHELL_PREAMBLE + (
    "$b = Get-CimInstance -ClassName Win32_BIOS -Property Manufacturer,"
    "SMBIOSBIOSVersion,ReleaseDate,SerialNumber | Select-Object -First 1; "
    "$m = Get-CimInstance -ClassName Win32_BaseBoard -Property Manufacturer,Product,"
    "Version,SerialNumber | Select-Object -First 1; "
    "$s = Get-CimInstance -ClassName Win32_ComputerSystem -Property Model "
    "| Select-Object -First 1; "
    "$r = Get-ItemProperty -Path 'HKLM:\\HARDWARE\\DESCRIPTION\\System\\BIOS' "
    "-ErrorAction SilentlyContinue; "
    "[pscustomobject]@{ Bios = $b; Board = $m; System = $s; "
    "Registry = [pscustomobject]@{ BIOSVendor = $r.BIOSVendor; "
    "BIOSVersion = $r.BIOSVersion; BIOSReleaseDate = $r.BIOSReleaseDate; "
    "BaseBoardManufacturer = $r.BaseBoardManufacturer; "
    "BaseBoardProduct = $r.BaseBoardProduct; BaseBoardVersion = $r.BaseBoardVersion; "
    "SystemProductName = $r.SystemProductName } } "
    "| ConvertTo-Json -Depth 5 -Compress"
)


def _host_info() -> HostInfo:
    return HostInfo(
        hostname=platform.node(),
        os_name=platform.system(),
        os_version=platform.release(),
        captured_at=datetime.now().astimezone(),
    )


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        return ""


def _current_locale() -> str:
    try:
        return locale.getlocale()[0] or ""
    except (ValueError, TypeError):
        return ""


def _safe_users(psutil_module: Any) -> Tuple[str, ...]:
    try:
        users = psutil_module.users()
    except Exception:
        return ()
    return tuple(dict.fromkeys(user.name for user in users if user.name))


def _current_username() -> str:
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return ""


def _best_effort(action: Callable[[], Any], default: Any) -> Any:
    try:
        return action()
    except Exception:
        return default


def _os_name(
    platform_name: str,
    runner: CommandRunner,
    os_release: Path,
    platform_module: Any,
) -> str:
    if _is_windows(platform_name):
        release, _version, _csd, _ptype = platform_module.win32_ver()
        edition = platform_module.win32_edition()
        return " ".join(part for part in ("Windows", edition, release) if part)
    if platform_name == "darwin":
        try:
            name = parse_sw_vers(runner.run(["sw_vers"]))
        except CommandError:
            name = ""
        if name:
            return name
        return f"macOS {platform_module.release()}".strip()
    if os_release.exists():
        name = parse_os_release(
            os_release.read_text(encoding="utf-8", errors="replace")
        )
        if name:
            return name
    return f"{platform_module.system()} {platform_module.release()}".strip()


def _cpu_identity(
    platform_name: str,
    runner: CommandRunner,
    proc_root: Path,
    platform_module: Any,
    native: Optional[WindowsNativeProbe] = None,
) -> Tuple[str, str]:
    if _is_windows(platform_name):
        try:
            output = runner.run(
                [*POWERSHELL_ARGS, WINDOWS_CPU_SCRIPT],
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            model, vendor = parse_windows_cpu(output)
        except CommandError:
            model, vendor = "", ""
        if not model and native is not None:
            model, vendor = native.read_cpu_identity()
        if model:
            return model, vendor
        return platform_module.processor(), ""
    if platform_name == "darwin":
        try:
            model = runner.run(
                ["sysctl", "-n", "machdep.cpu.brand_string"]
            ).strip()
        except CommandError:
            model = ""
        if model:
            return model, ""
        return platform_module.processor(), ""
    cpuinfo = proc_root / "cpuinfo"
    if cpuinfo.exists():
        model, vendor = parse_proc_cpuinfo(
            cpuinfo.read_text(encoding="utf-8", errors="replace")
        )
        if model:
            return model, vendor
    return platform_module.processor(), ""


def _safe_section(
    name: str,
    action: Callable[[], Any],
    default: Any,
    notes: List[CollectionNote],
) -> Any:
    try:
        return action()
    except Exception as exc:
        notes.append(
            CollectionNote(section=name, message=str(exc) or exc.__class__.__name__)
        )
        return default


class SystemInfoCollector:
    """Default collector combining psutil, platform data, and OS adapters."""

    def __init__(
        self,
        runner: Optional[CommandRunner] = None,
        platform_name: Optional[str] = None,
        proc_root: Path = Path("/proc"),
        os_release: Path = Path("/etc/os-release"),
        dmi_root: Path = Path("/sys/class/dmi/id"),
        module_root: Path = Path("/sys/module"),
        psutil_module: Optional[Any] = None,
        platform_module: Optional[Any] = None,
        host_provider: Optional[Callable[[], HostInfo]] = None,
        native_probe: Optional[WindowsNativeProbe] = None,
    ) -> None:
        self._runner = runner if runner is not None else SubprocessRunner()
        self._platform = platform.system() if platform_name is None else platform_name
        self._proc_root = Path(proc_root)
        self._os_release = Path(os_release)
        self._dmi_root = Path(dmi_root)
        self._module_root = Path(module_root)
        self._psutil = psutil if psutil_module is None else psutil_module
        self._platform_module = platform if platform_module is None else platform_module
        self._host_provider = _host_info if host_provider is None else host_provider
        self._native_probe = native_probe

    def _windows_native(self) -> WindowsNativeProbe:
        if self._native_probe is None:
            self._native_probe = WindowsNativeProbe.load()
        return self._native_probe

    # --- Sections ---

    def _collect_system(self) -> SystemDetails:
        psutil_module = self._psutil
        platform_module = self._platform_module
        boot_timestamp = float(psutil_module.boot_time())
        boot_time = datetime.fromtimestamp(boot_timestamp).astimezone()
        users = _safe_users(psutil_module)
        return SystemDetails(
            name=_os_name(
                self._platform, self._runner, self._os_release, platform_module
            ),
            kernel=platform_module.release(),
            architecture=platform_module.machine(),
            build=platform_module.version(),
            boot_time=boot_time,
            uptime_seconds=max(0, int(time.time() - boot_timestamp)),
            username=users[0] if users else _current_username(),
            timezone=time.tzname[0],
            locale=_current_locale(),
            logged_in_users=users,
        )

    def _collect_cpu(self) -> CpuInfo:
        psutil_module = self._psutil
        model, vendor = _cpu_identity(
            self._platform,
            self._runner,
            self._proc_root,
            self._platform_module,
            (
                self._windows_native()
                if _is_windows(self._platform)
                else None
            ),
        )
        logical = psutil_module.cpu_count(logical=True) or 0
        physical = psutil_module.cpu_count(logical=False) or 0
        freq = psutil_module.cpu_freq()
        if freq is not None:
            current = float(getattr(freq, "current", 0) or 0)
            maximum = float(getattr(freq, "max", 0) or 0)
        else:
            current = 0.0
            maximum = 0.0
        usage = float(psutil_module.cpu_percent(interval=0.1) or 0.0)
        return CpuInfo(
            model=model,
            vendor=vendor,
            physical_cores=int(physical),
            logical_cores=int(logical),
            frequency_mhz=current,
            max_frequency_mhz=maximum,
            usage_percent=usage,
            architecture=self._platform_module.machine(),
        )

    def _collect_memory(self) -> MemoryInfo:
        virtual = self._psutil.virtual_memory()
        swap = self._psutil.swap_memory()
        return MemoryInfo(
            total_bytes=int(virtual.total),
            available_bytes=int(virtual.available),
            used_bytes=int(virtual.used),
            free_bytes=int(virtual.free),
            percent=float(virtual.percent),
            swap_total_bytes=int(swap.total),
            swap_used_bytes=int(swap.used),
            swap_free_bytes=int(swap.free),
            swap_percent=float(swap.percent),
        )

    def _collect_partitions(self) -> Tuple[Partition, ...]:
        psutil_module = self._psutil
        partitions: List[Partition] = []
        for part in psutil_module.disk_partitions(all=False):
            if part.fstype == "squashfs" or part.device.startswith("/dev/loop"):
                continue
            try:
                usage = psutil_module.disk_usage(part.mountpoint)
            except Exception:
                continue
            partitions.append(
                Partition(
                    device=part.device,
                    mountpoint=part.mountpoint,
                    filesystem=getattr(part, "fstype", "") or "",
                    total_bytes=int(usage.total),
                    used_bytes=int(usage.used),
                    free_bytes=int(usage.free),
                    percent=float(usage.percent),
                )
            )
        partitions.sort(key=lambda item: item.mountpoint)
        return tuple(partitions)

    def _collect_disks(self) -> Tuple[DiskDevice, ...]:
        if _is_windows(self._platform):
            output = self._runner.run(
                [*POWERSHELL_ARGS, WINDOWS_DISKS_SCRIPT],
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            return parse_windows_disks(output)
        if self._platform == "darwin":
            return ()
        output = self._runner.run(
            ["lsblk", "-J", "-b", "-d", "-o", "NAME,MODEL,SERIAL,SIZE,TYPE"]
        )
        return parse_lsblk_disks(output)

    def _collect_graphics(
        self,
    ) -> Tuple[Tuple[GraphicsAdapter, ...], Tuple[Display, ...]]:
        if _is_windows(self._platform):
            try:
                output = self._runner.run(
                    [*POWERSHELL_ARGS, WINDOWS_GRAPHICS_SCRIPT],
                    timeout=COMMAND_TIMEOUT_SECONDS,
                )
                adapters, displays = parse_windows_graphics(output)
            except CommandError:
                adapters, displays = self._windows_native().read_graphics()
                if not adapters and not displays:
                    raise
                return adapters, displays
            if not adapters:
                return self._windows_native().read_graphics()
            return adapters, displays
        if self._platform == "darwin":
            output = self._runner.run(
                ["system_profiler", "SPDisplaysDataType", "-json"]
            )
            return parse_macos_displays(output)
        graphics_output = self._runner.run(["lspci", "-nnk"])
        adapters = parse_pci_graphics(graphics_output)
        displays = _best_effort(
            lambda: parse_xrandr_monitors(
                self._runner.run(["xrandr", "--listmonitors"])
            ),
            (),
        )
        return adapters, displays

    def _collect_network(self) -> Tuple[NetworkAdapter, ...]:
        psutil_module = self._psutil
        addrs_map = psutil_module.net_if_addrs()
        stats_map = psutil_module.net_if_stats()
        adapters: List[NetworkAdapter] = []
        for name in sorted(set(addrs_map) | set(stats_map)):
            stats = stats_map.get(name)
            mac_address = ""
            ipv4: List[str] = []
            ipv6: List[str] = []
            for raw in addrs_map.get(name, ()):
                if raw.family == socket.AF_INET:
                    ipv4.append(raw.address)
                elif raw.family == socket.AF_INET6:
                    ipv6.append(raw.address)
                else:
                    candidate = normalize_mac(getattr(raw, "address", ""))
                    if candidate and not mac_address:
                        mac_address = candidate
            if stats is not None:
                mtu = int(getattr(stats, "mtu", 0) or 0)
                speed = int(getattr(stats, "speed", 0) or 0)
                is_up = bool(getattr(stats, "isup", False))
            else:
                mtu = 0
                speed = 0
                is_up = False
            adapters.append(
                NetworkAdapter(
                    name=name,
                    mac_address=mac_address,
                    mtu=mtu,
                    speed_mbps=speed,
                    is_up=is_up,
                    ipv4=tuple(ipv4),
                    ipv6=tuple(ipv6),
                )
            )
        return tuple(adapters)

    def _collect_devices(self) -> Tuple[HardwareDevice, ...]:
        if _is_windows(self._platform):
            output = self._runner.run(
                [*POWERSHELL_ARGS, WINDOWS_DEVICES_SCRIPT],
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            return parse_windows_devices(output)
        if self._platform == "darwin":
            usb = parse_macos_usb(
                self._runner.run(["system_profiler", "SPUSBDataType", "-json"])
            )
            pci = parse_macos_pci(
                self._runner.run(["system_profiler", "SPPCIDataType", "-json"])
            )
            return usb + pci
        devices: List[HardwareDevice] = []
        try:
            devices.extend(parse_lsusb(self._runner.run(["lsusb"])))
        except CommandError:
            pass
        devices.extend(parse_pci_devices(self._runner.run(["lspci", "-nnk"])))
        return tuple(devices)

    def _collect_printers(self) -> Tuple[Printer, ...]:
        if _is_windows(self._platform):
            try:
                output = self._runner.run(
                    [*POWERSHELL_ARGS, WINDOWS_PRINTERS_SCRIPT],
                    timeout=COMMAND_TIMEOUT_SECONDS,
                )
                printers = parse_windows_printers(output)
            except CommandError:
                printers = self._windows_native().read_printers()
                if not printers:
                    raise
                return printers
            if not printers:
                return self._windows_native().read_printers()
            return printers
        try:
            printers_text = self._runner.run(["lpstat", "-lp"])
        except CommandError:
            return ()
        devices_text = _best_effort(
            lambda: self._runner.run(["lpstat", "-v"]), ""
        )
        default_text = _best_effort(
            lambda: self._runner.run(["lpstat", "-d"]), ""
        )
        return parse_lpstat(printers_text, devices_text, default_text)

    def _collect_drivers(self) -> Tuple[Driver, ...]:
        if _is_windows(self._platform):
            output = self._runner.run(
                [*POWERSHELL_ARGS, WINDOWS_DRIVERS_SCRIPT],
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            return parse_windows_drivers(output)
        if self._platform == "darwin":
            output = self._runner.run(["kmutil", "showloaded", "--list-only"])
            return parse_macos_drivers(output)
        output = self._runner.run(["lsmod"])
        module_root = self._module_root

        def version_for(name: str) -> str:
            return _read_text(module_root / name / "version")

        return parse_lsmod(output, version_for=version_for)

    def _collect_firmware(self) -> FirmwareInfo:
        if _is_windows(self._platform):
            try:
                output = self._runner.run(
                    [*POWERSHELL_ARGS, WINDOWS_FIRMWARE_SCRIPT],
                    timeout=COMMAND_TIMEOUT_SECONDS,
                )
                firmware = parse_windows_firmware(output)
            except CommandError:
                firmware = self._windows_native().read_firmware()
                if firmware == FirmwareInfo():
                    raise
                return firmware
            if firmware == FirmwareInfo():
                return self._windows_native().read_firmware()
            return firmware
        if self._platform == "darwin":
            output = self._runner.run(
                ["system_profiler", "SPHardwareDataType", "-json"]
            )
            return parse_macos_hardware(output)
        dmi = self._dmi_root
        return FirmwareInfo(
            bios_vendor=_read_text(dmi / "bios_vendor"),
            bios_version=_read_text(dmi / "bios_version"),
            bios_date=_read_text(dmi / "bios_date"),
            board_vendor=_read_text(dmi / "board_vendor"),
            board_name=_read_text(dmi / "board_name"),
            board_version=_read_text(dmi / "board_version"),
            product_name=_read_text(dmi / "product_name"),
            serial=_read_text(dmi / "product_serial"),
        )

    # --- Orchestration ---

    def collect(self) -> CollectionResult:
        """Collect every section, recording notes for failed sections."""
        notes: List[CollectionNote] = []
        host = self._host_provider()
        system = _safe_section("System", self._collect_system, SystemDetails(), notes)
        cpu = _safe_section("CPU", self._collect_cpu, CpuInfo(), notes)
        memory = _safe_section("Memory", self._collect_memory, MemoryInfo(), notes)
        partitions = _safe_section("Partitions", self._collect_partitions, (), notes)
        disks = _safe_section("Disks", self._collect_disks, (), notes)
        graphics, displays = _safe_section(
            "Graphics", self._collect_graphics, ((), ()), notes
        )
        network = _safe_section("Network", self._collect_network, (), notes)
        devices = _safe_section("Devices", self._collect_devices, (), notes)
        printers = _safe_section("Printers", self._collect_printers, (), notes)
        drivers = _safe_section("Drivers", self._collect_drivers, (), notes)
        firmware = _safe_section(
            "Firmware", self._collect_firmware, FirmwareInfo(), notes
        )
        snapshot = SystemSnapshot(
            host=host,
            system=system,
            cpu=cpu,
            memory=memory,
            partitions=partitions,
            disks=disks,
            graphics=graphics,
            displays=displays,
            network=network,
            devices=devices,
            printers=printers,
            drivers=drivers,
            firmware=firmware,
        )
        return CollectionResult(snapshot=snapshot, notes=tuple(notes))
