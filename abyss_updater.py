from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from abyss_version import APP_VERSION
APP_EXE_NAME = "ABYSS.exe"
GITHUB_API = "https://api.github.com"
USER_AGENT = "ABYSS-Client-Updater/1.0"
MAX_UPDATE_BYTES = 250 * 1024 * 1024


class UpdateError(Exception):
    """A safe, user-facing update error."""


@dataclass(frozen=True)
class ReleaseInfo:
    repository: str
    version: str
    tag: str
    title: str
    notes: str
    release_url: str
    download_url: str
    asset_name: str
    asset_size: int
    sha256: str | None


def normalize_repository(value: str) -> str:
    """Accept owner/repo or a GitHub repository URL and return owner/repo."""
    raw = (value or "").strip()
    if not raw:
        raise UpdateError("Enter your GitHub repository as username/repository.")

    if raw.startswith(("https://", "http://")):
        parsed = urllib.parse.urlparse(raw)
        if parsed.scheme != "https" or parsed.netloc.lower() not in {"github.com", "www.github.com"}:
            raise UpdateError("Use an HTTPS github.com repository URL.")
        raw = parsed.path.strip("/")
    elif raw.lower().startswith("github.com/"):
        raw = raw.split("/", 1)[1]

    raw = raw.removesuffix(".git").strip("/")
    parts = raw.split("/")
    if len(parts) != 2 or not all(re.fullmatch(r"[A-Za-z0-9_.-]+", part or "") for part in parts):
        raise UpdateError("Repository must look like username/repository (or an HTTPS GitHub repository URL).")
    return f"{parts[0]}/{parts[1]}"


def _github_json(url: str) -> dict:
    request = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": USER_AGENT,
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read(5 * 1024 * 1024 + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError(
                "GitHub couldn't find a published stable release for this repository. "
                "Create a GitHub Release (not a draft or prerelease) and attach ABYSS.exe."
            ) from exc
        if exc.code == 403:
            raise UpdateError("GitHub temporarily rate-limited update checks. Try again later.") from exc
        raise UpdateError(f"GitHub returned HTTP {exc.code} while checking for updates.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise UpdateError(f"Couldn't connect to GitHub: {exc}") from exc

    if len(payload) > 5 * 1024 * 1024:
        raise UpdateError("GitHub returned an unexpectedly large release response.")
    try:
        return json.loads(payload.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UpdateError("GitHub returned release information that couldn't be read.") from exc


def _download_small_text(url: str, max_bytes: int = 1024 * 1024) -> str | None:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            data = response.read(max_bytes + 1)
    except (urllib.error.URLError, TimeoutError, OSError):
        return None
    if len(data) > max_bytes:
        return None
    return data.decode("utf-8", errors="replace")


def _checksum_from_text(text: str, filename: str) -> str | None:
    escaped = re.escape(filename)
    patterns = (
        rf"(?im)^\s*([a-f0-9]{{64}})\s+\*?{escaped}\s*$",
        rf"(?im)^\s*SHA256\s*\(\s*{escaped}\s*\)\s*=\s*([a-f0-9]{{64}})\s*$",
    )
    for pattern in patterns:
        match = re.search(pattern, text)
        if match:
            return match.group(1).lower()
    return None


def _version_parts(value: str) -> tuple[tuple[int, int, int], tuple[str, ...] | None]:
    match = re.fullmatch(
        r"[vV]?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?",
        (value or "").strip(),
    )
    if not match:
        raise UpdateError(
            f"Version '{value}' isn't in the expected format. Use versions such as v1.0.1 or v1.1.0-rc.1."
        )
    prerelease = tuple(match.group(4).split(".")) if match.group(4) else None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3))), prerelease


def is_newer_version(candidate: str, installed: str = APP_VERSION) -> bool:
    candidate_core, candidate_pre = _version_parts(candidate)
    installed_core, installed_pre = _version_parts(installed)
    if candidate_core != installed_core:
        return candidate_core > installed_core
    if candidate_pre is None:
        return installed_pre is not None
    if installed_pre is None:
        return False

    # SemVer prerelease ordering: numeric identifiers sort before text identifiers.
    for left, right in zip(candidate_pre, installed_pre):
        if left == right:
            continue
        left_num = left.isdigit()
        right_num = right.isdigit()
        if left_num and right_num:
            return int(left) > int(right)
        if left_num != right_num:
            return left_num is False
        return left > right
    return len(candidate_pre) > len(installed_pre)


