# ABYSS CLIENT 2.0 — Project Roadmap

**Status:** Phase 1 foundation changes merged; remaining validation is tracked in PHASE-1-CHECKLIST.md  
**Target release:** 2.0.0  
**Current baseline:** 1.5.8  
**Schedule:** Milestone-based; no release date is promised yet.

ABYSS CLIENT 2.0 is intended to be a major reliability and usability upgrade—not just a visual refresh. The priority is to make mod installation, enabling, disabling, updating, and removing predictable and safe on real Subnautica 2 installations. The Spotify project is a separate major feature track, but it must not be allowed to destabilize the mod manager.

This document is the working plan. Checkboxes are intentionally unchecked until the work is implemented and tested.

---

## 1. What 2.0 is meant to deliver

By the 2.0.0 release, a user should be able to:

- Point ABYSS at the correct Subnautica 2 installation and have it clearly explain what it found.
- Import supported PAK and UE4SS mods, see exactly what each package contains, and understand where its files will go before installation.
- Enable, disable, update, and uninstall ABYSS-managed mods without silently overwriting game files or files owned by another mod.
- Recover safely from an interrupted or failed operation.
- See compatibility warnings, missing dependencies, conflicts, and file-integrity problems in plain language.
- Update ABYSS itself without manually swapping executables.
- Use the planned Spotify integration only through a clearly separated, optional feature that has passed a feasibility and policy review.

**Release principle:** reliability comes before extra features. A flashy interface or Spotify integration does not count as a successful 2.0 if installing and managing mods is still unreliable.

## 2. Current baseline (1.5.8)

These are existing capabilities in the repository. The 2.0 work should harden and improve them rather than assume they do not exist. Versions 1.5.7–1.5.8 add foundation work: WinGDK path recognition, correct PAK/LogicMods destinations, expanded archive validation, more defensive enable/restore behavior, and a custom title bar fix.

| Area | Current baseline |
|---|---|
| Mod formats | Imports recognized UE4SS and PAK package files, including related PAK bundle files |
| Mod library | Copies imported files into an ABYSS-managed local library and records hashes |
| Mod control | Supports enabling, disabling, and removing managed mods |
| Safety checks | Checks destination conflicts, stored-file integrity, and changed managed files |
| UE4SS | Installs the Subnautica 2-specific package, tracks original-file backups, and attempts safe restoration |
| External mods | Detects some mods installed outside ABYSS and displays them as external/read-only |
| Mod metadata | Reads optional `abyss-mod.json` metadata |
| Mod updates | Checks supported GitHub release metadata; this is currently informational and does not automatically download and replace mod packages |
| ABYSS updates | Has a separate GitHub release updater for the ABYSS executable |
| Interface | Windows Tkinter application with dashboard, mod library, dependencies, diagnostics, a custom ABYSS title bar, and refreshed styling |

## 3. Roadmap phases

### Phase 1 — Foundation

**Goal:** agree on what “works” means and establish a safe baseline before larger changes.

- [x] Define the initial Windows 10/11 x64 test target and Subnautica 2 install layouts: Steam/Epic Win64 and Xbox/Game Pass WinGDK.
- [x] Define supported PAK/LogicMods and UE4SS package layouts with synthetic test packages.
- [x] Create repeatable temporary game-folder fixtures so automated tests never need to modify a user's real game.
- [x] Document the current data-folder layout and create a versioned settings/library schema plan (see DATA-AND-RECOVERY-PLAN.md).
- [x] Define recovery expectations for failed imports, installs, updates, removals, and app upgrades (see DATA-AND-RECOVERY-PLAN.md).
- [x] Turn the title-bar handle issue, archive path collisions, interrupted enable/save failure, and package-layout problems into regression tests.
- [x] Define the first Spotify prototype scope as an optional ABYSS companion controls panel; do not embed or stream Spotify audio inside Subnautica 2. See SPOTIFY-FEATURE-SCOPE.md.

**Progress:** Platform/layout targets, package destinations, temporary test fixtures, regression tests, the versioned data-schema/migration plan, and recovery requirements are documented. Spotify's initial companion-panel scope is documented; policy/eligibility confirmation and real-install verification remain open.

**Exit gate:** the supported formats, install targets, data that must be preserved, and core acceptance tests are written down.

### Phase 2 — Mod System 2.0: dependable core

**Priority: Critical**

**Goal:** make every file operation predictable, explainable, and recoverable.

