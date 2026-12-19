import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE = Path(__file__).parents[1] / "overlay/usr/share/savana/savana_bridge.py"
SPEC = importlib.util.spec_from_file_location("savana_bridge_display", MODULE)
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


class DisplayModeTests(unittest.TestCase):
    def test_parse_xrandr_connected_output_and_current_mode(self):
        output = """Screen 0: minimum 320 x 200, current 1920 x 1080, maximum 16384 x 16384
eDP-1 connected primary 1920x1080+0+0
   1920x1080     60.00*+  59.94
   1600x900      60.00
HDMI-1 disconnected (normal left inverted right x axis y axis)
"""
        displays = bridge.parse_xrandr_modes(output)
        self.assertEqual(len(displays), 1)
        self.assertEqual(displays[0]["name"], "eDP-1")
        self.assertEqual(displays[0]["current"], {"size": "1920x1080", "refresh": 60.0})
        self.assertIn({"size": "1600x900", "refresh": 60.0}, displays[0]["modes"])

    def test_parse_wlr_randr_modes(self):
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
        displays = bridge.parse_wlr_modes(output)
        self.assertEqual(len(displays), 1)
        self.assertEqual(displays[0]["name"], "eDP-1")
        self.assertEqual(displays[0]["current"], {"size": "1920x1080", "refresh": 60.0})
        self.assertEqual(len(displays[0]["modes"]), 2)

    def test_apply_rejects_unadvertised_mode_without_running_command(self):
        info = {"supported": True, "backend": "xrandr", "outputs": [
            {"name": "eDP-1", "current": {"size": "1920x1080", "refresh": 60.0},
             "modes": [{"size": "1920x1080", "refresh": 60.0}]}]}
        with patch.object(bridge, "display_info", return_value=info), \
             patch.object(bridge, "sh") as command:
            result = bridge.display_apply("eDP-1", "3840x2160", 60)
        self.assertFalse(result["ok"])
        command.assert_not_called()

    def test_apply_rejects_invalid_output_name(self):
        with patch.object(bridge, "display_info") as detect:
            result = bridge.display_apply("../../disk", "1920x1080", 60)
        self.assertFalse(result["ok"])
        detect.assert_not_called()


if __name__ == "__main__":
    unittest.main()
