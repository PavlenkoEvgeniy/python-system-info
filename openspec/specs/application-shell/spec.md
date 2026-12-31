# application-shell Specification

## Purpose

Defines the main window chrome, menus, interface languages, settings, and the About
dialog.

## Requirements

### Requirement: Main window offers the core actions

The window SHALL have a menu bar with File (Save as TXT…, Language, Exit), View
(Refresh), and Help (Check for Updates…, Check for Updates Automatically, About), a
toolbar with Refresh and Save as TXT, a tabbed content area, and a status bar. The
window SHALL use the native Tk menu bar (`root.config(menu=…)`) on every platform so it
looks like a menu bar rather than a row of buttons.

#### Scenario: Save is unavailable before a snapshot
- **WHEN** the window opens and no snapshot has been collected yet
- **THEN** saving is disabled until the first snapshot arrives

#### Scenario: Window icon
- **WHEN** the window opens
- **THEN** it shows the bundled System Info icon

### Requirement: About dialog mirrors the sibling product

Help → About SHALL open a modal dialog centered over the main window showing the bundled
96 px icon, product name, version, MIT license, copyright, author, email, a short
description, and a Close button. The layout, spacing, and fonts SHALL mirror the sibling
Python Image Manipulator product: the title SHALL come from an `About {name}` catalog
template with the product name, and the product name and description SHALL use the
sibling's Arial-style UI font tuples.

#### Scenario: About content
- **WHEN** the user opens About
- **THEN** the dialog shows `System Info`, the package version, license, author, and email

#### Scenario: Sibling styling
- **WHEN** the dialog is built
- **THEN** it uses the bundled 96 px About icon, the `About {name}` title template, and
  the sibling's UI font tuples for the product name and description

#### Scenario: Labels blend into the dialog background
- **WHEN** the dialog is built under the ttk `clam` theme
- **THEN** the icon, product name, and description labels use the ttk frame background
  colour, with no grey rectangles behind them

### Requirement: Message dialogs show an icon and message

Message dialogs SHALL present an error, warning, or info icon next to the message text
and an OK button, centered over the parent window.

#### Scenario: Message content
- **WHEN** a message dialog is shown
- **THEN** the icon, message text, and OK button are visible and OK closes the dialog

#### Scenario: Icon label background
- **WHEN** a message dialog is shown under the ttk `clam` theme
- **THEN** the icon label uses the ttk frame background colour

### Requirement: Interface language is English or Russian

All user-visible strings SHALL come from a translation catalog. The application SHALL
support `en` and `ru`, choose the OS locale on first launch, and let the user select a
language in File → Language; the choice SHALL apply after restart and persist in
settings. Missing catalog keys SHALL fall back to English, then to the key itself.

#### Scenario: Russian locale first launch
- **WHEN** no language is saved and the OS locale is `ru_RU.UTF-8`
- **THEN** the interface uses Russian

#### Scenario: Unknown locale
- **WHEN** no language is saved and the OS locale is unsupported
- **THEN** the interface uses English

#### Scenario: Language switch
- **WHEN** the user selects Русский
- **THEN** the preference is saved and a message states the change applies after restart

### Requirement: Settings live in the platform config directory

The settings file SHALL be `settings.json` under `~/.config/system-info/` on Linux,
`%APPDATA%\system-info\` on Windows, or `~/Library/Application Support/system-info/` on
macOS. It SHALL store `language` and `check_updates`; corrupt files and invalid fields
SHALL fall back to defaults; writes SHALL be atomic.

#### Scenario: Corrupt settings file
- **WHEN** the settings file contains invalid JSON
- **THEN** defaults are used and the application starts normally
