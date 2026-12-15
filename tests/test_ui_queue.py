from __future__ import annotations

import importlib.machinery
import importlib.util
import queue
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
LOADER = importlib.machinery.SourceFileLoader(
    "abyss_client_queue_test", str(ROOT / "abyss_client.pyw")
)
SPEC = importlib.util.spec_from_loader(LOADER.name, LOADER)
ABYSS_CLIENT = importlib.util.module_from_spec(SPEC)
LOADER.exec_module(ABYSS_CLIENT)


class UiCallbackQueueTests(unittest.TestCase):
    def test_worker_callback_is_queued_without_calling_tk(self):
        app = ABYSS_CLIENT.AbyssClient.__new__(ABYSS_CLIENT.AbyssClient)
        app._ui_callbacks = queue.Queue()
        callback = lambda: None

        app._schedule_ui(callback)

        self.assertIs(app._ui_callbacks.get_nowait(), callback)


if __name__ == "__main__":
    unittest.main()
