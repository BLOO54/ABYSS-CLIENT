# ABYSS CLIENT v1.1.0

A lightweight Windows desktop mod manager for Subnautica 2. It is a locally run application, not a background service. This version adds a GitHub release checker and one-click self-update for the packaged Windows client. Spotify integration is still a separate future game-mod feature.

## What v1.1.0 does

- Detects common Steam Subnautica 2 installations, with manual folder selection as a fallback.
- Launches Subnautica 2 (through Steam for Steam installs, or directly for other installs).
- Lists ABYSS-managed mods and scans the game folders for mods installed by other tools.
- Imports ZIP archives and extracted folders containing supported UE4SS script mods or PAK bundles.
- Supports 7Z and RAR archives when 7-Zip is installed.
- Enables, disables, and uninstalls ABYSS-managed mods.
- Detects file collisions and refuses to overwrite files already in the destination.
- Installs the Subnautica 2-specific UE4SS package from a downloaded archive, backs up files it replaces, and can restore those backups on uninstall.
- Provides diagnostics and a one-click cleanup for files owned by ABYSS.
- Checks your public GitHub repository for the latest stable ABYSS release and can download, verify, replace, and restart the packaged `ABYSS.exe`.
- Stores the mod library and backups outside the game directory, under `%LOCALAPPDATA%\AbyssClient`.

## Windows requirements

- Windows 10 or Windows 11, 64-bit.
- To build the EXE: Python 3.10 or newer. Python 3.11 is supported. The standard Windows Python installer from python.org normally includes Tcl/Tk.
- An internet connection for the one-time EXE build, to download PyInstaller.
- 7-Zip is optional. ZIP archives work without it; 7-Zip adds `.7z` and `.rar` support.

## Build the standalone EXE

This project is being provided as a Windows build package because a native Windows executable must be produced on Windows. The build script creates a temporary isolated Python environment, installs PyInstaller there, builds the application, and removes the temporary build environment afterward. It does not install Python packages into your normal Python environment.

1. Extract the `ABYSS-Client` folder.
2. Open the project folder in File Explorer, click the address bar, type `powershell`, and press Enter.
3. In the PowerShell window, run: `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\Build-ABYSS-EXE.ps1`
4. The window stays open when finished. Open `dist` and double-click `ABYSS.exe`. If the build fails, send `ABYSS-Build.log` or copy the error shown in PowerShell.

The resulting `dist\ABYSS.exe` is a standalone, windowed application. It does not need Python installed to run. The one-time build requires an internet connection for PyInstaller. The EXE itself stores the mod library and backups under `%LOCALAPPDATA%\AbyssClient`, outside the game folder.

## First-time setup

1. Open ABYSS. It will try to detect the game automatically.
2. If it does not find the game, open **Diagnostics & Settings → Browse** and select the Subnautica 2 installation folder. For Steam, this is commonly `...\steamapps\common\Subnautica2`.
3. Use **Dependencies** to install UE4SS if you plan to use script/DLL mods.
4. Use **My Mods → Install Mod** to add a mod ZIP/archive or an extracted mod folder.
5. Click **Launch Game** when ready.

## UE4SS dependency setup

UE4SS is only required by mods that use UE4SS Lua scripts or DLLs. PAK-only mods do not require it.

1. In ABYSS, open **Dependencies**.
2. Click **Open Download Page** for UE4SS.
3. Download the **Subnautica 2-specific UE4SS package** from the linked Nexus Mods page.
4. Return to ABYSS and click **Install Downloaded ZIP**. Select the downloaded archive.

Use the Subnautica 2-specific build linked in the client, not a generic UE4SS GitHub release. Nexus may require you to sign in and complete its normal manual-download steps; ABYSS does not request or store your Nexus credentials.

ABYSS checks for `dwmapi.dll` and `ue4ss\UE4SS.dll` before accepting the package. It backs up any same-named files it replaces. Use **Uninstall UE4SS** or **Remove All ABYSS-Managed Files** to restore backed-up files.

## Mod formats and install destinations

| Mod type | Recognized structure | Install destination |
|---|---|---|
| UE4SS script mod | Folder containing `mod.txt`, `Scripts\main.lua`, `dlls\main.dll`, or `main.lua` | `Binaries\Win64\ue4ss\Mods\<ModName>` |
| PAK mod | `.pak` with optional matching `.ucas`, `.utoc`, and `.sig` files | `Content\Paks\~mods` (or existing `LogicMods` folder if present) |

The first release imports one mod archive/folder at a time. For a package containing multiple independent mods, import each mod's folder separately when possible.

