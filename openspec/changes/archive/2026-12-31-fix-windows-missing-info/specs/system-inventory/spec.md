## MODIFIED Requirements

### Requirement: Snapshot covers the machine operating system and hardware

The application SHALL collect a point-in-time snapshot containing host name, operating
system name and version, capture time, system details (distribution or OS name, kernel,
architecture, build, boot time, uptime, current user, logged-in users, timezone, locale),
processor information (model, vendor, physical and logical cores, current and maximum
frequency, load percentage, architecture), memory and swap usage, mounted partitions,
physical disks, graphics adapters, displays, network adapters, connected devices,
printers, loaded drivers, and firmware identity.

#### Scenario: Processor and memory
- **WHEN** the host exposes processor and memory counters
- **THEN** the snapshot includes the CPU model, core counts, frequencies, load, total and
  available memory, and swap usage

#### Scenario: Storage excludes pseudo filesystems
- **WHEN** the host has squashfs snap mounts or loop devices
- **THEN** those entries do not appear in the partitions or physical disks sections

#### Scenario: Devices on buses
- **WHEN** USB and PCI devices are present
- **THEN** the snapshot includes them with bus, name, vendor/product IDs where available,
  driver, and bus detail

#### Scenario: Printers and drivers
- **WHEN** printers and loaded kernel modules or signed drivers are available
- **THEN** the snapshot lists them with name, driver/version, port/date, and default or
  shared flags

#### Scenario: Firmware identity
- **WHEN** BIOS/UEFI and baseboard data is readable
- **THEN** the snapshot includes vendor, version, date, board, product name, and serial
  number

#### Scenario: Windows probes tolerate encoding and slow CIM classes
- **WHEN** Windows PowerShell writes UTF-8 with a BOM, the system code page, or a slow
  signed-driver query takes longer than ten seconds
- **THEN** the snapshot still decodes the JSON and lists graphics adapters, displays,
  signed drivers, and firmware on Windows

#### Scenario: Windows graphics and firmware fallbacks
- **WHEN** the Windows graphics CIM query returns no adapters or the firmware CIM query
  has missing fields
- **THEN** graphics fall back to present display devices and firmware fields fall back to
  the Windows BIOS registry values
