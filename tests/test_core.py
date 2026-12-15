import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from abyss_core import AbyssManager, GamePaths, AbyssError, launch_game, _normalize_github_update_url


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
        destination = self.game_dir / "Content" / "Paks"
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


    def test_normal_pak_bundle_files_install_directly_into_content_paks(self):
        package = Path(self.temp.name) / "wrapped-pak-bundle"
        (package / "SomeDownloadFolder").mkdir(parents=True)
        for filename in ("OceanMod.pak", "OceanMod.ucas", "OceanMod.utoc", "OceanMod.sig"):
            (package / "SomeDownloadFolder" / filename).write_bytes(filename.encode())
        record = self.manager.install_mod(package, enable_after=False)

        self.assertEqual(record["type"], "PAK")
        targets = {item["relative"] for item in record["files"]}
        self.assertEqual(targets, {"OceanMod.pak", "OceanMod.ucas", "OceanMod.utoc", "OceanMod.sig"})
        self.manager.set_mod_enabled(record["id"], True)
        for filename in targets:
            self.assertTrue((self.game_dir / "Content" / "Paks" / filename).is_file())

    def test_logicmods_package_keeps_logicmods_target_folder(self):
        package = Path(self.temp.name) / "logicmods-package"
        nested = package / "LogicMods" / "ExampleLogicMod"
        nested.mkdir(parents=True)
        (nested / "ExampleLogicMod.pak").write_bytes(b"logic mod")
        record = self.manager.install_mod(package, enable_after=False)

        self.assertEqual(record["files"][0]["target"], "logicmod")
        self.assertEqual(record["files"][0]["relative"], "ExampleLogicMod/ExampleLogicMod.pak")
        from abyss_core import AbyssError
        self.assertFalse(record["enabled"])
        self.assertTrue(any("requires Subnautica 2 UE4SS" in warning for warning in self.manager.inspect_mod(record["id"])))
        self.assertTrue(any("requires Subnautica 2 UE4SS" in warning for warning in self.manager.mod_conflicts(record["id"])))
        with self.assertRaises(AbyssError):
            self.manager.set_mod_enabled(record["id"], True)
        package = self.make_ue4ss_zip("logicmods-ue4ss.zip", b"loader", b"runtime")
        self.manager.import_ue4ss_dependency(package)
        self.manager.set_mod_enabled(record["id"], True)
        expected = self.game_dir / "Content" / "Paks" / "LogicMods" / "ExampleLogicMod" / "ExampleLogicMod.pak"
        self.assertEqual(expected.read_bytes(), b"logic mod")
        with self.assertRaises(AbyssError):
            self.manager.uninstall_ue4ss()
        self.manager.set_mod_enabled(record["id"], False)
        restored, warnings = self.manager.uninstall_ue4ss()
        self.assertEqual(warnings, [])
        self.assertEqual(restored, 0)  # This fixture had no pre-existing game files to restore.
        self.assertFalse((self.win64 / "dwmapi.dll").exists())
        self.assertFalse((self.win64 / "ue4ss" / "UE4SS.dll").exists())
        self.assertNotIn("ue4ss", self.manager.dependencies)

    def test_unsafe_windows_path_components_are_rejected(self):
        from abyss_core import safe_relative, AbyssError
        for value in ("../outside.dll", "folder:stream.dll", "CON.txt", "badname. ", "nul/file.dll"):
            with self.subTest(value=value), self.assertRaises(AbyssError):
                safe_relative(value)

    def test_zip_case_colliding_paths_are_rejected_before_extract(self):
        from abyss_core import extract_archive, AbyssError
        archive_path = Path(self.temp.name) / "case-collision.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("Mods/Test.pak", b"first")
            archive.writestr("mods/test.PAK", b"second")
        destination = Path(self.temp.name) / "case-collision-out"
        destination.mkdir()
        with self.assertRaises(AbyssError):
            extract_archive(archive_path, destination)
        self.assertEqual(list(destination.iterdir()), [])

    def test_zip_file_directory_collision_is_rejected(self):
        from abyss_core import extract_archive, AbyssError
        archive_path = Path(self.temp.name) / "file-directory-collision.zip"
        with zipfile.ZipFile(archive_path, "w") as archive:
            archive.writestr("Mods", b"file")
            archive.writestr("Mods/Plugin.pak", b"child")
        destination = Path(self.temp.name) / "file-directory-collision-out"
        destination.mkdir()
        with self.assertRaises(AbyssError):
            extract_archive(archive_path, destination)
        self.assertEqual(list(destination.iterdir()), [])

    def test_failed_enable_rolls_back_installed_files_and_enabled_state(self):
        record = self.manager.install_mod(self.make_mod_folder("save-failure"), enable_after=False)
        with patch.object(self.manager, "save", side_effect=OSError("simulated settings write failure")):
            with self.assertRaises(OSError):
                self.manager.set_mod_enabled(record["id"], True)

        self.assertFalse(next(m for m in self.manager.mods if m["id"] == record["id"])["enabled"])
        self.assertFalse((self.game_dir / "Content" / "Paks" / "Example.pak").exists())

    def test_steam_inner_install_layout_is_detected(self):
        root = Path(self.temp.name) / "Steam" / "steamapps" / "common" / "Subnautica2"
        game_dir = root / "Subnautica2"
        (game_dir / "Content" / "Paks").mkdir(parents=True)
        binary = game_dir / "Binaries" / "Win64"
        binary.mkdir(parents=True)
        (binary / "Subnautica2.exe").write_bytes(b"exe")
        from abyss_core import resolve_game_paths
        paths = resolve_game_paths(root)
        self.assertEqual(paths.game_dir, game_dir.resolve())
        self.assertEqual(paths.win64, binary.resolve())
        self.assertEqual(paths.executable, (binary / "Subnautica2.exe").resolve())

    def test_xbox_wingdk_layout_is_detected_from_outer_folder(self):
        root = Path(self.temp.name) / "XboxGames" / "Subnautica 2"
        game_dir = root / "Content" / "Subnautica2"
        (game_dir / "Content" / "Paks").mkdir(parents=True)
        binary = game_dir / "Binaries" / "WinGDK"
        binary.mkdir(parents=True)
        from abyss_core import resolve_game_paths
        paths = resolve_game_paths(root)
        self.assertEqual(paths.game_dir, game_dir.resolve())
        self.assertEqual(paths.win64, binary.resolve())
        self.assertIsNone(paths.executable)

    def test_xbox_win_gdk_is_recognized_as_dependency_target(self):
        root = Path(self.temp.name) / "XboxGames" / "Subnautica 2"
        game_dir = root / "Content" / "Subnautica2"
        (game_dir / "Content" / "Paks").mkdir(parents=True)
        binary = game_dir / "Binaries" / "WinGDK"
        binary.mkdir(parents=True)
        self.manager.set_game(root)
        package = self.make_ue4ss_zip("UE4SS-WinGDK.zip", b"loader", b"runtime")
        self.manager.import_ue4ss_dependency(package)
        self.assertTrue((binary / "dwmapi.dll").is_file())
        self.assertTrue((binary / "ue4ss" / "UE4SS.dll").is_file())


    def test_single_logicmods_folder_is_not_treated_as_archive_wrapper(self):
        package = Path(self.temp.name) / "wrapped-logicmods"
        nested = package / "DownloadWrapper" / "LogicMods" / "SubnauticaPlugin"
        nested.mkdir(parents=True)
        (nested / "Plugin.pak").write_bytes(b"logic")
        record = self.manager.install_mod(package, enable_after=False)
        self.assertEqual(record["files"][0]["target"], "logicmod")
        self.assertEqual(record["files"][0]["relative"], "SubnauticaPlugin/Plugin.pak")

    def test_source_folder_symlink_failure_cleans_staging_directory(self):
        import os
        source = Path(self.temp.name) / "symlink-source"
        source.mkdir()
        outside = Path(self.temp.name) / "outside.pak"
        outside.write_bytes(b"outside")
        try:
            os.symlink(outside, source / "linked.pak")
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links are unavailable in this test environment")

        staging = Path(self.temp.name) / "controlled-staging"
        def make_staging(*_args, **_kwargs):
            staging.mkdir()
            return str(staging)
        with patch("abyss_core.tempfile.mkdtemp", side_effect=make_staging):
            with self.assertRaises(Exception):
                self.manager.install_mod(source, enable_after=False)
        self.assertFalse(staging.exists())

    def test_mod_destination_symlink_is_rejected(self):
        import os
        package = Path(self.temp.name) / "linked-destination-package"
        nested = package / "LogicMods" / "Plugin"
        nested.mkdir(parents=True)
        (nested / "Plugin.pak").write_bytes(b"payload")

        outside = Path(self.temp.name) / "outside-mod-dir"
        outside.mkdir()
        logic_root = self.game_dir / "Content" / "Paks" / "LogicMods"
        logic_root.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.symlink(outside, logic_root, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links are unavailable in this test environment")

        record = self.manager.install_mod(package, enable_after=False)
        from abyss_core import AbyssError
        with self.assertRaises(AbyssError):
            self.manager.set_mod_enabled(record["id"], True)
        self.assertEqual(list(outside.iterdir()), [])


    def test_explicit_game_relative_logicmods_layout_is_detected(self):
        package = Path(self.temp.name) / "game-relative-logicmods"
        nested = package / "Subnautica2" / "Content" / "Paks" / "LogicMods" / "OceanPlugin"
        nested.mkdir(parents=True)
        (nested / "OceanPlugin.pak").write_bytes(b"logic")
        record = self.manager.install_mod(package, enable_after=False)
        self.assertEqual(record["files"][0]["target"], "logicmod")
        self.assertEqual(record["files"][0]["relative"], "OceanPlugin/OceanPlugin.pak")

    def test_explicit_tilde_mods_folder_is_preserved(self):
        package = Path(self.temp.name) / "tilde-mods-layout"
        nested = package / "Content" / "Paks" / "~mods"
        nested.mkdir(parents=True)
        (nested / "TextureReplacement.pak").write_bytes(b"asset")
        record = self.manager.install_mod(package, enable_after=False)
        self.assertEqual(record["files"][0]["target"], "pak_root")
        self.assertEqual(record["files"][0]["relative"], "~mods/TextureReplacement.pak")

    def test_plain_io_store_bundle_needs_no_ue4ss(self):
        package = Path(self.temp.name) / "iostore-only"
        package.mkdir()
        (package / "Terrain.utoc").write_bytes(b"toc")
        (package / "Terrain.ucas").write_bytes(b"cas")
        record = self.manager.install_mod(package)
        self.assertTrue(record["enabled"])
        self.assertTrue((self.game_dir / "Content" / "Paks" / "Terrain.utoc").is_file())
        self.assertTrue((self.game_dir / "Content" / "Paks" / "Terrain.ucas").is_file())


    def test_wingdk_diagnostics_and_launch_guidance(self):
        root = Path(self.temp.name) / "XboxGames" / "Subnautica 2"
        game_dir = root / "Content" / "Subnautica2"
        (game_dir / "Content" / "Paks").mkdir(parents=True)
        binary = game_dir / "Binaries" / "WinGDK"
        binary.mkdir(parents=True)
        self.manager.set_game(root)

        executable_check = next(
            item for item in self.manager.diagnostics() if item[0] == "Game executable"
        )
        self.assertEqual(executable_check[1], "Store-managed")
        self.assertIn("Xbox app", executable_check[2])
        with self.assertRaises(AbyssError) as raised:
            launch_game(self.manager.game)
        self.assertIn("Xbox app", str(raised.exception))
        self.assertIn("still manage mods", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
