import sys
import unittest
from pathlib import Path

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/share/savana"
sys.path.insert(0, str(MODULE_DIR))
import savana_display


class DisplayModeTests(unittest.TestCase):
    def test_parse_xrandr_connected_output_and_current_mode(self):
        output = """Screen 0: minimum 320 x 200, current 1920 x 1080, maximum 16384 x 16384
eDP-1 connected primary 1920x1080+0+0
   1920x1080     60.00*+  59.94
   1600x900      60.00
HDMI-1 disconnected (normal left inverted right x axis y axis)
"""
        displays = savana_display.parse_xrandr_modes(output)
        self.assertEqual(len(displays), 1)
        self.assertEqual(displays[0]["name"], "eDP-1")
        self.assertEqual(displays[0]["current"], {"size": "1920x1080", "refresh": 60.0})
        self.assertIn({"size": "1600x900", "refresh": 60.0}, displays[0]["modes"])

    def test_parse_wlr_modes(self):
        output = """Output eDP-1 'Laptop Panel'
  Enabled: yes
  Modes:
    1920x1080 px, 60.000000 Hz (preferred, current)
    1280x720 px, 60.000000 Hz
  Position: 0,0
  Scale: 1.000000
Output HDMI-A-1 'External'
  Enabled: no
  Modes:
    1920x1080 px, 60.000000 Hz
"""
        displays = savana_display.parse_wlr_modes(output)
        self.assertEqual(len(displays), 1)
        self.assertEqual(displays[0]["name"], "eDP-1")
        self.assertEqual(displays[0]["current"], {"size": "1920x1080", "refresh": 60.0})
        self.assertEqual(len(displays[0]["modes"]), 2)

    def test_rejects_unadvertised_mode_without_applying(self):
        calls = []
        output = "eDP-1 connected primary 1920x1080+0+0\n   1920x1080 60.00*\n"
        def runner(argv):
            calls.append(argv)
            return 0, output
        result = savana_display.display_apply(
            "eDP-1", "3840x2160", 60,
            env={"DISPLAY": ":0"}, which=lambda _: True, runner=runner
        )
        self.assertFalse(result["ok"])
        self.assertEqual(calls, [["xrandr", "--query"]])

    def test_rejects_invalid_output_before_query(self):
        def forbidden(_):
            raise AssertionError("display detection must not run")
        result = savana_display.display_apply(
            "../../disk", "1920x1080", 60,
            env={"DISPLAY": ":0"}, which=lambda _: True, runner=forbidden
        )
        self.assertFalse(result["ok"])

    def test_wayland_backend_is_selected_for_wayland_session(self):
        calls = []
        output = """Output eDP-1 'Panel'
  Enabled: yes
  Modes:
    1920x1080 px, 60.000000 Hz (current)
"""
        def runner(argv):
            calls.append(argv)
            return 0, output
        result = savana_display.display_info(
            env={"XDG_SESSION_TYPE": "wayland", "WAYLAND_DISPLAY": "wayland-0"},
            which=lambda name: name == "wlr-randr", runner=runner
        )
        self.assertEqual(result["backend"], "wlr-randr")
        self.assertTrue(result["supported"])
        self.assertEqual(calls, [["wlr-randr"]])


if __name__ == "__main__":
    unittest.main()
