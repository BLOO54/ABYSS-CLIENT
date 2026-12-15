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
    begin_native_window_drag,
    HTCAPTION,
    WM_NCLBUTTONDOWN,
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


    def test_root_window_handle_uses_actual_toplevel_hwnd(self):
        from abyss_window import root_window_handle

        class FakeFunction:
            def __init__(self, result):
                self.result = result
            def __call__(self, *_args):
                return self.result

        class FakeUser32:
            def __init__(self):
                self.GetAncestor = FakeFunction(9876)

        class FakeRoot:
            def winfo_id(self):
                return 1234

        self.assertEqual(root_window_handle(FakeRoot(), FakeUser32()), 9876)



class NativeWindowDragTests(unittest.TestCase):
    def test_drag_releases_capture_and_requests_caption_move_on_toplevel(self):
        class FakeFunction:
            def __init__(self, result=0):
                self.result = result
                self.calls = []

            def __call__(self, *args):
                self.calls.append(args)
                return self.result

        class FakeUser32:
            def __init__(self):
                self.GetAncestor = FakeFunction(9876)
                self.ReleaseCapture = FakeFunction(1)
                self.SendMessageW = FakeFunction(0)

        class FakeRoot:
            def winfo_id(self):
                return 1234

        user32 = FakeUser32()
        self.assertTrue(begin_native_window_drag(FakeRoot(), user32))
        self.assertEqual(user32.ReleaseCapture.calls, [()])
        self.assertEqual(len(user32.SendMessageW.calls), 1)

        hwnd, message, hit_test, lparam = user32.SendMessageW.calls[0]
        self.assertEqual(getattr(hwnd, "value", hwnd), 9876)
        self.assertEqual(message, WM_NCLBUTTONDOWN)
        self.assertEqual(hit_test, HTCAPTION)
        self.assertEqual(lparam, 0)


if __name__ == "__main__":
    unittest.main()
