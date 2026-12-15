from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class DialogPaddingTests(unittest.TestCase):
    def test_tk_frame_padding_options_are_single_values(self):
        source = (ROOT / "abyss_client.pyw").read_text(encoding="utf-8")
        tree = ast.parse(source, filename="abyss_client.pyw")
        frame_calls = [
            node for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "tk"
            and node.func.attr == "Frame"
        ]

        self.assertTrue(frame_calls, "Expected to find Tkinter Frame constructors.")
        for call in frame_calls:
            for keyword in call.keywords:
                if keyword.arg in {"padx", "pady"}:
                    self.assertNotIsInstance(
                        keyword.value,
                        ast.Tuple,
                        f"tk.Frame {keyword.arg} must be a single screen-distance value "
                        f"(line {call.lineno}). Use pack(..., {keyword.arg}=...) for tuple spacing.",
                    )


if __name__ == "__main__":
    unittest.main()
