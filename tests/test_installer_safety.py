import unittest
from pathlib import Path


INSTALLER = Path(__file__).parents[1] / "overlay/usr/local/sbin/savana-install"
SOURCE = INSTALLER.read_text(encoding="utf-8")


class InstallerSafetyTests(unittest.TestCase):
    def test_requires_exact_interactive_confirmation_before_wiping(self):
        confirmation = SOURCE.index('read -r -p "> " CONFIRMATION < /dev/tty')
        validation = SOURCE.index('[ "$CONFIRMATION" = "APAGAR $DISK" ]')
        wipe = SOURCE.index('wipefs -af -- "$DISK"')
        self.assertLess(confirmation, validation)
        self.assertLess(validation, wipe)

    def test_rejects_removable_disks_and_checks_live_source_ancestry(self):
        self.assertIn('REMOVABLE=$(lsblk -dnro RM', SOURCE)
        self.assertIn('[ "$REMOVABLE" = "0" ]', SOURCE)
        self.assertIn('for mountpoint in / /cdrom /run/live/medium "$SRC"; do', SOURCE)

    def test_rejects_read_only_or_active_swap_targets(self):
        self.assertIn('blockdev --getro "$DISK"', SOURCE)
        self.assertIn('swapon --show=NAME --noheadings --raw', SOURCE)

    def test_defaults_to_approved_uefi_layout(self):
        self.assertIn('MODE=uefi', SOURCE)
        self.assertIn('-n1:0:+512M -t1:ef00', SOURCE)
        self.assertIn('-n2:0:0 -t2:8300', SOURCE)


if __name__ == "__main__":
    unittest.main()
