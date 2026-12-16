import tempfile
import unittest
from pathlib import Path

from abyss_core import AbyssManager


class DamagedDataTests(unittest.TestCase):
    def test_damaged_file_is_copied_before_fallback(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "mods.json"
            path.write_bytes(b"{broken")
            self.assertEqual(AbyssManager._read_json(path, []), [])
            copies = list(Path(folder).glob("mods.json.damaged-*"))
            self.assertEqual([c.read_bytes() for c in copies], [b"{broken"])