## GitHub client updates

The project includes a GitHub Actions workflow that builds the Windows executable, runs the updater tests, generates `SHA256SUMS.txt`, and publishes both files to a stable GitHub Release.

1. Create a **public** GitHub repository and upload this project's files, including `.github/workflows/release.yml`.
2. In the repository's **Actions** tab, enable GitHub Actions if prompted.
3. Open **Build and publish ABYSS CLIENT** → **Run workflow**. Enter `1.1.0` for the first updater-enabled release.
4. After the workflow succeeds, confirm the `v1.1.0` release contains `ABYSS.exe` and `SHA256SUMS.txt`.
5. In ABYSS, click **CHECK FOR UPDATES** and enter `username/repository` (or paste the HTTPS GitHub repository URL). ABYSS saves this setting under `%LOCALAPPDATA%\AbyssClient`.

For future releases, run the workflow again with a higher stable version, such as `1.1.1`. The workflow writes the selected version into the build before packaging so the installed app reports the correct version. Pushing a stable `vMAJOR.MINOR.PATCH` tag also triggers the workflow. Tags containing a hyphen are skipped to avoid publishing prereleases as stable updates. See `GITHUB-SETUP.md` for the complete setup steps.

The updater downloads the EXE in the background, verifies its SHA-256 and the executable's MZ header, then uses a detached Windows PowerShell helper to wait for ABYSS to close, replace the running file, and restart it. The previous EXE is kept beside the application as `ABYSS.exe.previous`. The update helper writes a diagnostic log to `%LOCALAPPDATA%\AbyssClient\Updates\install.log`. One-click replacement works from the packaged `ABYSS.exe`; running the `.pyw` source only opens the release page.

The current v1.0.0 executable predates this updater, so install the newly built v1.1.0 executable manually once. Future client releases can be installed from the in-app button. The GitHub repository must remain public so the client can use GitHub's unauthenticated releases API.

## What ABYSS does not do yet

- No built-in Nexus browser, Nexus API integration, NXM protocol handler, or automatic mod-update service. Download the mod from its author page, then import the archive in ABYSS.
- It cannot infer every external dependency declared only in a mod author's description. Check each mod's requirements and supported game version on its download page.
- It does not edit save files, alter player settings, or manage mods that it did not install.
- It does not include the actual Spotify integration inside Subnautica 2; that remains a separate future game-mod project.

## Safety and compatibility

- ABYSS never intentionally overwrites a mod file already present in the destination. It reports a conflict instead.
- Disabling/removing a mod only deletes files whose current SHA-256 hash matches the copy ABYSS installed. Modified files are left untouched and reported.
- External mods are shown as **External / Detected**. ABYSS will not toggle or uninstall them.
- The cleanup button removes only ABYSS-managed mods and its own UE4SS dependency. It does not delete external mods, saves, or original game files.
- Game updates can break mods. Check each mod's update status and compatibility before re-enabling it after a game patch.

## Uninstall ABYSS

1. Open **Diagnostics & Settings** and click **Remove All ABYSS-Managed Files**. This removes the mods installed through ABYSS and removes its UE4SS dependency while restoring files that were backed up. It leaves external mods alone.
2. Close ABYSS.
3. Delete the extracted `ABYSS-Client` project folder (or just delete `dist\ABYSS.exe` if you only copied the EXE elsewhere).
4. To remove ABYSS's stored library and backups too, delete `%LOCALAPPDATA%\AbyssClient`.

## Project layout

- `abyss_client.pyw` — desktop UI.
- `abyss_core.py` — game detection, archive handling, installs, backups, and mod tracking.
- `abyss_updater.py` — GitHub release checking, download verification, and Windows self-update handoff.
- `abyss_version.py` — client version embedded in local builds; the release workflow sets it from the release tag.
- `.github/workflows/release.yml` — automated Windows build, checksum generation, and GitHub Release publishing.
- `GITHUB-SETUP.md` — step-by-step GitHub repository and release setup.
- `tests\` — GitHub updater tests.
- `Build-ABYSS-EXE.ps1` — one-time Windows EXE builder. It is not needed after `ABYSS.exe` has been built.
- `Create-Desktop-Shortcut.ps1` — optional desktop shortcut helper.

## Developer tests

Run from this folder:

```powershell
python -m unittest discover -s tests -v
```

The included updater tests cover repository validation, semantic-version comparisons, release metadata parsing, checksum parsing, and PowerShell path escaping. They do not need the real game or a GitHub account.
