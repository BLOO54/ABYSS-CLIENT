# ABYSS CLIENT v1.7.6

Underwater-themed Subnautica 2 mod manager for Windows. ABYSS keeps its existing name and logo with a refreshed deep-ocean interface, rounded canvas-drawn controls, stable Windows title-bar dragging and update dialogs that keep their OK / YES / NO actions visible when the window is constrained to the screen, safer mod-file handling, and broader game-install detection.

## Features

- Import, enable, disable, and remove supported UE4SS and PAK mods.
- Route standard .pak, .ucas, .utoc, and companion .sig bundles into Content/Paks; keep Blueprint LogicMods packages under Content/Paks/LogicMods.
- Detect Steam/Epic-style Binaries/Win64 and Xbox/Game Pass-style Binaries/WinGDK install layouts, with Xbox-specific diagnostics and launch guidance.
- Install the Subnautica 2-specific UE4SS package from a downloaded archive, with original game-file backups and hash verification.
- Explain the dependency split: UE4SS is for UE4SS Lua/script/DLL mods; standard PAK asset mods do not need UE4SS; 7-Zip is optional and only needed for .7z / .rar archives.
- Search and filter installed mods, inspect metadata, and check supported GitHub release sources for updates.
- Use rounded, keyboard-accessible controls and Windows title-bar dragging using direct native positioning.
- Detect managed-file conflicts, missing files, altered files, missing dependencies, and invalid backups.
- Validate ZIP paths before extraction, including traversal, Windows special names, duplicate/case-colliding entries, links, and file/directory collisions.
- Install and verify ABYSS CLIENT updates from published GitHub releases.

## Dependency notes

UE4SS is required by most gameplay mods, including script/DLL mods and Blueprint mods that use the LogicMods loader. Simple asset-only PAK/IO Store mods may not need it; follow each mod's requirements. The Dependencies page opens the Subnautica 2-specific UE4SS Nexus page; for playing, choose the non-DEV package and check that it matches your game branch. The current listing says it supports the stable branch and not the Experimental branch. After downloading a compatible package, select the downloaded archive in ABYSS to install it. Nexus downloads are not silently fetched by the app. 7-Zip is an optional archive utility, not a mod loader.

## Build

Run Build-ABYSS-EXE.ps1 on Windows with Python 3.10+ available. The script creates an isolated build environment, generates the Windows icon, builds dist/ABYSS.exe, uses PyInstaller's native --icon option, verifies that the embedded image bytes match the generated ICO, and checks that the full Python/Tk application archive is present before publishing. The build does not rewrite Windows resources after PyInstaller has appended the one-file archive.

## Optional mod metadata

Mods may include an abyss-mod.json file at the top level of their archive. See MOD-METADATA.md for supported fields and the GitHub release update-check format. Mods without metadata remain installable; their update source and version simply cannot be checked automatically.

## Data and backups

ABYSS stores settings, its private mod library, diagnostics, and dependency backups in %LOCALAPPDATA%/AbyssClient. The game folder and mod source archives are not modified by update checks. External mods not installed by ABYSS are shown for visibility and are never toggled or removed by ABYSS.

## Tests

Run python -m unittest discover -s tests -v. The suite uses temporary game-folder fixtures; it does not install into a user's real game directory.

## Releases

Published releases include ABYSS.exe and SHA256SUMS.txt. Use the in-app CHECK FOR UPDATES control to install a newer stable release.

## Windows security and file verification

The standalone Windows executable is currently not Authenticode-signed. Windows SmartScreen may therefore show an unrecognized-app or publisher-reputation warning for a new download. That is different from Microsoft Defender Antivirus reporting a named threat. Do not disable antivirus protection or allow a detected file just because it was downloaded from this repository. Review the exact detection and keep the file quarantined when the result is unclear.

Each release publishes a SHA-256 checksum. A matching checksum confirms the file matches the release asset, but it does not by itself prove the program is harmless.
