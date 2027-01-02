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

    def test_rejects_missing_cli_values_and_supports_help(self):
        self.assertIn('need_value(){ [ "$#" -ge 2 ]', SOURCE)
        self.assertIn('need_value "$1" "${2-}"', SOURCE)
        self.assertIn('--help)', SOURCE)

    def test_canonicalizes_disk_and_source_before_destructive_work(self):
        disk = SOURCE.index('DISK=$(readlink -f -- "$DISK")')
        source = SOURCE.index('SRC=$(readlink -f -- "$SRC")')
        confirmation = SOURCE.index('read -r -p "> " CONFIRMATION < /dev/tty')
        wipe = SOURCE.index('wipefs -af -- "$DISK"')
        self.assertLess(disk, confirmation)
        self.assertLess(source, confirmation)
        self.assertLess(confirmation, wipe)
        self.assertIn('case "$DISK" in /dev/*)', SOURCE)

    def test_checks_all_mountpoints_and_canonical_swap_devices(self):
        self.assertIn('lsblk -nrpo MOUNTPOINTS', SOURCE)
        self.assertIn('PART_REAL=$(readlink -f -- "$PART"', SOURCE)
        self.assertIn('SWAP_REAL=$(readlink -f -- "$SWAP"', SOURCE)

    def test_preflights_tools_and_kernel_before_wiping(self):
        preflight = SOURCE.index('require_command(){')
        kernel_check = SOURCE.index('KERNEL_SOURCE=')
        confirmation = SOURCE.index('read -r -p "> " CONFIRMATION < /dev/tty')
        wipe = SOURCE.index('wipefs -af -- "$DISK"')
        self.assertLess(preflight, confirmation)
        self.assertLess(kernel_check, confirmation)
        self.assertLess(confirmation, wipe)
        self.assertIn('dependência ausente antes da instalação', SOURCE)
        self.assertIn('imagem do kernel não encontrada; disco de destino preservado', SOURCE)

    def test_revalidates_physical_disk_identity_before_each_destructive_stage(self):
        self.assertIn('DISK_SERIAL=', SOURCE)
        self.assertIn('DISK_WWN=', SOURCE)
        self.assertIn('DISK_MAJOR_MINOR=', SOURCE)
        self.assertIn('DISK_SIZE_BYTES=', SOURCE)
        self.assertIn('verify_disk_identity(){', SOURCE)
        wipe = SOURCE.index('wipefs -af -- "$DISK"')
        clear = SOURCE.index('sgdisk -Z "$DISK"')
        format_root = SOURCE.index('mkfs.ext4 -F -q -L SAVANA "$ROOT"')
        self.assertLess(SOURCE.rfind('verify_disk_identity', 0, wipe), wipe)
        self.assertLess(SOURCE.rfind('verify_disk_identity', 0, clear), clear)
        self.assertLess(SOURCE.rfind('verify_disk_identity', 0, format_root), format_root)

    def test_password_is_not_read_from_environment_and_update_grub_is_checked(self):
        self.assertIn('--password-stdin', SOURCE)
        self.assertIn('IFS= read -r PASS', SOURCE)
        self.assertNotIn('PASS=${SAVANA_PASS', SOURCE)
        self.assertIn('update-grub 2>&1 | tail -3 || fail "update-grub"', SOURCE)

    def test_supports_explicit_gui_confirmation_without_terminal(self):
        gui_branch = SOURCE.index('CONFIRMATION=${SAVANA_CONFIRM_DISK:-}')
        validation = SOURCE.index('[ "$CONFIRMATION" = "APAGAR $DISK" ]')
        wipe = SOURCE.index('wipefs -af -- "$DISK"')
        self.assertLess(gui_branch, validation)
        self.assertLess(validation, wipe)
        self.assertIn('confirmação ausente ou não corresponde', SOURCE)


if __name__ == "__main__":
    unittest.main()
