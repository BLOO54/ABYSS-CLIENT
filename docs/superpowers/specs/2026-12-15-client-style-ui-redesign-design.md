# ABYSS CLIENT — Client-style UI redesign

**Status:** Approved by the user on 2026-12-15.

## Intent

Make ABYSS CLIENT feel like a dedicated PC game modding client/launcher, rather than a generic settings utility. The approved Figma explorations are the visual reference: a Command Center Overview and a focused Mod Library screen.

## Goals

- Give the app a compact, polished game-client shell: a real ABYSS icon at the top-left of the title bar, branded sidebar, clear navigation, consistent status footer, rounded surfaces, and dark ocean colors with cyan accents.
- Rebuild Overview around a Subnautica 2 launch area, live game/client status, a short list of installed mods, and recent client activity.
- Rebuild My Mods around search and filters, an installed-mod list on the left, and a selected-mod inspector with compatibility details and management actions on the right.
- Retain the current Dependencies and Diagnostics & Settings functions inside the same visual shell.
- Use real app state. Do not show invented mod names, counts, timestamps, compatibility results, or connection states.

## Visual direction

- Product type: PC game modding client / launcher.
- Palette: preserve the current ABYSS deep-ocean colors (#06111B background, #081A26 chrome, #091C29 sidebar, #0D2230 panel, #112C3C secondary panel, #183B4D tertiary panel, #42D8DE accent) and existing status colors.
- Typography: Segoe UI, as used by the Windows app.
- Components: rounded panels and buttons, compact uppercase metadata labels, strong page titles, thin blue-teal borders, and cyan primary actions.
- Branding: use the existing generated ABYSS runtime icon at the far top-left of the title bar and the existing sidebar logo. Do not replace the mark with a text letter or generate a new logo.

## Page structure

### Shared shell

- Keep the custom Windows title bar, window drag/resize behavior, app icon, minimize/maximize/close actions, shared page header, sidebar navigation, and status footer.
- Keep the sidebar navigation for Overview, My Mods, Dependencies, and Diagnostics & Settings.
- Keep the game-detection indicator and current app version visible.
- Maintain the current minimum window size and avoid clipped controls.

### Overview

- Page heading and a wide Subnautica 2 launch hero.
- Hero actions: Launch Game and Open Game Folder.
- A right-side status panel sourced from current game detection, managed mod counts, and real update-check state (unknown until checked).
- Lower client panels: recent managed mods with enabled/disabled status and actual client activity log entries.
- Show a real empty/setup state when there are no mods or no detected game.

### My Mods

- Page heading with Import Mod and Refresh actions.
- Search and existing filter choices: All, Enabled, Disabled, External, Conflicts, PAK, UE4SS.
- Main workspace split into a scrollable installed-mod list and a selected-mod details/compatibility inspector.
- Preserve all existing mod actions: Enable, Disable, Uninstall, Check Mod Updates, and Refresh.
- Preserve external-mod visibility and the rule that ABYSS only changes files it manages.

### Other pages

- Dependencies and Diagnostics & Settings continue to expose their existing real controls and safeguards.
- Restyle only where needed to make them visually consistent; do not change their behavior.

## Non-goals

- No new mod-management capabilities, dependency semantics, account features, network services, or background services.
- No changes to updater security, archive validation, backup handling, game detection, or mod ownership rules.
- No new third-party UI dependency; retain the standard-library Tkinter implementation.

## Approaches considered

1. Minor polish to the current widget placement — rejected because it would not achieve the approved client/launcher feel.
2. Replace the whole app architecture or change UI frameworks — rejected because it adds risk and could disturb proven Windows behavior.
3. Keep the Tkinter/custom-window foundation and redesign the shared shell, Overview, and My Mods pages — selected because it matches the approved mockups while preserving the existing operations and Windows packaging.

## Constraints and acceptance

- Preserve the existing ABYSS icon, custom title bar and Windows window controls.
- Preserve launch, folder navigation, mod import/search/filter/select/enable/disable/uninstall/update/refresh, dependency setup, diagnostics, and update-check flows.
- Existing tests must pass; add UI-structure regression checks that run without opening a Tk window.
- Run Python compilation and the complete Windows CI regression suite.
- The code change is not considered physically verified on the user's PC until they run the built Windows app.
