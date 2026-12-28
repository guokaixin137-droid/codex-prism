"""Exercise installer guardrails with synthetic flash, never a real serial port."""
import hashlib
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock
import install


class InstallerTests(unittest.TestCase):
    def test_declines_claude_before_setup(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "install.py"
            path.write_bytes(Path(install.__file__).read_bytes())
            r = subprocess.run([sys.executable, str(path), "install", "--profile", "prism50"],
                               capture_output=True, env=dict(os.environ, CLAUDECODE="1"))
            self.assertEqual(r.returncode, 2)
            self.assertIn(b"Claude", r.stderr)
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_board_profiles(self):
        self.assertTrue({"prism50", "square240"}.issubset(install.environments()))

    @patch("prism_bridge.sys.platform", "linux")
    @patch("serial.tools.list_ports.comports")
    def test_only_native_acm(self, ports):
        import prism_bridge
        ports.return_value = [
            Mock(vid=0x303a, pid=0x1001, device="/dev/ttyACM0"),
            Mock(vid=0x1111, pid=0x1001, device="/dev/ttyACM1")]
        self.assertEqual(prism_bridge.discover(None), "/dev/ttyACM0")
        with self.assertRaises(ConnectionError):
            prism_bridge.discover("/dev/ttyACM1")

    def test_refuses_invalid_images(self):
        images = [(0, bytes(4096)), (32768, bytes(3072)), (57344, bytes(8192)),
                  (65536, bytes(8192))]
        with self.assertRaises(RuntimeError):
            install.validate(images)
        head = bytes.fromhex("e905022f00000000000000000500")
        payload = head + bytes(9) + b"\x01" + bytes(8192)
        image = payload + hashlib.sha256(payload).digest()
        images[0] = (0, image)
        images[-1] = (65536, image[:-1])
        with self.assertRaisesRegex(RuntimeError, "摘要|digest"):
            install.validate(images)
        images[-1] = (65536, image)
        with self.assertRaisesRegex(RuntimeError, "分区|partition"):
            install.validate(images)

    @patch("install.validate")
    def test_changes_to_ota_need_a_second_confirmation(self, validate):
        data = bytearray(install.FLASH_SIZE)
        parts = [(0, bytes(8192)), (32768, bytes(3072)), (57344, bytes(8192)),
                 (65536, bytes(4096))]
        self.assertEqual(install.plan(parts, data), parts[3:])
        data[0xe001] = 1
        with patch("builtins.input", return_value=""):
            with self.assertRaises(RuntimeError):
                install.plan(parts, data)
        with patch("builtins.input", return_value="LAYOUT"):
            self.assertEqual(install.plan(parts, data), parts)
        with self.assertRaises(RuntimeError):
            install.plan(parts, b"")

    def test_backup_rejects_different_chip_and_corruption(self):
        with tempfile.TemporaryDirectory() as root, patch.object(Path, "home", return_value=Path(root)):
            data = bytes(install.FLASH_SIZE)
            binfile = install.save_backup(data, "fixture")
            for file in (binfile, binfile.with_suffix(".json")):
                install.check_private_file(file)
                if os.name != "nt":
                    self.assertEqual(file.stat().st_mode & 0o777, 0o600)
            with self.assertRaises(RuntimeError):
                install.load_backup(binfile, "other")
            binfile.write_bytes(b"!" + data[1:])
            with self.assertRaises(RuntimeError):
                install.load_backup(binfile, "fixture")

    @patch("install.WINDOWS", True)
    @patch("install.subprocess.call", return_value=17)
    def test_windows_handoff_preserves_exit_code_and_paths(self, call):
        argv = ["install.py", "restore", "C:/Prism 测试/backup.bin", "--port", "COM12"]
        with patch.object(sys, "argv", argv), patch.object(sys, "prefix", str(install.ROOT)):
            with self.assertRaises(SystemExit) as raised:
                install.enter_venv()
        call.assert_called_once_with([str(install.PYTHON), "-B", str(install.ROOT / "install.py"), *argv[1:]])
        self.assertEqual(raised.exception.code, 17)

    def test_private_backup_check_precedes_writing_data(self):
        with tempfile.TemporaryDirectory() as root, patch.object(Path, "home", return_value=Path(root)):
            with patch("install.check_private_file", side_effect=PermissionError), self.assertRaises(PermissionError):
                install.save_backup(bytes(install.FLASH_SIZE), "fixture")
            self.assertTrue(all(p.stat().st_size == 0 for p in Path(root).rglob("*.bin")))


@unittest.skipUnless(find_spec("esptool"), "install requirements-build.txt for flash tests")
class FlashTests(unittest.TestCase):
    """Run the real backup, plan and restore flow against an in-memory C3."""

    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(patch.object(Path, "home", return_value=self.home))
        self.enterContext(patch("builtins.print"))
        self.reply = self.enterContext(patch("builtins.input", return_value="FLASH prism50"))
        self.enterContext(patch("prism_bridge.check_port"))
        self.rom = self.enterContext(patch("esptool.targets.esp32c3.ESP32C3ROM"))
        self.serial = self.enterContext(patch("serial.Serial"))
        if not install.WINDOWS:
            self.ioctl = self.enterContext(patch("fcntl.ioctl"))
        self.chip = self.rom.return_value
        self.chip.get_chip_id.return_value = 5
        self.chip.get_flash_encryption_enabled.return_value = False
        self.chip.get_secure_boot_enabled.return_value = False
        self.chip.read_mac.return_value = bytes(range(6))
        self.device = install.digest(bytes(range(6)))
        self.esp = self.enterContext(patch("esptool.run_stub")).return_value
        self.esp.flash_id.return_value = 0x164000
        self.enterContext(patch("esptool.attach_flash"))
        self.reset = self.enterContext(patch("esptool.reset_chip"))
        self.read = self.enterContext(patch("esptool.read_flash", side_effect=self._read))
        self.write = self.enterContext(patch("esptool.write_flash", side_effect=self._write))
        self.verify = self.enterContext(patch("esptool.verify_flash", side_effect=self._verify))
        self.enterContext(patch("install.validate"))  # Synthetic sections, no vendor binaries.
        self.flash = bytearray(install.FLASH_SIZE)
        self.images = [(0, bytes(8192)), (0x8000, bytes(3072)), (0xe000, bytes(8192)),
                       (install.APP_OFFSET, b"A" * 4096)]
        self.events = []

    def _read(self, esp, offset, length, no_progress):
        self.assertIs(esp, self.esp)
        self.events.append(("read", offset, length))
        return bytes(self.flash[offset:offset + length])

    def _verify(self, esp, targets):
        self.assertIs(esp, self.esp)
        for offset, blob in targets:
            self.events.append(("verify", offset, len(blob)))
            self.assertTrue(self.flash[offset:offset + len(blob)] == blob)

    def _write(self, esp, targets, no_progress):
        self.assertIs(esp, self.esp)
        backup = max((self.home / ".codex-prism/backups").glob("*.bin"))
        self.assertTrue(install.load_backup(backup, self.device) == self.flash)
        for offset, blob in targets:
            self.events.append(("write", offset, len(blob)))
            self.flash[offset:offset + len(blob)] = blob

    def upgrade(self):
        install.flash("fixture", images=self.images, profile="prism50")

    def test_matching_layout_upgrades_app_only_after_verified_backup(self):
        self.upgrade()
        self.serial.assert_called_once_with("fixture", 115200, timeout=.5, exclusive=True)
        usb = self.serial.return_value.__enter__.return_value
        if not install.WINDOWS:
            import termios
            self.ioctl.assert_called_once_with(usb.fileno.return_value, termios.TIOCEXCL)
        self.rom.assert_called_once_with(usb)
        self.assertEqual(self.events, [
            ("read", 0, install.FLASH_SIZE), ("verify", 0, install.FLASH_SIZE),
            ("write", 0x10000, 4096), ("verify", 0x10000, 4096), ("read", 0x10000, 4096)])
        self.assertEqual(self.flash[0x10000:0x11000], self.images[-1][1])
        self.reset.assert_called_once_with(self.esp)

    @patch("install.WINDOWS", True)
    def test_windows_flash_uses_exclusive_com_handle_without_ioctl(self):
        with patch("install.save_backup", side_effect=PermissionError), self.assertRaises(PermissionError):
            install.flash("COM12", images=self.images, profile="prism50")
        self.serial.assert_called_once_with("COM12", 115200, timeout=.5, exclusive=True)
        self.chip.connect.assert_called_once_with("usb-reset")
        if hasattr(self, "ioctl"):
            self.ioctl.assert_not_called()
        self.write.assert_not_called()
        self.reset.assert_called_once_with(self.esp)

    def test_declined_layout_change_keeps_backup_and_does_not_write(self):
        self.flash[0xe000] = 1
        self.reply.side_effect = ["FLASH prism50", ""]
        with self.assertRaisesRegex(RuntimeError, "取消|Canceled"):
            self.upgrade()
        self.assertEqual(self.events, [("read", 0, install.FLASH_SIZE),
                                      ("verify", 0, install.FLASH_SIZE)])
        self.write.assert_not_called()
        self.reset.assert_called_once_with(self.esp)

    def test_unsupported_target_stops_before_backup(self):
        for method, value in [(self.chip.get_chip_id, 6),
                              (self.chip.get_flash_encryption_enabled, True),
                              (self.chip.get_secure_boot_enabled, True),
                              (self.esp.flash_id, 0x174000)]:
            with self.subTest(method=method):
                previous = method.return_value
                method.return_value = value
                with self.assertRaises(RuntimeError):
                    self.upgrade()
                method.return_value = previous
                self.reply.assert_not_called()
                self.read.assert_not_called()
                self.write.assert_not_called()

    def test_backup_failure_aborts_before_write(self):
        with patch("install.save_backup", side_effect=OSError("backup failed")):
            with self.assertRaisesRegex(OSError, "backup failed"):
                self.upgrade()
        self.write.assert_not_called()
        self.reset.assert_called_once_with(self.esp)

    def test_failed_board_verification_aborts_before_write(self):
        self.verify.side_effect = RuntimeError("verification failed")
        with self.assertRaisesRegex(RuntimeError, "verification failed"):
            self.upgrade()
        self.write.assert_not_called()
        self.reset.assert_called_once_with(self.esp)

    def test_readback_mismatch_fails_even_after_hash_check(self):
        self.read.side_effect = [bytes(self.flash), bytes(4096)]
        with self.assertRaisesRegex(RuntimeError, "回读|Readback"):
            self.upgrade()
        self.assertEqual(self.verify.call_count, 2)
        self.reset.assert_called_once_with(self.esp)

    def test_restore_backs_up_current_image_before_replacing_all_flash(self):
        original = b"R" * install.FLASH_SIZE
        backup = install.save_backup(original, self.device)
        self.reply.return_value = "RESTORE"
        install.flash("fixture", restore=backup)
        self.assertEqual(self.events, [(action, 0, install.FLASH_SIZE)
                                       for action in ("read", "verify", "write", "verify", "read")])
        self.assertTrue(self.flash == original)
        self.reset.assert_called_once_with(self.esp)
