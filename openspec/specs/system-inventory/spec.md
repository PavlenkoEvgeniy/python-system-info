# system-inventory Specification

## Purpose

Defines what operating-system and hardware state the application collects, how partial
failures are surfaced, and how the snapshot is presented in the window.

## Requirements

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

#### Scenario: Windows host reported as Windows
- **WHEN** `platform.system()` returns `"Windows"` rather than `"win32"`
- **THEN** every Windows collector branch runs: OS name, CPU identity, Disks, Graphics,
  Devices, Printers, Drivers, and Firmware use their Windows probes and never invoke
  Linux commands such as `lsblk`, `lspci`, or `lsmod`

#### Scenario: Windows collection without PowerShell
- **WHEN** PowerShell is blocked, removed, or fails to start with `0xc0000142`
- **THEN** collection never launches `powershell.exe` and still fills CPU, Disks,
  Graphics/Displays, Devices, Printers, Drivers, and Firmware from Windows-native
  registry/Win32 reads, SMBIOS, `cfgmgmgr32`, `GetSystemFirmwareTable`, and
  `driverquery`

#### Scenario: Windows firmware serial from SMBIOS
- **WHEN** the SMBIOS firmware table is readable
- **THEN** firmware identity includes BIOS vendor/version/date, board identity, product
  name, and system serial number, with registry values used when SMBIOS fields are
  missing

#### Scenario: Windows physical disks via DeviceIoControl
- **WHEN** physical drives are accessible as `\\.\PhysicalDriveN`
- **THEN** Disks lists model, serial, size, and SSD/HDD/removable kind without PowerShell

#### Scenario: Windows devices via cfgmgmgr32 and Enum
- **WHEN** present PnP devices are listed by `CM_Get_Device_ID_ListW`
- **THEN** Devices lists bus, name, driver service, vendor/product IDs parsed from the
  instance ID, status `OK`, and the instance ID detail

#### Scenario: Windows drivers via driverquery
- **WHEN** `driverquery /fo csv` returns rows
- **THEN** Drivers lists each driver display name with its link date, without PowerShell

#### Scenario: CPU usage on first collection
- **WHEN** the first snapshot is collected
- **THEN** CPU usage is measured from a short sampling interval instead of reporting a
  placeholder zero

#### Scenario: Summary and network labels are readable
- **WHEN** the window renders Summary, System, CPU, Memory, Firmware, or Network
- **THEN** field labels such as "Operating system" and interface names fit without being
  clipped by their column width

### Requirement: Collection degrades gracefully

A failure in one section SHALL NOT abort the snapshot. The application SHALL record a
collection note naming the section and the reason, and SHALL leave that section empty.
Supplementary best-effort probes (USB listing, display listing, printer listing when
no print system is installed, physical disks on macOS) SHALL NOT produce error notes.

#### Scenario: Missing OS tool
- **WHEN** `lsblk` or `lspci` is unavailable
- **THEN** the snapshot still contains the other sections, and a note names the Disks,
  Graphics, or Devices section and the reason

#### Scenario: No printers configured
- **WHEN** `lpstat` reports no destinations or is not installed
- **THEN** printers are empty and no note is recorded

#### Scenario: Unreadable DMI data
- **WHEN** a firmware file is missing or unreadable
- **THEN** the Firmware section shows dashes for the missing fields and collection
  succeeds

#### Scenario: Windows probe failure
- **WHEN** a Windows native probe raises or `driverquery` is unavailable
- **THEN** the section stays empty and a collection note names the section and the
  failure reason, and other sections still collect

### Requirement: Refresh runs off the UI thread

The window SHALL show a snapshot after startup and SHALL offer a Refresh action (button
or F5) that collects a fresh snapshot in a background thread. Results SHALL reach the UI
through a queue polled on the main thread; worker threads SHALL NOT touch Tk widgets.

#### Scenario: Manual refresh
- **WHEN** the user activates Refresh
- **THEN** collection starts in the background and the UI remains responsive until the
  new snapshot replaces the displayed data

### Requirement: Snapshot is presented in tabs

The main window SHALL present tabs for Summary, System, CPU, Memory, Storage
(partitions and physical disks), Graphics (adapters and displays), Network, Devices,
Printers, Drivers, and Firmware. Tables SHALL be sortable by clicking a column heading,
and the status bar SHALL show collection state and counts.

#### Scenario: Summary lists host and notes
- **WHEN** a snapshot with collection notes is rendered
- **THEN** the Summary tab shows host/OS/capture time, counts, and each note

#### Scenario: Sorting a table
- **WHEN** the user clicks a column heading
- **THEN** rows are ordered by that column, toggling direction on repeated clicks

### Requirement: Collection is read-only and unprivileged

The application SHALL NOT change system configuration, SHALL NOT request elevation, and
SHALL NOT make outbound network requests during snapshot collection.

#### Scenario: Normal launch
- **WHEN** the application collects a snapshot
- **THEN** it reads local OS data only and leaves configuration unchanged
