# ABYSS CLIENT — Data and Recovery Plan

**Status:** Phase 1 design note; implementation is future work.  
**Current application baseline:** 1.5.7  
**Target:** safe migration into ABYSS CLIENT 2.0 without losing a user's mods, settings, or original-game backups.

## 1. Current data location

On Windows, the manager stores user data under `%LOCALAPPDATA%\AbyssClient` (falling back to `%APPDATA%` when needed). The game folder and the application executable are separate from this data directory.

| Path | Current purpose |
|---|---|
| `settings.json` | Selected `game_root` and application settings |
| `mods.json` | Array of imported mod records and their file ownership metadata |
| `dependencies.json` | Installed dependency records; UE4SS package file list and backup information |
| `Library/<mod-id>/files/` | ABYSS-managed, hash-verified copies of imported mod files |
| `Backups/UE4SS-<timestamp>/` | First-install copies of original game files that UE4SS replaces |
| `Logs/` | Diagnostics and application logs |

Current JSON writes use a temporary sibling file followed by replacement. The current JSON records do not yet have a formal `schema_version`; 1.5.x data must therefore be treated as legacy schema 1.

## 2. Current record shapes

### Settings

`settings.json` is a JSON object. The currently known persistent game setting is `game_root`; future settings may be added. Unknown keys should be preserved by migrations.

### Mod library

`mods.json` is currently a JSON array. Each entry includes an `id`, `name`, `source`, `type`, `enabled`, `installed_at`, `metadata`, and `files`. Each file record includes `store`, `target`, `relative`, `sha256`, and `size`. `target` currently includes legacy `pak` and the newer `pak_root`, `logicmod`, and `ue4ss` routes.

### Dependencies

`dependencies.json` is currently a JSON object. The `ue4ss` record stores package/install information and a `files` array. Each managed dependency file records its game-relative path, source and backup paths where applicable, the original-file hash, the installed-file hash, and whether ABYSS installed it.

## 3. Proposed 2.0 versioned format

Use a top-level `schema_version` for each persisted document. Keep separate files for settings, mods, and dependencies so each can be backed up and migrated independently.

Proposed envelope:

```json
{
  "schema_version": 2,
  "items": []
}
```

Use a settings object with `schema_version` alongside the existing setting keys. For `mods.json`, move the legacy root array into `items`. For `dependencies.json`, keep named dependency keys alongside the version field or place them under a clearly named `items` object; settle the exact shape before writing the migration. Do not make runtime code assume the new shape until the migration and rollback tests exist.

### Migration rules

1. Detect legacy 1.5.x files by their current shape and absence of `schema_version`.
2. Before changing any file, copy all three JSON files plus the `Library`, `Backups`, and `Logs` metadata needed for recovery into a timestamped migration backup under `Backups/Migrations/`.
3. Parse and validate every source document before writing any migrated output. If a source is malformed, keep the original unchanged and show an actionable recovery message; do not silently replace it with empty defaults.
4. Convert to the next schema in memory, preserving unknown fields and existing `mod-id` directory names, `store` filenames, hashes, target paths, and UE4SS backup references.
5. Write migrated files to temporary paths, validate that they can be read back, then atomically replace the originals.
6. Record the completed schema version only after all documents have passed validation. If any part fails, restore the timestamped copies and keep the application on its previous schema path.
7. Test upgrades using copied realistic 1.5.x data, including enabled mods, disabled mods, missing/changed library files, and an installed UE4SS dependency with original backups.

## 4. Recovery requirements for file operations

The following requirements define the behavior a future durable operation journal must provide. Version 1.5.7 contains staged imports and rollback improvements, but it does not yet have a journal that can recover after power loss or forced process termination.

### Journal record

Store one durable record per operation under `Operations/` in the ABYSS data directory. The record should include a unique operation ID, operation type, start time, current state, affected mod/dependency IDs, game-relative destinations, source/library paths, expected hashes, backup/rollback paths, and a concise user-facing summary.

### State transitions

Use explicit states such as `PREPARED`, `STAGING`, `APPLYING`, `COMMITTING`, `COMPLETED`, `ROLLING_BACK`, `ROLLED_BACK`, and `NEEDS_ATTENTION`. Update the journal atomically before and after irreversible steps. Never represent an operation as completed until both file changes and metadata changes are verified.

### Startup recovery

On startup, inspect unfinished records before allowing another file-changing operation. Verify current files against recorded hashes. Roll back only when ABYSS can prove a file is still the one it wrote; preserve anything that has changed outside ABYSS. If rollback is incomplete or ambiguous, leave the record in `NEEDS_ATTENTION` and show the exact path plus safe next steps.

### Operation-specific expectations

- **Import:** keep the source archive and existing library untouched until the staged package is fully validated. Remove incomplete staging/library output on failure.
- **Enable/install:** validate all destinations and ownership first; stage every file; atomically replace only after preflight; record each original state so a partial multi-file operation can be reversed.
- **Disable/remove:** delete only files whose current SHA-256 still matches ABYSS's recorded installed hash. Keep changed files and explain why they were preserved.
- **UE4SS install/update:** verify all existing original backups before replacing anything. Keep rollback copies for every affected destination. Never replace a pre-existing backup with a later UE4SS version.
- **UE4SS uninstall:** restore only verified original backups; remove newly created loader files only when their installed hash still matches. Refuse to remove UE4SS while any enabled UE4SS/LogicMods package depends on it.
- **ABYSS upgrade/migration:** back up user data first, validate the new app can read the migrated records, and preserve the old executable/data rollback path until startup health is confirmed.

## 5. Safety invariants

- The game folder is not the source of truth for the ABYSS library; the library's stored files and hashes are.
- ABYSS never silently overwrites an unrelated file at a destination.
- A changed file is preserved rather than deleted merely because its path appears in ABYSS metadata.
- Original-game backups are immutable after first capture and must pass their recorded hash before restore.
- Unknown fields and unsupported mod files are preserved; unsupported packages are not guessed into an install route.
- Every migration and recovery action should be testable against temporary game/data folders without touching a user's real installation.

## 6. Required tests before 2.0 migration ships

- Legacy 1.5.x settings, array-shaped mods, and dependency records convert correctly.
- Re-running a completed migration does not duplicate or damage data.
- Malformed JSON is preserved and reported; it is never silently overwritten with defaults.
- Failure between writing each file is recoverable from the migration backup.
- Interrupted enable/update/remove flows are discovered at startup and safely rolled back or flagged for attention.
- User-modified destination files remain untouched during recovery.
- Every UE4SS original backup is verified before restoration.
- A failed migration leaves a valid 1.5.x data set and the user can relaunch the previous app version.

**Decision:** implement the durable journal and versioned migrations as explicit Phase 2 reliability work. This Phase 1 document records the current format and acceptance rules so the implementation can be built against stable requirements.
