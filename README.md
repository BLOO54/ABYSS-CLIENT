# ABYSS CLIENT v1.5.4

Underwater-themed Subnautica 2 mod manager for Windows, with a custom frameless window that remains a normal Alt+Tab application, silent ABYSS-branded dialogs, and a bold circular ABYSS A-mark embedded by PyInstaller and verified in the Windows EXE.

## Features

- Import, enable, disable, and remove UE4SS and PAK mods.
- Search and filter installed mods, inspect metadata, and check supported GitHub release sources for updates.
- Detect managed-file conflicts, missing files, altered files, missing dependencies, and invalid backups.
- Install or update the Subnautica 2-specific UE4SS package while preserving original-game backups from the first install.
- Install and verify ABYSS CLIENT updates from published GitHub releases.

## Build

Run `Build-ABYSS-EXE.ps1` on Windows with Python 3.10+ available. The script creates an isolated build environment, generates the Windows icon, builds `dist/ABYSS.exe`, uses PyInstaller's native `--icon` option, verifies that the embedded image bytes match the generated ICO, and checks that the full Python/Tk application archive is present before publishing. The build does not rewrite Windows resources after PyInstaller has appended the one-file archive.

## Optional mod metadata

Mods may include an `abyss-mod.json` file at the top level of their archive. See [MOD-METADATA.md](MOD-METADATA.md) for supported fields and the GitHub release update-check format. Mods without metadata remain installable; their update source and version simply cannot be checked automatically.

## Data and backups

ABYSS stores settings, its private mod library, diagnostics, and dependency backups in `%LOCALAPPDATA%\AbyssClient`. The game folder and mod source archives are not modified by update checks. External mods not installed by ABYSS are shown for visibility and are never toggled or removed by ABYSS.

## Releases

Published releases include `ABYSS.exe` and `SHA256SUMS.txt`. Use the in-app **CHECK FOR UPDATES** control to install a newer stable release.
