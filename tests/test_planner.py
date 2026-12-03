from __future__ import annotations

import unittest

from mdante_sync.config import LabelConfig
from mdante_sync.models import MappingEntry
from mdante_sync.planner import build_plan, normalize_label


class PlannerTests(unittest.TestCase):
    def test_normalizes_unicode_spaces_and_symbols(self) -> None:
        config = LabelConfig(max_length=12)
        self.assertEqual(normalize_label("  Vócal 1 / L  ", 1, config), "Vocal_1_L")

    def test_empty_keep_returns_none(self) -> None:
        self.assertIsNone(normalize_label("  ", 7, LabelConfig(empty_policy="keep")))

    def test_non_identity_mapping_and_duplicates(self) -> None:
        source = {1: "Kick", 2: "Kick", 17: "Playback L"}
        current = {1: "old-1", 2: "old-2", 3: "Playback_L"}
        mapping = [MappingEntry(1, 17), MappingEntry(2, 1), MappingEntry(3, 2)]
        plan = build_plan("card", source, current, mapping, LabelConfig())
        self.assertEqual(
            [(c.dante_tx, c.source_channel, c.desired) for c in plan.changes],
            [(1, 17, "Playback_L"), (2, 1, "Kick"), (3, 2, "Kick_2")],
        )

    def test_missing_source_is_kept_with_warning(self) -> None:
        plan = build_plan(
            "card", {1: "Kick"}, {1: "TX01", 2: "TX02"},
            [MappingEntry(1, 1), MappingEntry(2, 99)], LabelConfig()
        )
        self.assertEqual(plan.kept, 1)
        self.assertEqual(len(plan.warnings), 1)


if __name__ == "__main__":
    unittest.main()