- [ ] Add a pre-install preview showing detected mod type, file count, target folders, dependencies, and possible conflicts.
- [ ] Make imports fully staged: validate the entire package before changing the managed library or game folder.
- [ ] Strengthen archive validation for unsafe paths, duplicate destinations, unexpected layouts, links, and malformed packages.
- [ ] Use an operation journal/transaction record so an interrupted install or update can be detected and recovered.
- [ ] Make multi-file enable/disable operations consistently all-or-rollback; never leave a half-installed package without a clear recovery state.
- [ ] Preserve the existing ownership and hash checks, and expand them to cover every managed-file operation.
- [ ] Improve conflict handling so users can see the exact file, owning mod, and safe next action.
- [ ] Make uninstall behavior explicit when a file has been changed outside ABYSS: preserve the changed file and explain what remains.
- [ ] Add a library repair/verification action for missing or altered stored files.
- [ ] Test case-insensitive paths and duplicate names the way Windows handles them.

**Exit gate:** integration tests prove that successful operations reach the expected state and failed operations leave the game folder and ABYSS library recoverable.

#### Phase 2B — Complete mod management

**Priority: Critical**

**Goal:** make ABYSS useful as the single place to manage a user's supported mods.

- [ ] Improve package detection and explain unsupported packages instead of guessing their type.
- [ ] Group related PAK files into one visible mod entry when the package requires them to work together.
- [ ] Show clear states: imported, enabled, disabled, needs dependency, conflict, incompatible/unknown, and needs repair.
- [ ] Add reliable refresh/re-scan behavior for the game folders and managed library.
- [ ] Improve external-mod visibility while keeping externally installed files read-only unless a future feature explicitly supports importing ownership.
- [ ] Turn mod update checks into a complete, opt-in workflow: compare versions, show release notes, download to staging, verify the package, preview changed files, then install with rollback support.
- [ ] Keep informational update checks distinct from verified downloadable updates.
- [ ] Make dependency requirements visible on the mod's details page.
- [ ] Add an export/backup option for a user's ABYSS mod list and relevant metadata.

**Exit gate:** a user can import, inspect, enable, disable, update, and remove supported mods with clear results and no silent file replacement.

### Phase 3 — Dependencies, compatibility, and recovery

**Priority: Critical**

**Goal:** make dependency problems easy to diagnose and safe to fix.

- [ ] Improve game-folder detection and show which executable and folders ABYSS actually found.
- [ ] Add a compatibility status per mod using publisher metadata and locally verifiable facts; never pretend unknown compatibility is confirmed.
- [ ] Improve UE4SS detection so partial, outdated, missing, and healthy installs are distinguishable.
- [ ] Harden UE4SS install/update/uninstall recovery and verify every backup before restoration.
- [ ] Explain which mods require UE4SS and prevent dependency removal while dependent mods are enabled.
- [ ] Add a guided repair path for missing backups, altered files, incomplete installs, and library integrity failures.
- [ ] Add a support report with useful diagnostics and logs while excluding access tokens and other secrets.
- [ ] Add a safe data migration path when a user upgrades from 1.5.x to 2.0.

**Exit gate:** common setup and recovery failures have actionable instructions, and upgrade tests preserve the user's library, settings, and backups.

### Phase 4 — ABYSS interface and workflow overhaul

**Priority: High**

**Goal:** make the stronger engine understandable and pleasant to use.

- [ ] Redesign the dashboard around game status, installed mods, pending actions, and warnings.
- [ ] Build a clearer mod-library view with search, filters, type labels, status indicators, and useful sorting.
- [ ] Add a detailed mod view with package contents, metadata, compatibility, dependencies, conflicts, and file ownership.
- [ ] Replace vague success/failure messages with specific results and next steps.
- [ ] Add progress and cancellation where an operation can safely be cancelled.
- [ ] Make diagnostics readable and let users open the exact file/folder involved in a warning.
- [ ] Review window sizing, scaling, focus, Alt+Tab, dialogs, and keyboard navigation on supported Windows display settings.
- [ ] Keep the ABYSS visual identity, but prioritize readability and consistent behavior.

**Exit gate:** the main workflows can be completed without needing to understand internal file paths or interpret raw Python/Windows errors.

### Phase 5 — Spotify integration: feasibility first, then prototype

**Priority: High feature track; gated by compatibility and policy review**

The Spotify project is planned as a distinct, optional module. It must not be mixed into the core mod-installation engine.

**First, settle what “Spotify mod” means.** Possible directions include a companion panel in ABYSS that controls the user's normal Spotify app, or a Subnautica 2 in-game integration. These are not interchangeable, and the in-game idea must pass a technical and Spotify-policy review before code is promised.

