# 0002 — psutil plus best-effort OS adapters for collection

## Status

Accepted — 2026-12-16

## Context

The application must collect OS details, CPU, memory, storage, graphics, displays,
network adapters, devices, printers, drivers, and firmware on Linux, Windows, and macOS.
Not all of this is available from one portable library. Collection must stay read-only,
must not request elevation, and must not fail as a whole when one piece is unavailable.

## Decision

Use `psutil` as the single third-party runtime dependency for boot time, users, CPU
topology/frequency/load, virtual and swap memory, disk partitions and usage, and network
interfaces, addresses, and stats. Implement the remaining sections as small pure parsers
over platform data:

- Linux: `/etc/os-release`, `/proc/cpuinfo`, `/sys/class/dmi/id/*`,
  `/sys/module/*/version`, `lsblk -J -b -d` (pseudo loop/ram devices filtered),
  `lspci -nnk` for graphics and PCI devices, `xrandr --listmonitors` for displays,
  `lsusb`, `lpstat -lp -v -d`, and `lsmod`.
- macOS: `sw_vers`, `sysctl -n machdep.cpu.brand_string`,
  `system_profiler SPDisplaysDataType/SPUSBDataType/SPPCIDataType/SPHardwareDataType
  -json`, `kmutil showloaded --list-only`, and `lpstat`. Physical disk devices are not
  collected on macOS and produce no note.
- Windows: PowerShell `Get-CimInstance Win32_Processor`, `Get-Disk`,
  `Win32_VideoController`, `Get-PnpDevice`, `Win32_Printer`, `Win32_PnPSignedDriver`,
  and BIOS/BaseBoard/ComputerSystem as JSON.

Primary sections (disks, graphics, devices, drivers, firmware, system, CPU, memory,
network, partitions) are wrapped so an exception becomes a `CollectionNote` and an empty
section. Supplementary probes (`lsusb`, `xrandr`, `lpstat` when no print system is
installed, DMI file reads) are best effort and never produce an error note. Command
execution is isolated in `SubprocessRunner` with timeouts and UTF-8 decoding with
replacement.

## Consequences

- The runtime stays light: no Pillow, no extra hardware library; Tk 8.6 loads the PNG
  icon natively.
- Parsers are testable with text fixtures; platform branches are covered by injecting
  the platform name, platform module, and a fake command runner.
- Locale-dependent command output is handled by preferring JSON-producing commands
  (PowerShell, `system_profiler`, `lsblk`) and best-effort text parsers elsewhere; if a
  label is unexpected, the affected rows are simply absent.
- Unprivileged runs may show fewer fields (for example DMI serial numbers or device
  drivers); the UI shows dashes or notes instead of escalating privileges.

## Alternatives considered

- **Platform-specific native libraries (WMI, IOKit, sysfs in C)** — more code and
  bindings than the read-only inventory needs.
- **Depending on `platform`, `cpuinfo`, `GPUtil`, or `pynvml`** — each adds a runtime
  dependency and still misses devices, printers, and drivers; rejected to keep one
  dependency.
- **Requiring root for complete DMI/device data** — conflicts with the unprivileged,
  read-only product promise.