def get_latest_release(repository: str) -> ReleaseInfo:
    repo = normalize_repository(repository)
    owner, name = repo.split("/", 1)
    api_url = f"{GITHUB_API}/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(name)}/releases/latest"
    payload = _github_json(api_url)

    tag = str(payload.get("tag_name") or "").strip()
    version = tag.lstrip("vV")
    _version_parts(tag)

    assets = payload.get("assets")
    if not isinstance(assets, list):
        raise UpdateError("The GitHub release doesn't contain a valid asset list.")

    exe_asset = next(
        (item for item in assets if str(item.get("name", "")).lower() == APP_EXE_NAME.lower()),
        None,
    )
    if not exe_asset:
        raise UpdateError(
            f"The latest GitHub release doesn't include {APP_EXE_NAME}. "
            f"Attach a Windows build named exactly {APP_EXE_NAME}."
        )

    download_url = str(exe_asset.get("browser_download_url") or "")
    parsed_download = urllib.parse.urlparse(download_url)
    if parsed_download.scheme != "https" or parsed_download.netloc.lower() != "github.com":
        raise UpdateError("The release EXE download link isn't a trusted GitHub HTTPS link.")

    asset_size = int(exe_asset.get("size") or 0)
    if asset_size <= 0 or asset_size > MAX_UPDATE_BYTES:
        raise UpdateError("The release EXE has an invalid size or exceeds the 250 MB update limit.")

    checksum = None
    digest_field = str(exe_asset.get("digest") or "")
    digest_match = re.fullmatch(r"sha256:([a-fA-F0-9]{64})", digest_field)
    if digest_match:
        checksum = digest_match.group(1).lower()
    else:
        sums_asset = next(
            (item for item in assets if str(item.get("name", "")).lower() in {"sha256sums.txt", "sha256sum.txt"}),
            None,
        )
        if sums_asset:
            sums_url = str(sums_asset.get("browser_download_url") or "")
            sums_parsed = urllib.parse.urlparse(sums_url)
            if sums_parsed.scheme == "https" and sums_parsed.netloc.lower() == "github.com":
                sums_text = _download_small_text(sums_url)
                if sums_text:
                    checksum = _checksum_from_text(sums_text, APP_EXE_NAME)

    release_url = str(payload.get("html_url") or f"https://github.com/{repo}/releases/latest")
    release_parsed = urllib.parse.urlparse(release_url)
    if release_parsed.scheme != "https" or release_parsed.netloc.lower() != "github.com":
        release_url = f"https://github.com/{repo}/releases/latest"

    return ReleaseInfo(
        repository=repo,
        version=version,
        tag=tag,
        title=str(payload.get("name") or f"ABYSS CLIENT {tag}"),
        notes=str(payload.get("body") or ""),
        release_url=release_url,
        download_url=download_url,
        asset_name=APP_EXE_NAME,
        asset_size=asset_size,
        sha256=checksum,
    )


def download_update(release: ReleaseInfo, data_dir: Path) -> Path:
    if not release.sha256:
        raise UpdateError(
            "This release doesn't provide a SHA-256 checksum for ABYSS.exe. "
            "For safety, automatic installation is blocked. Add a SHA256SUMS.txt release asset and try again."
        )

    updates_dir = Path(data_dir) / "Updates"
    updates_dir.mkdir(parents=True, exist_ok=True)
    destination = updates_dir / f"ABYSS-{release.version}-download.exe"
    temporary = destination.with_suffix(destination.suffix + ".part")
    request = urllib.request.Request(release.download_url, headers={"User-Agent": USER_AGENT})
    digest = hashlib.sha256()
    written = 0

    try:
        with urllib.request.urlopen(request, timeout=45) as response, temporary.open("wb") as output:
            final_url = urllib.parse.urlparse(response.geturl())
            final_host = (final_url.hostname or "").lower()
            if final_url.scheme != "https" or not (
                final_host == "github.com" or final_host.endswith(".githubusercontent.com")
            ):
                raise UpdateError("GitHub redirected the download to an unexpected address.")
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > MAX_UPDATE_BYTES:
                    raise UpdateError("The downloaded update exceeds the 250 MB safety limit.")
                digest.update(chunk)
                output.write(chunk)
    except UpdateError:
        temporary.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        temporary.unlink(missing_ok=True)
        raise UpdateError(f"The update download failed: {exc}") from exc

    if written != release.asset_size:
        temporary.unlink(missing_ok=True)
        raise UpdateError(
            "The downloaded EXE size doesn't match the GitHub release metadata. Nothing was installed."
        )

    actual_hash = digest.hexdigest()
    if actual_hash.lower() != release.sha256.lower():
        temporary.unlink(missing_ok=True)
        raise UpdateError(
            "The downloaded EXE failed its SHA-256 check. Nothing was installed. "
            "The release file may be incomplete or have changed."
        )

    try:
        with temporary.open("rb") as stream:
            if stream.read(2) != b"MZ":
                raise UpdateError("The downloaded file doesn't look like a Windows executable.")
        temporary.replace(destination)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return destination


