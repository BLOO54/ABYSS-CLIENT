# ABYSS CLIENT Client-style UI Redesign Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn the existing Tkinter app into the approved ABYSS game-mod client, using the real ABYSS icon and the approved Command Center / Mod Library page layouts.

**Architecture:** Keep the current single-window Tkinter architecture, custom rounded widgets, window handling, and manager/updater APIs. Redesign the shared shell, Overview renderer, and My Mods renderer in `abyss_client.pyw`; keep Dependencies and Diagnostics behavior intact. Add source-level UI regression tests that do not need a display.

**Tech Stack:** Python 3.11, standard-library Tkinter/ttk, existing `abyss_ui.py` rounded widgets, unittest, GitHub Actions on Windows.

**Spec:** `docs/superpowers/specs/2026-12-15-client-style-ui-redesign-design.md`

## Global Constraints

- Preserve the Segoe UI font and the existing ABYSS ocean palette.
- Use the existing `title_logo_image` / generated runtime icon at the far top-left of the title bar; do not replace it with a text glyph or new artwork.
- Preserve the custom Windows title bar, drag/resize behavior, and minimum window size of 1180 × 760.
- Preserve all current mod actions, search/filter values, external-mod ownership protections, dependency actions, diagnostics, and updater behavior.
- Do not introduce fake mod records, counts, activity, update results, or game status.
- Do not add a third-party UI dependency or change the mod manager/core behavior.
- Prepare version 1.7.0 in source; do not publish a release as part of this branch task.

## Review Focus

- No Subnautica 2 game path is configured: Overview must show a setup state, not claim the game is detected. Test in Task 2.
- No mods are installed: the mod summary and list must show an empty state without placeholder entries. Test in Task 2 and Task 3.
- A selected item is an external mod: details must explain that ABYSS will not manage its files. Test in Task 3.
- The mod list is narrowed by a search or any existing filter: selected details and actions must remain tied to the selected row. Test in Task 3.
- The window is at the existing minimum size: the redesigned two-column inspector must remain usable and the native dialog/window behavior must not be changed. Test in Task 1 and the existing regression suite.

---

### Task 1: Shared client shell and ABYSS branding

**Files:**
- Modify: `abyss_client.pyw`
- Create: `tests/test_client_layout.py`
- Test: `tests/test_client_layout.py`

**Interfaces:**
- Consumes: existing `AbyssClient`, `RoundedButton`, `RoundedPanel`, `COLORS`, `FONT`, `resource_path`, `title_logo_image`, and `logo_image`.
- Produces: the same `AbyssClient._build_shell()` / `_build_window_bar(parent)` entry points and navigation keys (`dashboard`, `mods`, `dependencies`, `diagnostics`).

- [ ] **Step 1: Write the failing shell/branding tests.** Add `test_titlebar_uses_real_runtime_icon_at_left`, `test_shell_keeps_all_four_navigation_destinations`, and `test_window_minimum_size_is_preserved`. Assert the existing title-bar icon image reference, all four navigation destinations, and 1180 × 760 minimum.
- [ ] **Step 2: Run the focused tests and verify the new layout assertions fail where applicable.** Run: `python -m unittest tests.test_client_layout -v`.
- [ ] **Step 3: Refine the shared shell.** Make the window launch size match the compact mockup while keeping the 1180 × 760 minimum; tighten the sidebar and brand spacing; retain the real runtime logo in the title bar and sidebar; keep window controls, game-link card, version, update action, and status footer. Do not alter Windows drag/resize methods.
- [ ] **Step 4: Run the focused tests.** Run: `python -m unittest tests.test_client_layout -v`. Expected: PASS.

### Task 2: Command Center Overview

**Files:**
- Modify: `abyss_client.pyw`
- Test: `tests/test_client_layout.py`

**Interfaces:**
- Consumes: `self.manager.game`, `self.manager.mods`, `self.manager.external_mods()`, `self.activity`, `self.launch()`, `self.open_game_folder()`, `self.show_page()`, `self.status_var`.
- Produces: the existing `AbyssClient._render_dashboard()` renderer and a truthful update-status value for Overview.

