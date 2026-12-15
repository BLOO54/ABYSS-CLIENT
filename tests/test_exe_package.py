import unittest

from verify_exe_package import REQUIRED_ARCHIVE_ITEMS, validate_archive_members


class ExePackageTests(unittest.TestCase):
    def test_accepts_complete_runtime_and_assets(self):
        normalized = validate_archive_members(set(REQUIRED_ARCHIVE_ITEMS))
        self.assertTrue(REQUIRED_ARCHIVE_ITEMS.issubset(normalized))

    def test_rejects_missing_python_runtime(self):
        members = set(REQUIRED_ARCHIVE_ITEMS)
        members.remove("python311.dll")
        with self.assertRaisesRegex(RuntimeError, "python311.dll"):
            validate_archive_members(members)

    def test_member_names_are_case_insensitive_and_path_safe(self):
        members = {f"runtime/{name.upper()}" for name in REQUIRED_ARCHIVE_ITEMS}
        normalized = validate_archive_members(members)
        self.assertTrue(REQUIRED_ARCHIVE_ITEMS.issubset(normalized))


if __name__ == "__main__":
    unittest.main()
