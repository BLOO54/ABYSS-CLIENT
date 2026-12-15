import unittest
from types import SimpleNamespace
from unittest.mock import patch

import abyss_window
from abyss_ui import rounded_rectangle_points
from abyss_window import (
    GA_ROOT,
    HTCAPTION,
    WS_CAPTION,
    WS_EX_APPWINDOW,
    WS_EX_TOOLWINDOW,
    WS_THICKFRAME,
    SWP_NOACTIVATE,
    SWP_NOZORDER,
    SWP_NOSIZE,
    borderless_window_style_values,
    move_windows_window,
)


class RoundedShapeTests(unittest.TestCase):
    def test_polygon_has_rounded_corners_and_stays_inside_bounds(self):
        width, height = 180, 46
        points = rounded_rectangle_points(width, height, 12)
        self.assertGreater(len(points), 20)
        self.assertTrue(all(0 <= x <= width and 0 <= y <= height for x, y in points))
        self.assertTrue(any(x < 2 and 10 < y < height - 10 for x, y in points))
        self.assertTrue(any(x > width - 2 and 10 < y < height - 10 for x, y in points))

    def test_radius_is_clamped_for_tiny_buttons(self):
        points = rounded_rectangle_points(8, 6, 100)
        self.assertTrue(points)
        self.assertTrue(all(0 <= x <= 8 and 0 <= y <= 6 for x, y in points))

    def test_non_positive_dimensions_return_no_points(self):
        self.assertEqual(rounded_rectangle_points(0, 40, 8), ())
        self.assertEqual(rounded_rectangle_points(40, -1, 8), ())


class BorderlessWindowTests(unittest.TestCase):
    def test_removes_native_caption_and_resize_frame_but_keeps_app_window(self):
        style = WS_CAPTION | WS_THICKFRAME | 0x00080000
        extended = WS_EX_TOOLWINDOW | 0x00000020
        new_style, new_extended = borderless_window_style_values(style, extended)
        self.assertEqual(new_style & (WS_CAPTION | WS_THICKFRAME), 0)
        self.assertTrue(new_extended & WS_EX_APPWINDOW)
        self.assertEqual(new_extended & WS_EX_TOOLWINDOW, 0)
        self.assertTrue(new_extended & 0x00000020)

    def test_windows_drag_uses_direct_positioning_not_system_caption_loop(self):
        class FakeFunction:
            def __init__(self, result):
                self.result = result
                self.argtypes = None
                self.restype = None
                self.calls = []

            def __call__(self, *args):
                self.calls.append(args)
                return self.result

        class FakeUser32:
            def __init__(self):
                self.GetAncestor = FakeFunction(9001)
                self.SetWindowPos = FakeFunction(1)

        root = SimpleNamespace(winfo_id=lambda: 123)
        user32 = FakeUser32()
        with patch.object(abyss_window, "os", SimpleNamespace(name="nt")):
            self.assertTrue(move_windows_window(root, 345, 678, user32))

        self.assertEqual(len(user32.SetWindowPos.calls), 1)
        hwnd, insert_after, x, y, width, height, flags = user32.SetWindowPos.calls[0]
        self.assertEqual(getattr(hwnd, "value", hwnd), 9001)
        self.assertIsNone(insert_after)
        self.assertEqual((x, y, width, height), (345, 678, 0, 0))
        self.assertEqual(flags, SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE)


if __name__ == "__main__":
    unittest.main()
