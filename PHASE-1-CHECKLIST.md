# ABYSS CLIENT — Phase 1 Foundation Checklist

Implementation branch: phase-1-foundation-overhaul  
Version target: 1.5.8  
**Merged to main:** 2026-12-15  
**Previous foundation release:** https://github.com/BLOO54/ABYSS-CLIENT/releases/tag/v1.5.7  
**Follow-up patch:** v1.5.8 published — https://github.com/BLOO54/ABYSS-CLIENT/releases/tag/v1.5.8  
Purpose: complete the foundation work shown as Phase 1 on the ABYSS CLIENT 2.0 roadmap. This is a plain-text engineering checklist; it is not a promise that the entire 2.0 roadmap is complete.

## Completed in code

- [x] Audited the app entry point, mod engine, updater, custom window helper, build workflow, brand assets, and existing tests.
- [x] Documented the current data-folder files, record shapes, and proposed versioned 2.0 schema/migration strategy in DATA-AND-RECOVERY-PLAN.md.
- [x] Defined safe recovery expectations for failed operations, forced shutdown, user-modified files, and app upgrades in DATA-AND-RECOVERY-PLAN.md.
- [x] Wrote the initial Spotify prototype scope in SPOTIFY-FEATURE-SCOPE.md, keeping it outside game audio and gating it on policy/eligibility review.
- [x] Fixed the Windows title-bar target so the custom ABYSS controls are applied to the actual top-level HWND, rather than only Tk's child/client HWND. The native caption/frame is removed while normal app switching styles are retained.
- [x] Kept the existing ABYSS CLIENT name and logo assets.
- [x] Refreshed the interface palette to a softer deep-ocean navy/cyan combination.
- [x] Updated shared buttons, navigation states, tree/list styling, and the mod filter combobox to look cleaner and less blocky.
- [x] Improved the Dependencies page wording so runtime requirements are not confused with optional archive tools.
- [x] Added WinGDK alongside Win64 when resolving game folders; the UE4SS install target follows the detected binary folder.
- [x] Made Xbox/Game Pass diagnostics distinguish a store-managed WinGDK package from a missing Steam/Epic executable, and added a clear Xbox-app launch message.
- [x] Added Xbox/Game Pass-style Content/Subnautica2 path candidates while retaining Steam/Epic-style layouts.
- [x] Routed standard .pak, .ucas, .utoc, and .sig bundle companions to Content/Paks.
- [x] Preserved top-level LogicMods package structure and routed those files to Content/Paks/LogicMods.
- [x] Preserved the legacy pak destination for existing ABYSS library entries created by earlier app versions.
- [x] Added Windows path validation for traversal segments, alternate data stream colons, reserved device names, trailing dots/spaces, and null characters.
- [x] Expanded ZIP preflight validation for duplicate/case-colliding paths, symbolic links, file/directory collisions, file count, and expanded-size limits.
- [x] Added destination symlink checks so ABYSS refuses to install through links in the selected game folder.
- [x] Ensured temporary import staging is cleaned up when folder-copy validation fails.
- [x] Improved enable rollback so files created by a failed operation are removed only when their hashes still match the bytes ABYSS wrote.
- [x] Improved UE4SS restore to replace a managed file using a verified temporary copy rather than deleting the live file before copying the backup.
- [x] Added regression tests for Steam inner-folder layout, Xbox WinGDK layout, UE4SS deployment into WinGDK, PAK/LogicMods destinations, ZIP collisions, unsafe Windows paths, symlinks, failed-enable rollback, and top-level HWND selection.

## Dependency support clarified

- [x] UE4SS install/import flow is supported: open the Subnautica 2-specific Nexus listing, download the non-DEV player package for the stable branch, then select the downloaded ZIP/7z/RAR in ABYSS.
- [x] UE4SS installs to the detected Binaries/Win64 or Binaries/WinGDK folder, and its existing backup/hash checks remain in use.
- [x] 7-Zip is optional; it is used for .7z and .rar archives. ZIP imports use Python's standard library.
- [x] Simple asset-only PAK/IO Store mods can be installed without UE4SS; Blueprint/LogicMods and script/DLL mods are marked as requiring the UE4SS runtime.
- [x] FModel, UAssetGUI, retoc, and similar authoring tools are not installed as player-side runtime dependencies by ABYSS.

Important limitation: the app does not silently download UE4SS from Nexus. Nexus may require an account/consent and the correct package can vary by game branch. ABYSS opens the download page and installs the archive the user selects.

## Validation status

- [x] Windows CI regression suite passed (54 tests) for v1.5.8 after the Xbox launch-guidance test was added.
- [x] v1.5.7 and v1.5.8 Windows EXE packages passed frozen-runtime startup smoke tests and embedded-icon verification; both GitHub releases include SHA-256 checksums.
- [x] v1.5.8 Xbox/Game Pass WinGDK diagnostics and launch guidance passed the regression suite and were published.
- [ ] Manual visual check confirms there is only one close button on the user's Windows desktop.
- [ ] Manual check confirms the refreshed interface scales and behaves correctly on the user's display.
- [ ] Manual test with the actual currently supported Subnautica 2 UE4SS package on a stable game branch.
- [ ] Manual test on an actual Xbox/Game Pass installation (WinGDK); synthetic layout tests alone do not prove a real store install.

## Deliberately not completed in Phase 1

- [ ] Performance benchmark and optimization measurements.
- [ ] Implemented versioned settings/library schema and executable 1.5.x → 2.0 migration code (the design is documented; the migration itself is future work).
- [ ] Implemented durable operation journal for recovery after power loss or forced process termination (recovery requirements are documented; the journal itself is future work).
- [ ] Full package preview before import and verified mod-update download/install workflow.
- [ ] Full dependency/compatibility repair wizard.
- [ ] Spotify implementation or working prototype; the first-feature scope is documented, but policy/eligibility and implementation remain future work.
- [ ] Full Phase 2 mod manager lifecycle overhaul.

## Definition of done

Phase 1 is considered implemented after CI and the Windows EXE build pass. The manual validation items remain open until tested on a real Subnautica 2 installation and the user's Windows desktop. Phase 2 work can then build on the new layout, archive-safety, and regression-test foundation.
