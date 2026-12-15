# ABYSS CLIENT v1.2.0 — Visual Refresh

This package contains the redesigned ABYSS CLIENT source, updated branding, and a publisher that clones your existing GitHub repository before pushing the v1.2.0 source.

## Publish v1.2.0

1. Download and **extract** `ABYSS-CLIENT-v1.2.0-PUBLISH-FIXED.zip`.
2. Open the extracted `ABYSS-CLIENT-v1.2.0-PUBLISH` folder.
3. Double-click `Launch-Publisher.bat`.
4. The publisher uses Git for Windows to clone `https://github.com/BLOO54/ABYSS-CLIENT.git`, copy the refreshed source into it, commit, and push `main`.
5. GitHub Actions then runs the updater tests, builds `ABYSS.exe` with the new icon, generates `SHA256SUMS.txt`, and publishes the v1.2.0 release.

Git for Windows is required. Install it from https://git-scm.com/download/win if the publisher reports that `git` is not found. On the first push, Git Credential Manager may ask you to sign in to GitHub as `BLOO54`.

The script uses a dedicated folder at `%USERPROFILE%\Downloads\ABYSS-CLIENT-v1.2.0-publish-repo`. It does not delete any existing folders or modify your installed ABYSS application. The Spotify mod is not included in this update.

## Manual publisher

You can also run `Publish-ABYSS-v1.2.0-FIXED.ps1` from PowerShell in this extracted folder.
