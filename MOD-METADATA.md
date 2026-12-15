# Optional mod metadata

ABYSS can read an optional `abyss-mod.json` file from the top level of a mod archive or extracted mod folder. The file is limited to 64 KB and is only used to display publisher-supplied details and check for a newer GitHub release. A mod does not need this file to install.

Example:

```json
{
  "name": "Example Mod",
  "version": "1.0.0",
  "author": "Mod Author",
  "description": "A short description of the mod.",
  "game_version": "Early Access build 12345",
  "homepage": "https://github.com/example/example-mod",
  "update_url": "https://github.com/example/example-mod"
}
```

Supported fields:

- `name`: display name (up to 80 characters).
- `version`: installed version label (up to 40 characters).
- `author`: creator or team (up to 80 characters).
- `description`: brief description (up to 500 characters).
- `game_version`: publisher-declared compatible game version. ABYSS displays this as an advisory; it does not claim to know the live game build.
- `homepage`: informational project link (up to 300 characters).
- `update_url`: HTTPS GitHub project URL or GitHub API release URL. ABYSS converts it to the project's `releases/latest` API endpoint and checks the latest tag. Only GitHub HTTPS endpoints are accepted.

Update checks are informational only: ABYSS reports whether the published release tag is newer than the installed version and can open the release page. It does not download or replace mod files automatically. The author must publish a stable semantic version such as `v1.1.0` for reliable comparisons. Mods without this metadata show as not configured for automatic update checks.

ABYSS validates file ownership and hashes before enabling, disabling, or restoring managed files. A metadata file cannot grant a mod permission to overwrite files owned by another mod or by the game.
