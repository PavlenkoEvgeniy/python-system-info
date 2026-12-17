# report-export Specification

## Purpose

Defines saving the collected snapshot as a plain-text report.

## Requirements

### Requirement: Export writes the complete snapshot as UTF-8 text

File → Save as TXT SHALL open a save dialog and write one UTF-8 `.txt` file containing a
header (application version, capture time, host, OS) followed by every section: System,
CPU, Memory, Partitions, Disks, Graphics, Displays, Network, Devices, Printers, Drivers,
Firmware, and Notes. Empty sections SHALL be marked `(none)`. Lines SHALL end with `\n`.

#### Scenario: Export with all sections
- **WHEN** the user saves a snapshot with processors, memory, devices, and printers
- **THEN** the file contains the header and every section with its rows

#### Scenario: Export with empty section
- **WHEN** the snapshot has no printers
- **THEN** the Printers section states `(none)`

#### Scenario: Collection notes are included
- **WHEN** the snapshot has a collection note
- **THEN** the Notes section lists the section name and message

### Requirement: Suggested report filename is timestamped

The save dialog SHALL suggest `system-info-<host>-<YYYYMMDD-HHMMSS>.txt`, where unsafe
characters in the host name are replaced by `-`.

#### Scenario: Default filename
- **WHEN** the snapshot host is `my-pc` captured at 2026-12-16 09:05:07
- **THEN** the suggested name is `system-info-my-pc-20261216-090507.txt`

### Requirement: Export failures are reported

When writing the file fails, the application SHALL show an error dialog and SHALL NOT
crash or discard the current snapshot.

#### Scenario: Unwritable destination
- **WHEN** the filesystem returns an error during save
- **THEN** an error dialog is shown and the snapshot remains displayed
