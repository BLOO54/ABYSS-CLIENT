import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from abyss_updater import (
    UpdateError,
    _build_update_installer_script,
    _checksum_from_text,
    _powershell_literal,
    _resolve_update_paths,
    get_latest_release,
    is_newer_version,
    normalize_repository,
)


class RepositoryTests(unittest.TestCase):
    def test_owner_repo(self):
        self.assertEqual(normalize_repository("my-user/abyss-client"), "my-user/abyss-client")

    def test_github_url(self):
        self.assertEqual(
            normalize_repository("https://github.com/my-user/abyss-client.git"),
            "my-user/abyss-client",
        )

    def test_rejects_other_host(self):
        with self.assertRaises(UpdateError):
            normalize_repository("https://example.com/user/repo")

    def test_rejects_extra_path(self):
        with self.assertRaises(UpdateError):
            normalize_repository("user/repo/releases")


class VersionTests(unittest.TestCase):
    def test_stable_release_is_newer(self):
        self.assertTrue(is_newer_version("v1.1.1", "1.1.0"))

    def test_same_version_is_not_newer(self):
        self.assertFalse(is_newer_version("v1.1.0", "1.1.0"))

    def test_next_patch_release_is_newer(self):
        self.assertTrue(is_newer_version("v1.2.1", "1.2.0"))

    def test_older_version_is_not_newer(self):
        self.assertFalse(is_newer_version("v1.0.9", "1.1.0"))

    def test_stable_is_newer_than_prerelease(self):
        self.assertTrue(is_newer_version("v1.1.0", "1.1.0-rc.2"))

    def test_prerelease_does_not_beat_same_stable(self):
        self.assertFalse(is_newer_version("v1.1.0-rc.3", "1.1.0"))

    def test_prerelease_numeric_order(self):
        self.assertTrue(is_newer_version("v1.1.0-rc.10", "1.1.0-rc.2"))


class UpdatePathTests(unittest.TestCase):
    def test_resolves_explicit_download_and_running_exe(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            current = root / "ABYSS.exe"
            download = root / "Updates" / "ABYSS-1.4.0-download.exe"
            current.write_bytes(b"MZcurrent")
            download.parent.mkdir()
            download.write_bytes(b"MZupdated")
            target, source = _resolve_update_paths(download, current, root)
            self.assertEqual(target, current.resolve())
            self.assertEqual(source, download.resolve())

    def test_finds_download_in_updates_folder_when_argument_is_stale(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            current = root / "ABYSS.exe"
            updates = root / "Updates"
            current.write_bytes(b"MZcurrent")
            updates.mkdir()
            recovered = updates / "ABYSS-1.4.0-download.exe"
            recovered.write_bytes(b"MZupdated")
            target, source = _resolve_update_paths(
                updates / "missing-download.exe", current, root
            )
            self.assertEqual(target, current.resolve())
            self.assertEqual(source, recovered.resolve())

    def test_reports_separately_which_paths_are_missing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with self.assertRaises(UpdateError) as caught:
                _resolve_update_paths(
                    root / "Updates" / "missing.exe",
                    root / "missing-current.exe",
                    root,
                )
            self.assertIn("Running ABYSS executable not found", str(caught.exception))
            self.assertIn("Downloaded update not found", str(caught.exception))


class UpdateStartupRollbackTests(unittest.TestCase):
    def test_installer_waits_for_startup_marker_before_accepting_update(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script = _build_update_installer_script(
                target_exe=root / "ABYSS.exe",
                new_exe=root / "Updates" / "new.exe",
                staged_exe=root / "ABYSS.update-staging.exe",
                backup_exe=root / "ABYSS.exe.previous",
                log_path=root / "Updates" / "install.log",
                helper_ready_marker=root / "Updates" / "install-started.txt",
                startup_ready_marker=root / "Updates" / "startup-ok.txt",
                old_process_id=1234,
            )
        self.assertIn("startup-ok.txt", script)
        self.assertIn("StartupDeadline", script)
        self.assertIn("NewProcess.HasExited", script)
        self.assertIn("WorkingDirectory", script)
        self.assertIn("function Start-AbyssNewInstance", script)
        self.assertIn("$env:PYINSTALLER_RESET_ENVIRONMENT = '1'", script)
        self.assertEqual(script.count("Start-AbyssNewInstance $TargetExe"), 2)

    def test_installer_restores_and_relaunches_old_executable_on_failure(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            script = _build_update_installer_script(
                root / "ABYSS.exe",
                root / "new.exe",
                root / "staged.exe",
                root / "ABYSS.exe.previous",
                root / "install.log",
                root / "helper-ready.txt",
                root / "startup-ok.txt",
                4567,
            )
        self.assertIn("Move-Item -LiteralPath $BackupExe -Destination $TargetExe -Force", script)
        self.assertIn("The previous ABYSS version was relaunched.", script)
        self.assertIn("taskkill.exe", script)


class ReleaseParsingTests(unittest.TestCase):
    def test_checksum_line(self):
        text = "0123456789abcdef" * 4 + "  ABYSS.exe\n"
        self.assertEqual(_checksum_from_text(text, "ABYSS.exe"), ("0123456789abcdef" * 4))

    def test_powershell_literal_escapes_single_quotes(self):
        self.assertEqual(_powershell_literal("C:\\Users\\O'Neil"), "'C:\\Users\\O''Neil'")

    @patch("abyss_updater._github_json")
    def test_latest_release_reads_asset_digest(self, github_json):
        github_json.return_value = {
            "tag_name": "v1.2.0",
            "name": "ABYSS CLIENT 1.2.0",
            "body": "Bug fixes",
            "html_url": "https://github.com/example/abyss/releases/tag/v1.2.0",
            "assets": [{
                "name": "ABYSS.exe",
                "browser_download_url": "https://github.com/example/abyss/releases/download/v1.2.0/ABYSS.exe",
                "size": 123456,
                "digest": "sha256:" + "a" * 64,
            }],
        }
        release = get_latest_release("example/abyss")
        self.assertEqual(release.version, "1.2.0")
        self.assertEqual(release.sha256, "a" * 64)
        self.assertEqual(release.asset_name, "ABYSS.exe")


if __name__ == "__main__":
    unittest.main()