- [ ] **Step 1: Write failing Overview tests.** Add `test_overview_uses_live_game_mod_and_activity_state` and `test_overview_contains_no_mock_mod_records`. Assert that rendering reads manager/game/activity state and wires launch/folder actions; assert sample mod names from the Figma preview are not embedded as app data.
- [ ] **Step 2: Run the focused tests and verify they fail.** Run: `python -m unittest tests.test_client_layout.ClientOverviewTests -v`.
- [ ] **Step 3: Implement the Command Center layout in `_render_dashboard()`.** Use a wide Subnautica 2 hero with Launch Game / Open Game Folder actions and a right-side live status panel. Below it, show actual managed-mod rows and actual recent activity; render clear no-game / no-mod states. Add and update a small last-update-check state so the panel can say Not checked, Up to date, Update available, or Check failed truthfully.
- [ ] **Step 4: Run focused tests.** Run: `python -m unittest tests.test_client_layout.ClientOverviewTests -v`. Expected: PASS.

### Task 3: Mod Library and selected-mod inspector

**Files:**
- Modify: `abyss_client.pyw`
- Test: `tests/test_client_layout.py`

**Interfaces:**
- Consumes: existing `self.mods_tree`, `self.mod_details_text`, `self.mod_search_var`, `self.mod_filter_var`, `_populate_mods()`, `_update_mod_details()`, `on_mod_select()`, and the existing enable/disable/uninstall/update/refresh methods.
- Produces: the existing `AbyssClient._render_mods()` and unchanged tree selection IDs and filter values.

- [ ] **Step 1: Write failing Mod Library tests.** Add `test_mod_library_keeps_search_and_all_existing_filters`, `test_mod_library_keeps_all_existing_actions`, and `test_mod_details_keep_external_mod_safety_message`.
- [ ] **Step 2: Run the focused tests and verify the new layout assertions fail.** Run: `python -m unittest tests.test_client_layout.ClientModLibraryTests -v`.
- [ ] **Step 3: Implement the two-column Mod Library.** Keep Import Mod and Refresh at the page header; keep search and all seven existing filter choices; put the actual mod Treeview in the left panel and the selected-mod text/compatibility inspector in the right panel; place all existing selected-mod actions in the inspector with compact wrapping. Do not change `_populate_mods()`, ownership checks, or manager operations.
- [ ] **Step 4: Run focused tests.** Run: `python -m unittest tests.test_client_layout.ClientModLibraryTests -v`. Expected: PASS.

### Task 4: Version and full regression verification

**Files:**
- Modify: `abyss_version.py`
- Modify: `.github/workflows/release.yml`
- Test: all files under `tests/`

**Interfaces:**
- Consumes: completed shell, Overview, Mod Library, and source-level UI regression tests.
- Produces: source version 1.7.0; manual release workflow default version 1.7.0; a branch suitable for a pull request.

- [ ] **Step 1: Set the app source version and manual release default to 1.7.0.** Keep the existing version-loading mechanism and release workflow behavior.
- [ ] **Step 2: Run Python compilation.** Run: `python -m py_compile abyss_client.pyw abyss_core.py abyss_updater.py abyss_ui.py build_brand_assets.py abyss_window.py verify_exe_icon.py embed_exe_icon.py verify_exe_package.py`. Expected: exit code 0.
- [ ] **Step 3: Run the full regression suite.** Run: `python -m unittest discover -s tests -v`. Expected: all tests pass, including the existing dialog clipping, window movement, packaging, and updater tests.
- [ ] **Step 4: Inspect the final diff and open a pull request.** Confirm only the planned UI, tests, and version/workflow files changed. Keep the result in a pull request; do not publish a release or claim physical Windows verification.

---

## Acceptance

- The top-left of the custom title bar shows the real ABYSS icon.
- Overview looks and behaves like the approved Command Center mockup using actual application state.
- My Mods looks and behaves like the approved Mod Library mockup while retaining its existing actions and safeguards.
- Dependencies, Diagnostics & Settings, updater, and window controls continue to work through their existing implementations.
- Python compilation and all existing/new tests pass.
- The pull request is ready for user review; no release is published by the implementation task.