def _powershell_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def _resolve_update_paths(downloaded_exe: Path, current_exe: Path, data_dir: Path) -> tuple[Path, Path]:
    """Resolve the running app and downloaded update, including safe fallbacks."""
    target_candidates = [Path(current_exe)]
    if getattr(sys, "frozen", False):
        target_candidates.append(Path(sys.executable))
        if getattr(sys, "argv", None) and sys.argv[0] and Path(sys.argv[0]).suffix.lower() == ".exe":
            target_candidates.append(Path(sys.argv[0]))

    target = None
    attempted_targets: list[str] = []
    seen_targets: set[str] = set()
    for candidate in target_candidates:
        try:
            resolved = candidate.expanduser().resolve()
        except OSError:
            continue
        key = str(resolved).casefold()
        if key in seen_targets:
            continue
        seen_targets.add(key)
        attempted_targets.append(str(resolved))
        if resolved.is_file():
            target = resolved
            break

    updates_dir = Path(data_dir).expanduser().resolve() / "Updates"
    source_candidates = [Path(downloaded_exe)]
    if updates_dir.is_dir():
        try:
            source_candidates.extend(
                sorted(
                    updates_dir.glob("ABYSS-*-download.exe"),
                    key=lambda item: item.stat().st_mtime,
                    reverse=True,
                )
            )
        except OSError:
            pass

    source = None
    attempted_sources: list[str] = []
    seen_sources: set[str] = set()
    for candidate in source_candidates:
        try:
            resolved = candidate.expanduser().resolve()
        except OSError:
            continue
        key = str(resolved).casefold()
        if key in seen_sources:
            continue
        seen_sources.add(key)
        attempted_sources.append(str(resolved))
        if resolved.is_file():
            try:
                with resolved.open("rb") as stream:
                    if stream.read(2) == b"MZ":
                        source = resolved
                        break
            except OSError:
                continue

    if target is None or source is None:
        parts = []
        if target is None:
            parts.append(
                "Running ABYSS executable not found. Checked:\n- " +
                ("\n- ".join(attempted_targets) if attempted_targets else str(current_exe))
            )
        if source is None:
            parts.append(
                "Downloaded update not found or not a valid Windows EXE. Checked:\n- " +
                ("\n- ".join(attempted_sources) if attempted_sources else str(downloaded_exe))
            )
            parts.append(f"Update download folder: {updates_dir}")
        raise UpdateError("\n\n".join(parts))

    if target == source:
        raise UpdateError("The downloaded update path unexpectedly matches the running application.")
    return target, source


