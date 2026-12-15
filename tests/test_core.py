import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from abyss_core import AbyssManager, GamePaths, _normalize_github_update_url


class FakeResponse:
    def __init__(self, payload, url="https://api.github.com/repos/author/example/releases/latest"):
        self.payload = json.dumps(payload).encode("utf-8")
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def geturl(self):
        return self.url

    def read(self, limit=-1):
        return self.payload[:limit]


class AbyssCoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.manager = AbyssManager(root / "data")
        self.game_root = root / "game"
        self.game_dir = self.game_root / "Subnautica2"
        self.win64 = self.game_dir / "Binaries" / "Win64"
        self.win64.mkdir(parents=True)
        self.manager.game = GamePaths(
            root=self.game_root,
            game_dir=self.game_dir,
            win64=self.win64,
            executable=None,
        )

    def make_mod_folder(self, name, filename="Example.pak", manifest=None):
        folder = Path(self.temp.name) / name
        folder.mkdir()
        (folder / filename).write_bytes(b"mod payload")
        if manifest is not None:
            (folder / "abyss-mod.json").write_text(json.dumps(manifest), encoding="utf-8")
        return folder

    def make_ue4ss_zip(self, name, loader, runtime):
        path = Path(self.temp.name) / name
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("dwmapi.dll", loader)
            archive.writestr("ue4ss/UE4SS.dll", runtime)
        return path

    def test_manifest_metadata_is_saved_and_name_is_used(self):
        folder = self.make_mod_folder(
            "archive-folder",
            manifest={
                "name": "Friendly Mod Name",
                "version": "1.2.0",
                "author": "Example Author",
                "description": "A test mod.",
                "game_version": "EA-123",
                "update_url": "https://github.com/author/example",
            },
        )
        record = self.manager.install_mod(folder, enable_after=False)
        self.assertEqual(record["name"], "Friendly Mod Name")
        self.assertEqual(record["metadata"]["version"], "1.2.0")
        self.assertEqual(
            record["metadata"]["update_url"],
            "https://api.github.com/repos/author/example/releases/latest",
        )

    def test_unsafe_mod_update_url_is_not_saved_as_update_source(self):
        self.assertIsNone(_normalize_github_update_url("http://github.com/author/example"))
        self.assertIsNone(_normalize_github_update_url("https://example.com/author/example"))
        self.assertEqual(
            _normalize_github_update_url("https://github.com/author/example/releases"),
            "https://api.github.com/repos/author/example/releases/latest",
        )

    def test_existing_game_file_is_reported_as_conflict(self):
        destination = self.game_dir / "Content" / "Paks" / "~mods"
        destination.mkdir(parents=True)
        (destination / "Example.pak").write_bytes(b"game-owned file")
        record = self.manager.install_mod(self.make_mod_folder("new-mod"), enable_after=False)
        warnings = self.manager.mod_conflicts(record["id"])
        self.assertTrue(any("Destination already exists" in item for item in warnings))

    def test_active_mod_file_conflict_is_reported(self):
        first = self.manager.install_mod(self.make_mod_folder("first"), enable_after=False)
        self.manager.set_mod_enabled(first["id"], True)
        second = self.manager.install_mod(self.make_mod_folder("second"), enable_after=False)
        warnings = self.manager.mod_conflicts(second["id"])
        self.assertTrue(any("File conflict" in item for item in warnings))

    @patch("abyss_core.urllib.request.urlopen")
    def test_mod_update_check_reads_github_release_tag(self, urlopen):
        urlopen.return_value = FakeResponse({
            "tag_name": "v1.1.0",
            "html_url": "https://github.com/author/example/releases/tag/v1.1.0",
        })
        self.manager.mods = [{
            "id": "test123",
            "name": "Example",
            "metadata": {
                "version": "1.0.0",
                "update_url": "https://api.github.com/repos/author/example/releases/latest",
            },
        }]
        results = self.manager.check_mod_updates()
        self.assertEqual(len(results), 1)
        self.assertTrue(results[0]["available"])
        self.assertEqual(results[0]["latest"], "v1.1.0")

    def test_ue4ss_update_preserves_first_install_backup(self):
        original_dwmapi = self.win64 / "dwmapi.dll"
        original_dwmapi.write_bytes(b"original loader")
        original_runtime = self.win64 / "ue4ss" / "UE4SS.dll"
        original_runtime.parent.mkdir(parents=True)
        original_runtime.write_bytes(b"original runtime")

        first_package = self.make_ue4ss_zip("ue4ss-v1.zip", b"loader v1", b"runtime v1")
        self.manager.import_ue4ss_dependency(first_package)
        first_records = {
            item["relative"]: item for item in self.manager.dependencies["ue4ss"]["files"]
        }
        original_backup = first_records["dwmapi.dll"]["backup"]
        self.assertTrue(Path(original_backup).is_file())

        second_package = self.make_ue4ss_zip("ue4ss-v2.zip", b"loader v2", b"runtime v2")
        self.manager.import_ue4ss_dependency(second_package)
        second_records = {
            item["relative"]: item for item in self.manager.dependencies["ue4ss"]["files"]
        }
        self.assertEqual(second_records["dwmapi.dll"]["backup"], original_backup)
        self.assertEqual(original_dwmapi.read_bytes(), b"loader v2")
        self.assertEqual(original_runtime.read_bytes(), b"runtime v2")

        restored, warnings = self.manager.uninstall_ue4ss()
        self.assertEqual(warnings, [])
        self.assertEqual(restored, 2)
        self.assertEqual(original_dwmapi.read_bytes(), b"original loader")
        self.assertEqual(original_runtime.read_bytes(), b"original runtime")
        self.assertNotIn("ue4ss", self.manager.dependencies)

    def test_ue4ss_uninstall_keeps_changed_game_file_and_backup_record(self):
        package = self.make_ue4ss_zip("ue4ss-v1.zip", b"loader", b"runtime")
        self.manager.import_ue4ss_dependency(package)
        (self.win64 / "dwmapi.dll").write_bytes(b"changed by another tool")
        _restored, warnings = self.manager.uninstall_ue4ss()
        self.assertTrue(any("Left changed file untouched" in item for item in warnings))
        self.assertIn("ue4ss", self.manager.dependencies)
        self.assertEqual((self.win64 / "dwmapi.dll").read_bytes(), b"changed by another tool")


if __name__ == "__main__":
    unittest.main()
