import struct
import unittest

from embed_exe_icon import build_group_icon, parse_ico

def make_test_ico() -> bytes:
    entries = [(16, 16, b"small"), (32, 32, b"medium"), (48, 48, b"large"), (256, 256, b"largest")]
    offset = 6 + 16 * len(entries)
    result = bytearray(struct.pack("<HHH", 0, 1, len(entries)))
    for width, height, payload in entries:
        result.extend(struct.pack("<BBBBHHII", 0 if width == 256 else width,
                                  0 if height == 256 else height, 0, 0, 1, 32,
                                  len(payload), offset))
        offset += len(payload)
    for _, _, payload in entries:
        result.extend(payload)
    return bytes(result)

class IcoResourceTests(unittest.TestCase):
    def test_parse_ico_preserves_each_size_and_payload(self):
        images = parse_ico(make_test_ico())
        self.assertEqual([(item.width, item.height) for item in images],
                         [(16, 16), (32, 32), (48, 48), (256, 256)])
        self.assertEqual(images[-1].payload, b"largest")

    def test_group_resource_points_to_image_resources(self):
        images = parse_ico(make_test_ico())
        group = build_group_icon(images)
        reserved, kind, count = struct.unpack_from("<HHH", group, 0)
        self.assertEqual((reserved, kind, count), (0, 1, 4))
        refs = [struct.unpack_from("<BBBBHHIH", group, 6 + i * 14) for i in range(count)]
        self.assertEqual([item[-1] for item in refs], [1, 2, 3, 4])
        self.assertEqual([item[0] or 256 for item in refs], [16, 32, 48, 256])

    def test_rejects_invalid_ico(self):
        with self.assertRaises(ValueError):
            parse_ico(b"nope")

if __name__ == "__main__":
    unittest.main()
