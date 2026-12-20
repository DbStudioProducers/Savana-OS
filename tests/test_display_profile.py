import os
import tempfile
import unittest
from pathlib import Path
import sys

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/share/savana"
sys.path.insert(0, str(MODULE_DIR))
import savana_display


class DisplayProfileTests(unittest.TestCase):
    def test_profile_round_trip_is_atomic_and_private(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config" / "display.json"
            self.assertTrue(savana_display.save_display_profile("eDP-1", "1920x1080", 60, str(path)))
            self.assertEqual(
                savana_display.load_display_profile(str(path)),
                {"output": "eDP-1", "size": "1920x1080", "refresh": 60.0}
            )
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_invalid_profile_is_not_saved_or_loaded(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "display.json"
            self.assertFalse(savana_display.save_display_profile("../../disk", "1920x1080", 60, str(path)))
            self.assertFalse(path.exists())
            path.write_text('{"output":"../../disk","size":"1920x1080","refresh":60}')
            self.assertIsNone(savana_display.load_display_profile(str(path)))

    def test_non_finite_refresh_rate_is_rejected_before_display_query(self):
        def forbidden(_):
            raise AssertionError("display detection must not run")
        result = savana_display.display_apply(
            "eDP-1", "1920x1080", float("nan"),
            env={"DISPLAY": ":0"}, which=lambda _: True, runner=forbidden
        )
        self.assertFalse(result["ok"])
        self.assertIn("Frequência", result["err"])


if __name__ == "__main__":
    unittest.main()
