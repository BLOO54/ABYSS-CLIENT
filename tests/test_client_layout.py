from __future__ import annotations

import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "abyss_client.pyw").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE, filename="abyss_client.pyw")
CLIENT = next(
    node for node in TREE.body
    if isinstance(node, ast.ClassDef) and node.name == "AbyssClient"
)


def method_source(name: str) -> str:
    method = next(
        node for node in CLIENT.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.name == name
    )
    return ast.unparse(method)


class ClientShellTests(unittest.TestCase):
    def test_titlebar_uses_real_runtime_icon_at_left(self):
        source = method_source("_build_window_bar")
        self.assertIn("image=self.title_logo_image", source)

    def test_shell_uses_compact_client_geometry_and_preserves_minimum(self):
        init_node = next(
            node for node in CLIENT.body
            if isinstance(node, ast.FunctionDef) and node.name == "__init__"
        )
        geometry_values = [
            ast.literal_eval(call.args[0])
            for call in ast.walk(init_node)
            if isinstance(call, ast.Call)
            and isinstance(call.func, ast.Attribute)
            and call.func.attr == "geometry"
            and call.args
        ]
        self.assertIn("1320x820", geometry_values)
        self.assertIn("self.root.minsize(1180, 760)", ast.unparse(TREE))

    def test_shell_keeps_all_four_navigation_destinations(self):
        source = method_source("_build_shell")
        for label in (
            "Overview",
            "My Mods",
            "Dependencies",
            "Diagnostics & Settings",
        ):
            self.assertIn(label, source)

    def test_shell_keeps_shared_update_action_and_status_footer(self):
        source = method_source("_build_shell")
        self.assertIn("self.check_for_updates", source)
        self.assertIn("self.status_var", source)
        self.assertIn("LOCAL MOD CONTROL", source)


class ClientOverviewTests(unittest.TestCase):
    def test_overview_uses_live_game_mod_and_activity_state(self):
        source = method_source("_render_dashboard")
        for expression in (
            "self.manager.game",
            "self.manager.mods",
            "self.manager.external_mods()",
            "self.activity",
            "self.last_update_status",
            "self.launch",
            "self.open_game_folder",
        ):
            self.assertIn(expression, source)

    def test_overview_game_actions_use_prominent_button_sizing(self):
        source = method_source("_render_dashboard")
        self.assertNotIn("width=196", source)
        self.assertNotIn("width=214", source)
        # Verify the buttons fit within the actual rounded-card content area.
        # RoundedPanel reserves 17 px at both the top and bottom for its inset.
        hero_height = 280
        rounded_panel_inset = 17
        hero_content_padding = 14
        button_height = 88
        non_button_content_budget = 110
        available_content_height = (
            hero_height - 2 * rounded_panel_inset - 2 * hero_content_padding
        )
        self.assertGreaterEqual(
            available_content_height,
            button_height + non_button_content_budget,
        )
        for value in (
            "height=280",
            "padx=15",
            "padx=12",
            "pady=16",
            "height=88",
            "font=(FONT, 12, 'bold')",
            "pady=(12, 0)",
        ):
            self.assertIn(value, source)

    def test_button_helper_accepts_custom_font_and_dimensions(self):
        source = method_source("_button")
        self.assertIn("font=font", source)
        self.assertIn("width=width", source)
        self.assertIn("height=height", source)

    def test_overview_contains_no_mock_mod_records(self):
        source = method_source("_render_dashboard")
        self.assertNotIn("Inventory QoL", source)
        self.assertNotIn("Base Builder Tools", source)
        self.assertNotIn("Seaglide Tweaks", source)

    def test_overview_offers_game_folder_setup_when_not_configured(self):
        source = method_source("_render_dashboard")
        self.assertIn("self.choose_game_folder", source)
        self.assertIn("SET GAME FOLDER", source)
        self.assertIn("OPEN GAME FOLDER", source)

    def test_update_status_is_initialized_and_updated_from_real_results(self):
        init_source = method_source("__init__")
        finish_source = method_source("_finish_update_check")
        self.assertIn("self.last_update_status", init_source)
        self.assertIn("self.last_update_status", finish_source)
        for status in ("Not checked", "Up to date", "Update available", "Check failed"):
            self.assertIn(status, init_source + finish_source)

    def test_overview_update_status_refreshes_without_reopening_the_page(self):
        dashboard = method_source("_render_dashboard")
        refresh = method_source("_refresh_dashboard_update_status")
        self.assertIn("self.dashboard_update_status_label", dashboard)
        self.assertIn("self.last_update_status", refresh)
        for method_name in ("check_for_updates", "_finish_update_check", "_finish_update_download_error"):
            self.assertIn("_refresh_dashboard_update_status", method_source(method_name))


    def test_install_update_button_appears_after_a_newer_release_is_found(self):
        init = method_source("__init__")
        shell = method_source("_build_shell")
        show_update = method_source("_set_available_update")
        finish_check = method_source("_finish_update_check")
        self.assertIn("self.install_update_button", init + shell)
        self.assertIn("INSTALL UPDATE", shell)
        self.assertIn("self.available_update_release = release", show_update)
        self.assertIn("pack_forget", show_update)
        self.assertIn("_set_available_update(release)", finish_check)
        self.assertIn("_set_available_update(None)", finish_check)
        self.assertNotIn("askyesno", finish_check)

    def test_install_update_button_uses_the_existing_verified_install_flow(self):
        install = method_source("install_available_update")
        download = method_source("_download_update_worker")
        handoff = method_source("_install_downloaded_update")
        self.assertIn("self._download_update_worker", install)
        self.assertIn("download_update", download)
        self.assertIn("start_self_update", handoff)

    def test_failed_update_download_restores_install_button_for_retry(self):
        source = method_source("_finish_update_download_error")
        self.assertIn("self.install_update_button.configure", source)
        self.assertIn("INSTALL UPDATE", source)
        self.assertIn("self.available_update_release", source)


