# Publish ABYSS CLIENT updates on GitHub

This project is prepared for a **public GitHub repository**. The in-app updater reads the latest stable GitHub Release and expects these exact release assets:

- `ABYSS.exe`
- `SHA256SUMS.txt` containing a line like `<64-character SHA-256>  ABYSS.exe`

The GitHub Actions workflow at `.github/workflows/release.yml` builds the Windows executable, runs the updater tests, generates the checksum, and publishes both assets to a stable release.

## Create the repository

1. On GitHub, create a new repository named `ABYSS-CLIENT` (or another name you prefer).
2. Set it to **Public**. The updater uses GitHub's public releases API and does not sign in to GitHub.
3. Upload the contents of this project folder to the repository's `main` branch. Include the hidden `.github` folder and its `workflows/release.yml` file.
4. Open the repository's **Actions** tab and enable GitHub Actions if GitHub asks.

## Publish the first release

1. In **Actions**, open **Build and publish ABYSS CLIENT**.
2. Choose **Run workflow**.
3. Enter `1.1.0` as the version for the first updater-enabled release.
4. Run the workflow and wait for it to finish successfully.
5. Open **Releases** and confirm the `v1.1.0` release contains `ABYSS.exe` and `SHA256SUMS.txt`.
6. In ABYSS CLIENT, choose **CHECK FOR UPDATES** and enter your repository as `YOUR-GITHUB-USERNAME/ABYSS-CLIENT`.

The first `v1.1.0` release matches the installed v1.1.0 client, so the app should report that it is up to date. This confirms the repository is configured correctly.

## Publish future updates

For a normal new release, open **Actions → Build and publish ABYSS CLIENT → Run workflow** and enter a higher stable version, such as `1.1.1`. The workflow writes that version into the build, compiles the EXE, creates or updates the matching GitHub Release, and uploads the EXE plus checksum.

Alternatively, pushing a stable tag such as `v1.1.1` starts the same workflow. Tags containing a hyphen (for example `v1.2.0-rc.1`) are skipped so prereleases are not published as stable updates.

Do not create a draft release manually before running the workflow. Let the workflow create and publish the release.

## Important

- Keep the repository public so the updater can check releases without GitHub credentials.
- Do not rename the release executable; it must be exactly `ABYSS.exe`.
- Keep `SHA256SUMS.txt` in the release. ABYSS verifies the downloaded EXE against this checksum before it attempts installation.
- The GitHub updater updates ABYSS CLIENT itself. It does not install or update the future Spotify game mod.