def _build_update_installer_script(
    target_exe: Path,
    new_exe: Path,
    staged_exe: Path,
    backup_exe: Path,
    log_path: Path,
    helper_ready_marker: Path,
    startup_ready_marker: Path,
    old_process_id: int,
    startup_timeout_seconds: int = 40,
) -> str:
    """Build a PowerShell handoff that rolls back unless the new UI signals ready."""
    target_dir = target_exe.parent
    return f"""$ErrorActionPreference = 'Stop'
$TargetExe = {_powershell_literal(str(target_exe))}
$NewExe = {_powershell_literal(str(new_exe))}
$StagedExe = {_powershell_literal(str(staged_exe))}
$BackupExe = {_powershell_literal(str(backup_exe))}
$TargetDirectory = {_powershell_literal(str(target_dir))}
$LogPath = {_powershell_literal(str(log_path))}
$HelperReadyMarker = {_powershell_literal(str(helper_ready_marker))}
$StartupReadyMarker = {_powershell_literal(str(startup_ready_marker))}
$OldProcessId = {int(old_process_id)}
$StartupTimeoutSeconds = {int(startup_timeout_seconds)}

function Write-UpdateLog([string]$Message) {{
    Add-Content -LiteralPath $LogPath -Value ((Get-Date -Format o) + '  ' + $Message)
}}

function Start-AbyssNewInstance([string]$ExecutablePath) {{
    # The helper inherited the old one-file app's PyInstaller environment.
    # Force a completely new extraction directory before launching either the
    # replacement or the rollback copy; otherwise the old process can delete
    # the new process's shared _MEI directory when it exits.
    $HadPreviousResetValue = Test-Path Env:PYINSTALLER_RESET_ENVIRONMENT
    $PreviousResetValue = $env:PYINSTALLER_RESET_ENVIRONMENT
    $env:PYINSTALLER_RESET_ENVIRONMENT = '1'
    try {{
        $StartedProcess = Start-Process -FilePath $ExecutablePath -WorkingDirectory $TargetDirectory -PassThru
        return $StartedProcess
    }} finally {{
        if ($HadPreviousResetValue) {{
            $env:PYINSTALLER_RESET_ENVIRONMENT = $PreviousResetValue
        }} else {{
            Remove-Item Env:PYINSTALLER_RESET_ENVIRONMENT -ErrorAction SilentlyContinue
        }}
    }}
}}

$MovedOld = $false
$NewProcess = $null
try {{
    Set-Content -LiteralPath $HelperReadyMarker -Value 'started' -Encoding ascii
    Write-UpdateLog 'Installer helper started; waiting for the old ABYSS process to close.'
    $Deadline = (Get-Date).AddMinutes(2)
    while (Get-Process -Id $OldProcessId -ErrorAction SilentlyContinue) {{
        if ((Get-Date) -ge $Deadline) {{
            throw 'ABYSS did not close in time.'
        }}
        Start-Sleep -Milliseconds 400
    }}

    if (-not (Test-Path -LiteralPath $NewExe -PathType Leaf)) {{
        throw "The downloaded update file is missing: $NewExe"
    }}
    if (-not (Test-Path -LiteralPath $TargetDirectory -PathType Container)) {{
        throw "The application folder is missing: $TargetDirectory"
    }}

    # Stage beside the running app so replacement remains on the same volume.
    Copy-Item -LiteralPath $NewExe -Destination $StagedExe -Force
    $DownloadedLength = (Get-Item -LiteralPath $NewExe).Length
    $StagedLength = (Get-Item -LiteralPath $StagedExe).Length
    if ($DownloadedLength -ne $StagedLength) {{
        throw 'The staged update size did not match the downloaded file.'
    }}
    $DownloadedHash = (Get-FileHash -LiteralPath $NewExe -Algorithm SHA256).Hash
    $StagedHash = (Get-FileHash -LiteralPath $StagedExe -Algorithm SHA256).Hash
    if ($DownloadedHash -ne $StagedHash) {{
        throw 'The staged update failed its SHA-256 verification.'
    }}

    # Clear a marker from any earlier successful app launch.
    Remove-Item -LiteralPath $StartupReadyMarker -Force -ErrorAction SilentlyContinue
    if (Test-Path -LiteralPath $BackupExe) {{
        Remove-Item -LiteralPath $BackupExe -Force
    }}
    Move-Item -LiteralPath $TargetExe -Destination $BackupExe -Force
    $MovedOld = $true
    Move-Item -LiteralPath $StagedExe -Destination $TargetExe -Force

    Write-UpdateLog 'New ABYSS executable installed; waiting for its startup-ready signal.'
    $NewProcess = Start-AbyssNewInstance $TargetExe
    $StartupDeadline = (Get-Date).AddSeconds($StartupTimeoutSeconds)
    while (-not (Test-Path -LiteralPath $StartupReadyMarker -PathType Leaf)) {{
        $NewProcess.Refresh()
        if ($NewProcess.HasExited) {{
            throw "The new ABYSS process exited before startup completed (exit code $($NewProcess.ExitCode))."
        }}
        if ((Get-Date) -ge $StartupDeadline) {{
            throw "The new ABYSS build did not confirm startup within $StartupTimeoutSeconds seconds."
        }}
        Start-Sleep -Milliseconds 300
    }}
    Write-UpdateLog 'New ABYSS build confirmed that Python loaded and the UI initialized.'
    Write-UpdateLog 'Update handoff completed successfully.'
}} catch {{
    Write-UpdateLog ('Update failed: ' + $_.Exception.Message)
    if ($MovedOld -and (Test-Path -LiteralPath $BackupExe -PathType Leaf)) {{
        try {{
            # Close the failed new process tree before restoring the previous EXE.
            if ($NewProcess) {{
                try {{
                    $NewProcess.Refresh()
                    if (-not $NewProcess.HasExited) {{
                        $Taskkill = Join-Path $env:SystemRoot 'System32\\taskkill.exe'
                        & $Taskkill /PID $NewProcess.Id /T /F *> $null
                        Start-Sleep -Milliseconds 800
                    }}
                }} catch {{
                    Write-UpdateLog ('Could not stop the failed new process cleanly: ' + $_.Exception.Message)
                }}
            }}
            if (Test-Path -LiteralPath $TargetExe) {{
                Remove-Item -LiteralPath $TargetExe -Force
            }}
            Move-Item -LiteralPath $BackupExe -Destination $TargetExe -Force
            Write-UpdateLog 'The previous executable was restored.'
            Start-AbyssNewInstance $TargetExe | Out-Null
            Write-UpdateLog 'The previous ABYSS version was relaunched.'
        }} catch {{
            Write-UpdateLog ('Could not automatically restore/relaunch the previous executable: ' + $_.Exception.Message)
        }}
    }}
    exit 1
}}
"""

