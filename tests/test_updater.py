import unittest
from unittest.mock import patch

from abyss_updater import (
    UpdateError,
    _checksum_from_text,
    _powershell_literal,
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
