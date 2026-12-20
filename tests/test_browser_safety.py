import os
import tempfile
import unittest
from pathlib import Path
import sys

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/local/lib/savana"
sys.path.insert(0, str(MODULE_DIR))
import savana_browser


class BrowserSafetyTests(unittest.TestCase):
    def test_download_filename_cannot_escape_download_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(savana_browser.safe_download_path(directory, "../../outside.txt"))
            self.assertEqual(path.parent, Path(directory))
            self.assertFalse(Path(path.name).is_absolute())
            self.assertEqual(len(Path(path.name).parts), 1)

    def test_download_filename_removes_controls_and_windows_separators(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(savana_browser.safe_download_path(directory, r"..\\folder\x00bad\n.txt"))
            self.assertEqual(path.parent, Path(directory))
            self.assertNotIn("\\", path.name)
            self.assertNotIn("\x00", path.name)
            self.assertNotIn("\n", path.name)

    def test_download_filename_avoids_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / "report.pdf").write_text("existing")
            path = Path(savana_browser.safe_download_path(directory, "report.pdf"))
            self.assertEqual(path.name, "report (2).pdf")

    def test_only_http_and_https_are_web_navigation(self):
        self.assertEqual(savana_browser.navigation_action("https://example.com/path"), "web")
        self.assertEqual(savana_browser.navigation_action("http://example.com"), "web")
        self.assertEqual(savana_browser.navigation_action("https:///missing-host"), "blocked")

    def test_credential_bearing_and_malformed_web_urls_are_blocked(self):
        for uri in (
            "https://user:password@example.com",
            "https://example.com:99999",
            "https://example.com:invalid",
            "https://exa mple.com",
            "https://example.com\\\\path",
            "https://example.com\\n.evil",
        ):
            self.assertEqual(savana_browser.navigation_action(uri), "blocked", uri)

    def test_external_protocols_are_separate_from_web(self):
        self.assertEqual(savana_browser.navigation_action("mailto:help@example.com"), "external")
        self.assertEqual(savana_browser.navigation_action("tel:+5511999999999"), "external")

    def test_untrusted_and_malformed_schemes_are_blocked(self):
        for uri in ("file:///etc/passwd", "javascript:alert(1)", "data:text/html,x", "intent://x", "://bad"):
            self.assertEqual(savana_browser.navigation_action(uri), "blocked")


if __name__ == "__main__":
    unittest.main()
