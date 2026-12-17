# Glossary

- **System snapshot** — a point-in-time, read-only record of one machine's operating
  system and hardware: system details, processor, memory, storage, graphics, network
  adapters, devices, printers, drivers, and firmware. A snapshot is an immutable value.
- **Section** — one named part of a snapshot (for example CPU, Memory, Printers). A
  section is collected independently of the others.
- **Collection note** — a record that a section could not be fully collected, naming the
  section and the reason. It sits beside the snapshot and never replaces it.
- **Host** — the machine that produced a snapshot: host name, OS family and version, and
  capture time.
- **Partition** — a mounted filesystem with its device, mount point, filesystem type,
  and space usage. Distinct from a **physical disk**, a whole storage device with model,
  serial, and size.
- **Graphics adapter** — a GPU that renders output. Distinct from a **display**, an
  output panel or monitor with resolution, refresh rate, and primary status.
- **Network adapter** — a network interface with its MAC address, addresses, MTU, speed,
  and link state.
- **Device** — a piece of hardware attached to a system bus (USB, PCI, PnP) with its
  name, identifiers, driver, and status.
- **Printer** — a configured print destination with its driver/description, port,
  status, and whether it is the default or shared.
- **Driver** — a loaded kernel module or signed device driver, with version, provider,
  and date where the OS exposes them.
- **Firmware** — BIOS/UEFI and baseboard identity: vendor, version, date, board, product
  name, and serial number.
- **Report** — the plain-text, fixed-section rendering of one snapshot and its
  collection notes. Empty sections render `(none)`.
- **Interface language** — the language of the text the user sees: menus, labels,
  buttons, statuses, dialogs, and error messages. It is not the OS locale.
- **Source language** — English. It is the language of the message IDs' fallback text
  and of the settings values.
- **Translation catalog** — the complete set of interface strings for one interface
  language, keyed by symbolic message IDs.
- **Bundled icon** — the application icon shown in the window, the About dialog, and
  frozen builds. Distinct from the **platform build icon**, the OS-specific file used by
  the installer or executable shell.
- **Update check** — an optional, at most daily query of the project's public release
  metadata to learn whether a newer version exists. It sends no user data.
- **Release asset** — a downloadable file attached to a release. The direct download link
  in an update check points at the asset for the running operating system, falling back
  to the release page when that asset is absent.