def start_self_update(downloaded_exe: Path, current_exe: Path, data_dir: Path) -> None:
    """Launch and verify a detached Windows helper before closing the app."""
    if os.name != "nt":
        raise UpdateError("One-click EXE replacement is only supported on Windows.")
    if not getattr(sys, "frozen", False):
        raise UpdateError("Run the packaged ABYSS.exe to use one-click self-updates.")

    target, source = _resolve_update_paths(downloaded_exe, current_exe, data_dir)

    script_dir = Path(data_dir) / "Updates"
    script_dir.mkdir(parents=True, exist_ok=True)
    script_path = script_dir / "install-abyss-update.ps1"
    backup = target.with_name(target.name + ".previous")
    staged = target.with_name(target.stem + ".update-staging.exe")
    log_path = script_dir / "install.log"
    ready_marker = script_dir / "install-started.txt"
    launcher_log = script_dir / "install-launcher.log"
    ready_marker.unlink(missing_ok=True)
    launcher_log.write_text("ABYSS updater: starting Windows installer helper.\n", encoding="utf-8")

    startup_ready_marker = script_dir / "startup-ok.txt"
    script = _build_update_installer_script(
        target_exe=target,
        new_exe=source,
        staged_exe=staged,
        backup_exe=backup,
        log_path=log_path,
        helper_ready_marker=ready_marker,
        startup_ready_marker=startup_ready_marker,
        old_process_id=os.getpid(),
    )

    script_path.write_text(script, encoding="utf-8")

    powershell = (
        Path(os.environ.get("SystemRoot", r"C:\Windows"))
        / "System32"
        / "WindowsPowerShell"
        / "v1.0"
        / "powershell.exe"
    )
    if not powershell.is_file():
        raise UpdateError("Windows PowerShell could not be found, so the update was not started.")

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000) | getattr(
        subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
    )
    try:
        with launcher_log.open("ab") as launcher_stream:
            process = subprocess.Popen(
                [
                    str(powershell),
                    "-NoLogo",
                    "-NoProfile",
                    "-NonInteractive",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(script_path),
                ],
                stdin=subprocess.DEVNULL,
                stdout=launcher_stream,
                stderr=subprocess.STDOUT,
                close_fds=True,
                creationflags=creation_flags,
                cwd=str(script_dir),
            )
    except OSError as exc:
        raise UpdateError(f"Couldn't start the Windows update helper: {exc}") from exc

    # Do not close the app until PowerShell has actually begun executing the
    # script. This catches launch and parse errors while the UI is still open.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if ready_marker.is_file():
            return
        if process.poll() is not None:
            break
        time.sleep(0.1)

    if process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()

    details = launcher_log.read_text(encoding="utf-8", errors="replace").strip()
    if len(details) > 1200:
        details = details[-1200:]
    message = (
        "Windows started the update helper, but it did not initialize. "
        "ABYSS has been left open and the old app has not been replaced."
    )
    if details:
        message += f"\n\nInstaller details:\n{details}"
    message += f"\n\nDiagnostic log: {launcher_log}"
    raise UpdateError(message)
