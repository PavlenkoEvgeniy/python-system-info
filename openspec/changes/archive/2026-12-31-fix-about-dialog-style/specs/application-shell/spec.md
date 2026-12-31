## MODIFIED Requirements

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
