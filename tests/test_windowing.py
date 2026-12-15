import unittest

from abyss_window import (
    WS_CAPTION,
    WS_EX_APPWINDOW,
    WS_EX_TOOLWINDOW,
    WS_MAXIMIZEBOX,
    WS_MINIMIZEBOX,
    WS_SYSMENU,
    WS_THICKFRAME,
    borderless_window_style_values,
)


class BorderlessWindowStyleTests(unittest.TestCase):
    def test_window_remains_a_normal_activatable_application_window(self):
        regular_style = (
            WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX
        )
        tool_window_style = WS_EX_TOOLWINDOW | 0x00000008

        new_style, new_extended_style = borderless_window_style_values(
            regular_style, tool_window_style
        )

        self.assertEqual(new_style & (WS_CAPTION | WS_THICKFRAME), 0)
        self.assertTrue(new_style & WS_SYSMENU)
        self.assertTrue(new_style & WS_MINIMIZEBOX)
        self.assertTrue(new_style & WS_MAXIMIZEBOX)
        self.assertTrue(new_extended_style & WS_EX_APPWINDOW)
        self.assertFalse(new_extended_style & WS_EX_TOOLWINDOW)


if __name__ == "__main__":
    unittest.main()
