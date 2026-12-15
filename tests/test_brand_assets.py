import unittest

from build_brand_assets import make_icon


class BrandAssetTests(unittest.TestCase):
    def test_icon_is_a_transparent_512_pixel_image(self):
        icon = make_icon(512)
        self.assertEqual(icon.size, (512, 512))
        self.assertEqual(icon.mode, "RGBA")
        self.assertEqual(icon.getpixel((0, 0))[3], 0)
        self.assertGreater(icon.getpixel((256, 256))[3], 0)

    def test_icon_can_be_rendered_at_windows_small_icon_size(self):
        icon = make_icon(16)
        self.assertEqual(icon.size, (16, 16))
        self.assertEqual(icon.mode, "RGBA")
        self.assertGreater(sum(1 for pixel in icon.getdata() if pixel[3] > 0), 100)


if __name__ == "__main__":
    unittest.main()
