# ABYSS CLIENT GitHub publish steps

The v1.2.0 publisher clones `BLOO54/ABYSS-CLIENT` into `%USERPROFILE%\Downloads\ABYSS-CLIENT-v1.2.0-publish-repo` if needed, then pushes the redesigned app source and build workflow to `main`.

Run `Launch-Publisher.bat` from the extracted package. Git for Windows and GitHub authentication are required. The workflow listens for changes to app source, branding assets, tests, builder files, and its own YAML definition on `main`. It runs updater tests, builds the Windows executable with the new icon, generates `SHA256SUMS.txt`, and publishes the v1.2.0 GitHub Release.

Watch the run at https://github.com/BLOO54/ABYSS-CLIENT/actions. The app updater requires a public GitHub repository and release assets named exactly `ABYSS.exe` and `SHA256SUMS.txt`.
