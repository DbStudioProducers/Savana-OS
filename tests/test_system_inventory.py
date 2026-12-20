import sys
import unittest
from pathlib import Path
from unittest.mock import patch

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/share/savana"
sys.path.insert(0, str(MODULE_DIR))
import savana_bridge


class SystemInventoryTests(unittest.TestCase):
    def test_network_status_reports_wifi_ip_route_and_devices(self):
        responses = {
            ("nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device", "status"):
                (0, "wlan0:wifi:connected:Casa\n"),
            ("nmcli", "-t", "-f", "WIFI", "radio"): (0, "enabled\n"),
            ("nmcli", "-t", "-f", "ACTIVE,SSID", "device", "wifi"): (0, "yes:Casa\n"),
            ("ip", "-4", "-o", "addr", "show"): (0, "2: wlan0 inet 192.168.1.20/24 brd 192.168.1.255 scope global wlan0\n"),
            ("ip", "route", "show", "default"): (0, "default via 192.168.1.1 dev wlan0\n"),
            ("nmcli", "-t", "-f", "STATE", "general"): (0, "connected\n"),
        }
        with patch.object(savana_bridge, "sh", side_effect=lambda argv, **kw: responses.get(tuple(argv), (1, ""))):
            result = savana_bridge.network_status()
        self.assertTrue(result["wifi_enabled"])
        self.assertTrue(result["wifi_connected"])
        self.assertEqual(result["ssid"], "Casa")
        self.assertEqual(result["ipv4"][0]["address"], "192.168.1.20/24")
        self.assertIn("192.168.1.1", result["default_route"])
        self.assertEqual(result["devices"][0]["device"], "wlan0")

    def test_hardware_inventory_collects_pci_usb_storage_and_interfaces(self):
        def fake_sh(argv, **kwargs):
            if argv == ["lspci"]:
                return 0, "00:02.0 VGA controller\n"
            if argv == ["lsusb"]:
                return 0, "Bus 001 Device 001: USB controller\n"
            if argv == ["ip", "-o", "link", "show"]:
                return 0, "2: wlan0: <UP>\n"
            return 1, ""
        with patch.object(savana_bridge, "sh", side_effect=fake_sh), patch.object(
            savana_bridge, "disks", return_value={"blockdevices": [{"name": "sda"}]}
        ):
            result = savana_bridge.hardware_devices()
        self.assertIn("VGA", result["pci"][0])
        self.assertIn("USB", result["usb"][0])
        self.assertEqual(result["storage"]["blockdevices"][0]["name"], "sda")
        self.assertIn("wlan0", result["interfaces"][0])

    def test_process_list_parses_bounded_process_rows(self):
        output = (
            "PID PPID COMMAND %CPU %MEM STAT ELAPSED\n"
            "321 1 firefox 12.5 3.2 Sl 00:02:10\n"
            "654 1 terminal 0.1 0.4 Ss 00:00:30\n"
        )
        with patch.object(savana_bridge, "sh", return_value=(0, output)):
            result = savana_bridge.process_list()
        self.assertEqual([x["pid"] for x in result["processes"]], [321, 654])
        self.assertEqual(result["processes"][0]["name"], "firefox")

    def test_process_kill_only_signals_current_user_process(self):
        with patch.object(savana_bridge, "sh", return_value=(0, "1000\n")), patch.object(
            savana_bridge.os, "getuid", return_value=1000
        ), patch.object(savana_bridge.os, "getpid", return_value=999), patch.object(
            savana_bridge.os, "getppid", return_value=998
        ), patch.object(savana_bridge.os, "kill") as kill:
            result = savana_bridge.terminate_process("321")
        self.assertTrue(result["ok"])
        kill.assert_called_once_with(321, 15)

    def test_process_kill_protects_desktop_compositor(self):
        def fake_sh(argv, **kwargs):
            if argv[:3] == ["ps", "-o", "uid="]:
                return 0, "1000\\n"
            if argv[:3] == ["ps", "-o", "comm="]:
                return 0, "cage\\n"
            return 1, ""
        with patch.object(savana_bridge, "sh", side_effect=fake_sh), patch.object(
            savana_bridge.os, "getuid", return_value=1000
        ), patch.object(savana_bridge.os, "getpid", return_value=999), patch.object(
            savana_bridge.os, "getppid", return_value=998
        ), patch.object(savana_bridge.os, "kill") as kill:
            result = savana_bridge.terminate_process(321)
        self.assertIn("essencial", result["err"])
        kill.assert_not_called()

    def test_process_kill_refuses_system_and_other_user_processes(self):
        self.assertIn("protegido", savana_bridge.terminate_process(1)["err"])
        with patch.object(savana_bridge, "sh", return_value=(0, "0\n")), patch.object(
            savana_bridge.os, "getuid", return_value=1000
        ), patch.object(savana_bridge.os, "getpid", return_value=999), patch.object(
            savana_bridge.os, "getppid", return_value=998
        ), patch.object(savana_bridge.os, "kill") as kill:
            result = savana_bridge.terminate_process(321)
        self.assertIn("usuário atual", result["err"])
        kill.assert_not_called()


if __name__ == "__main__":
    unittest.main()
