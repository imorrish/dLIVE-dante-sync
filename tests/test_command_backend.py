from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

from mdante_sync.config import BackendConfig
from mdante_sync.io_adapters import CommandBackend


class CommandBackendTests(unittest.TestCase):
    def test_list_and_set_contract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state = root / "state.json"
            state.write_text(
                json.dumps({"device": "CARD", "tx": {"1": "old"}}), encoding="utf-8"
            )
            script = Path(__file__).parents[1] / "scripts" / "mock_dante_cli.py"
            config = BackendConfig(
                kind="command",
                device="CARD",
                list_command=(
                    sys.executable, str(script), "--state", str(state),
                    "list", "--device", "{device}",
                ),
                set_command=(
                    sys.executable, str(script), "--state", str(state),
                    "set", "--device", "{device}", "--channel", "{channel}",
                    "--label", "{label}",
                ),
            )
            backend = CommandBackend(config)
            self.assertEqual(backend.get_tx_labels(), {1: "old"})
            backend.set_tx_label(1, "new label")
            self.assertEqual(backend.get_tx_labels(), {1: "new label"})


if __name__ == "__main__":
    unittest.main()