class ClientModLibraryTests(unittest.TestCase):
    def test_mod_library_keeps_search_and_all_existing_filters(self):
        source = method_source("_render_mods")
        self.assertIn("self.mod_search_var", source)
        self.assertIn("self.mod_filter_var", source)
        for value in ("All", "Enabled", "Disabled", "External", "Conflicts", "PAK", "UE4SS"):
            self.assertIn(value, source)

    def test_mod_library_places_selected_inspector_in_second_column(self):
        source = method_source("_render_mods")
        self.assertIn("self.mods_tree", source)
        self.assertIn("self.mod_details_text", source)
        self.assertRegex(source, r"table_card\.grid\(row=2, column=0")
        self.assertRegex(source, r"detail_card\.grid\(row=2, column=1")
        self.assertIn("MOD DETAILS", source)

    def test_mod_library_uses_selectable_card_library(self):
        source = method_source("_render_mods")
        self.assertIn("self.mods_list_canvas", source)
        self.assertIn("self.mods_list_frame", source)
        self.assertIn("YOUR LIBRARY", source)
        self.assertIn("MOD DETAILS", source)
        self.assertNotIn("tree.grid(", source)

    def test_mod_library_cards_keep_live_counts_empty_state_and_selection(self):
        render = method_source("_render_mod_cards")
        select = method_source("_select_mod_card")
        populate = method_source("_populate_mods")
        self.assertIn("self.manager.mods", render)
        self.assertIn("self.manager.external_mods()", render)
        self.assertIn("YOUR LIBRARY IS EMPTY", render)
        self.assertIn("NO MATCHING MODS", render)
        self.assertIn("self._render_mod_cards()", populate)
        self.assertIn("self._update_mod_details()", select)

    def test_mod_inspector_title_uses_real_selected_mod_metadata(self):
        source = method_source("_update_mod_details")
        self.assertIn("self.mod_title_label.configure", source)
        self.assertIn("self.mod_subtitle_label.configure", source)
        self.assertIn("DETECTED EXTERNALLY", source)

    def test_mod_library_keeps_all_existing_actions(self):
        source = method_source("_render_mods")
        for callback in (
            "self.install_mod_dialog",
            "self.enable_selected",
            "self.disable_selected",
            "self.remove_selected",
            "self.check_mod_updates",
            "self.refresh_mods",
        ):
            self.assertIn(callback, source)

    def test_mod_details_keep_external_mod_safety_message(self):
        source = method_source("_update_mod_details")
        self.assertIn("external", source.lower())
        self.assertIn("will not enable, disable, update, or remove", source)


class OtherPagesTests(unittest.TestCase):
    def test_dependencies_and_diagnostics_renderers_remain_available(self):
        self.assertIn("def _render_dependencies", SOURCE)
        self.assertIn("def _render_diagnostics", SOURCE)
        self.assertIn("def install_ue4ss_dialog", SOURCE)
        self.assertIn("def install_7zip_winget", SOURCE)
        self.assertIn("def configure_update_repo", SOURCE)


if __name__ == "__main__":
    unittest.main()
