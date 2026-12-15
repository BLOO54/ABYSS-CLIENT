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


    def test_dialog_action_buttons_are_pinned_and_height_uses_screen_space(self):
        source = (ROOT / "abyss_client.pyw").read_text(encoding="utf-8")
        tree = ast.parse(source, filename="abyss_client.pyw")
        service = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "AbyssDialogService"
        )
        show = next(
            node for node in service.body
            if isinstance(node, ast.FunctionDef) and node.name == "_show"
        )
        actions_pack = [
            node for node in ast.walk(show)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "actions"
            and node.func.attr == "pack"
        ]
        self.assertTrue(actions_pack, "Expected a packed dialog action row.")
        # The action row must be packed before the expanding body. Otherwise
        # Tk's packer can let the body consume the remaining space and clip YES/NO.
        actions_line = min(node.lineno for node in actions_pack)
        body_pack_lines = [
            node.lineno for node in ast.walk(show)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "body"
            and node.func.attr == "pack"
        ]
        self.assertTrue(body_pack_lines, "Expected the dialog body to be packed.")
        self.assertLess(
            actions_line,
            min(body_pack_lines),
            "The bottom action row must reserve its space before the expanding dialog body.",
        )
        self.assertTrue(
            any(
                any(
                    keyword.arg == "side"
                    and isinstance(keyword.value, ast.Constant)
                    and keyword.value.value == "bottom"
                    for keyword in call.keywords
                )
                for call in actions_pack
            ),
            "Dialog actions must stay pinned to the bottom edge.",
        )

        max_height_values = [
            node.value for node in ast.walk(show)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "max_height" for target in node.targets)
        ]
        self.assertTrue(max_height_values, "Expected a screen-aware maximum dialog height.")
        max_height_source = " ".join(ast.unparse(value) for value in max_height_values)
        self.assertIn("screen_height", max_height_source)

        height_values = [
            node.value for node in ast.walk(show)
            if isinstance(node, ast.Assign)
            and any(isinstance(target, ast.Name) and target.id == "height" for target in node.targets)
        ]
        self.assertTrue(height_values, "Expected responsive dialog height calculation.")
        height_source = " ".join(ast.unparse(value) for value in height_values)
        self.assertIn("max_height", height_source)


    def test_rounded_panel_constrains_embedded_content_to_dialog_viewport(self):
        source = (ROOT / "abyss_ui.py").read_text(encoding="utf-8")
        tree = ast.parse(source, filename="abyss_ui.py")
        panel = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "RoundedPanel"
        )
        methods = {
            node.name: node for node in panel.body
            if isinstance(node, ast.FunctionDef)
        }
        self.assertIn("fit_to_parent", methods)
        surface_source = ast.unparse(methods["_on_surface_configure"])
        self.assertIn("self._fit_to_parent", surface_source)
        self.assertIn("height", surface_source)
        sync_source = ast.unparse(methods["_sync_requested_size"])
        self.assertIn("self._fit_to_parent", sync_source)

        client_source = (ROOT / "abyss_client.pyw").read_text(encoding="utf-8")
        client_tree = ast.parse(client_source, filename="abyss_client.pyw")
        service = next(
            node for node in client_tree.body
            if isinstance(node, ast.ClassDef) and node.name == "AbyssDialogService"
        )
        show = next(
            node for node in service.body
            if isinstance(node, ast.FunctionDef) and node.name == "_show"
        )
        self.assertTrue(
            any(
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id == "shell"
                and node.func.attr == "fit_to_parent"
                for node in ast.walk(show)
            ),
            "The dialog must constrain its rounded panel to the screen-sized viewport.",
        )


    def test_long_dialog_text_scrolls_without_hiding_actions(self):
        source = (ROOT / "abyss_client.pyw").read_text(encoding="utf-8")
        tree = ast.parse(source, filename="abyss_client.pyw")
        service = next(
            node for node in tree.body
            if isinstance(node, ast.ClassDef) and node.name == "AbyssDialogService"
        )
        show = next(
            node for node in service.body
            if isinstance(node, ast.FunctionDef) and node.name == "_show"
        )
        show_source = ast.unparse(show)
        self.assertIn("tk.Canvas", show_source)
        self.assertIn("tk.Scrollbar", show_source)
        self.assertIn("scrollregion", show_source)
        self.assertIn("yscrollcommand", show_source)
        self.assertIn("wraplength", show_source)
        self.assertIn("<MouseWheel>", show_source)
        self.assertIn("pack_propagate(False)", show_source)
        self.assertIn("max_body_height", show_source)
        self.assertIn("chrome_height", show_source)
        self.assertIn("content_canvas.yview_scroll", show_source)



if __name__ == "__main__":
    unittest.main()