- [ ] Write a one-page feature specification: where the controls appear, what users can do, and what should happen when Spotify is closed or unavailable.
- [ ] Confirm what Subnautica 2's modding environment can support without replacing or interfering with game audio.
- [ ] Review Spotify's developer terms and policies at implementation time, including the policy page's announced January 7, 2027 effective date.
- [ ] Confirm the exact Spotify API access, app eligibility, and account requirements for the intended feature.
- [ ] Prototype sign-in using the supported OAuth flow for a desktop app; do not embed a private client secret in the distributed EXE.
- [ ] Request only the permissions the feature actually needs, provide a clear disconnect option, and protect/delete stored authorization data appropriately.
- [ ] If permitted and supported, prototype now-playing information and basic controls that operate on the user's own active Spotify device.
- [ ] Clearly explain account or API limitations, including Premium requirements for playback-control endpoints where applicable.
- [ ] Keep the Spotify module optional, independently testable, and removable without affecting normal mod management.
- [ ] Do not extract Spotify audio, bypass Spotify access controls, or assume Spotify audio can be injected into or synchronized with the game.

**Initial technical direction:** Spotify's documented playback-control API targets the user's active Spotify device rather than making ABYSS a music-streaming player. Its desktop authorization guidance describes Authorization Code with PKCE for apps that cannot safely keep a client secret. The exact feature must be reviewed against Spotify's applicable terms before implementation.

**Exit gate:** the concept is technically feasible, allowed by the applicable Spotify policies, and has a working prototype with clear account, permission, and failure handling. If it cannot pass this gate, keep it out of 2.0 rather than ship a fragile or non-compliant integration.

### Phase 6 — Testing, beta, and 2.0.0 release

**Priority: Critical release gate**

- [ ] Expand unit tests for path handling, package parsing, metadata, ownership, hashes, and version comparisons.
- [ ] Add integration tests for import → enable → disable → update → remove flows for each supported package type.
- [ ] Test failure injection: interrupted copy, locked file, missing backup, corrupted archive, disk-full condition, and app shutdown during an operation.
- [ ] Test fresh install and upgrade from the latest 1.5.x release using a copy of a realistic ABYSS data folder.
- [ ] Test the packaged Windows EXE, startup behavior, icon, updater, and rollback path.
- [ ] Run a closed beta on more than one supported Windows setup and collect reproducible bug reports.
- [ ] Fix all critical data-loss, incorrect-file-placement, and unrecoverable-update bugs before release.
- [ ] Publish release notes, supported formats, known limitations, upgrade instructions, and recovery instructions.

**2.0.0 release gate:**
- No known critical issue that can silently damage the game folder or ABYSS library.
- The core supported mod workflows pass the automated integration suite.
- Failed file operations are recoverable and clearly reported.
- User data and backups survive a tested upgrade from 1.5.x.
- The packaged EXE and its update/rollback process pass Windows release checks.
- Spotify is included only if its separate feasibility gate has passed; otherwise it remains a clearly documented follow-up feature.

---

## 4. What is deliberately not promised yet

- A fixed release date. 2.0 ships when the release gates pass.
- Support for every mod format or every third-party installer.
- Automatic updates for every mod host. The first implementation should support formats and sources that can be verified safely.
- Guaranteed compatibility with every Subnautica 2 game build or mod version.
- Direct Spotify audio streaming inside the game. That requires a separate technical and policy decision and is not assumed by this roadmap.

## 5. Working priorities

| Priority | Workstream | Why it comes first |
|---|---|---|
| P0 | File safety, transaction recovery, and install correctness | A mod manager must not damage the game or lose the user's library |
| P0 | Mod lifecycle and dependency correctness | Importing a mod is only useful if the full lifecycle works |
| P0 | Upgrade/migration and release testing | Users must be able to move to 2.0 without losing their setup |
| P1 | UI/UX overhaul and better diagnostics | Makes the reliable engine usable |
| P1 | Spotify feasibility and optional prototype | Major feature, but gated so it cannot compromise core stability |

## 6. Official Spotify references for the feasibility phase

These links are starting points, not permission to implement a particular feature. Re-check the applicable documentation and policies immediately before development:

- [Spotify Web API — Start/Resume Playback](https://developer.spotify.com/documentation/web-api/reference/start-a-users-playback)
- [Spotify Web API — Control Playback tutorial](https://developer.spotify.com/documentation/web-api/tutorials/control-playback)
- [Spotify Authorization Code with PKCE](https://developer.spotify.com/documentation/web-api/tutorials/code-pkce-flow)
- [Spotify Developer Policy](https://developer.spotify.com/policy)

---

**The 2.0 promise:** ABYSS should first become a mod manager people can trust with their game files. New integrations—including Spotify—come after that foundation is proven.
