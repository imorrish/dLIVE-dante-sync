from __future__ import annotations

import contextlib
import io
import json
import tempfile
import textwrap
import unittest
from pathlib import Path

from mdante_sync.cli import main


class IntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / "labels.csv").write_text("channel,label\n1,Kick Drum\n2,Snare\n", encoding="utf-8")
        (self.root / "state.json").write_text(
            json.dumps({"device": "TEST-CARD", "tx": {"1": "TX01", "2": "Snare"}}),
            encoding="utf-8",
        )
        (self.root / "config.toml").write_text(
            textwrap.dedent(
                """
                [source]
                kind = "csv"
                path = "labels.csv"

                [backend]
                kind = "statefile"
                device = "TEST-CARD"
                state_path = "state.json"

                [mapping]
                mode = "identity"
                channels = 2
                """
            ),
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.temp.cleanup()

    def call(self, *args: str) -> tuple[int, str, str]:
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = main(["--config", str(self.root / "config.toml"), *args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_plan_does_not_write(self) -> None:
        before = (self.root / "state.json").read_text(encoding="utf-8")
        code, output, error = self.call("plan")
        self.assertEqual(code, 0, error)
        self.assertIn("Kick_Drum", output)
        self.assertEqual((self.root / "state.json").read_text(encoding="utf-8"), before)

    def test_apply_requires_write_switch(self) -> None:
        code, _, error = self.call("apply", "--confirm-device", "TEST-CARD")
        self.assertEqual(code, 2)
        self.assertIn("--write", error)

    def test_apply_requires_exact_device(self) -> None:
        code, _, error = self.call("apply", "--write", "--confirm-device", "wrong")
        self.assertEqual(code, 2)
        self.assertIn("exactly match", error)

    def test_apply_and_readback(self) -> None:
        code, output, error = self.call(
            "apply", "--write", "--confirm-device", "TEST-CARD"
        )
        self.assertEqual(code, 0, error)
        state = json.loads((self.root / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["tx"]["1"], "Kick_Drum")
        code, output, error = self.call("plan")
        self.assertEqual(code, 0, error)
        self.assertIn("Changes: 0", output)


if __name__ == "__main__":
    unittest.main()
