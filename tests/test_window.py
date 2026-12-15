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
    WM_NCLBUTTONDOWN,
    borderless_window_style_values,
    begin_windows_window_drag,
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

    def test_native_drag_uses_windows_caption_message(self):
        calls = []

        class FakeFunction:
            def __init__(self, callback):
                self.callback = callback
                self.argtypes = None
                self.restype = None

            def __call__(self, *args):
                calls.append((self.callback.__name__, args))
                return self.callback(*args)

        class FakeUser32:
            GetAncestor = FakeFunction(lambda hwnd, flag: 9001)
            ReleaseCapture = FakeFunction(lambda: True)
            SendMessageW = FakeFunction(lambda hwnd, message, hit_test, value: 0)

        root = SimpleNamespace(winfo_id=lambda: 123)
        with patch.object(abyss_window, "os", SimpleNamespace(name="nt")):
            self.assertTrue(begin_windows_window_drag(root, FakeUser32))

        self.assertEqual(calls[0][0], "<lambda>")
        release_index = next(i for i, call in enumerate(calls) if call[0] == "<lambda>" and call[1] == ())
        send_call = next(call for call in calls if call[1] and len(call[1]) == 4)
        self.assertEqual(send_call[1][1:], (WM_NCLBUTTONDOWN, HTCAPTION, 0))
        self.assertGreaterEqual(release_index, 0)


if __name__ == "__main__":
    unittest.main()
