import importlib.util
import io
from unittest.mock import patch
import os
import tempfile
import unittest
from pathlib import Path
import sys

MODULE_DIR = Path(__file__).parents[1] / "overlay/usr/share/savana"
sys.path.insert(0, str(MODULE_DIR))
MODULE = MODULE_DIR / "savana_bridge.py"
SPEC = importlib.util.spec_from_file_location("savana_bridge", MODULE)
bridge = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)


class FileOperationsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.source = self.root / "origem"
        self.dest = self.root / "destino"
        self.source.mkdir()
        self.dest.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def test_copy_file_without_overwrite(self):
        file = self.source / "relatorio.txt"
        file.write_text("conteudo", encoding="utf-8")
        copied = Path(bridge.fs_copy(str(file), str(self.dest)))
        self.assertEqual(copied.read_text(encoding="utf-8"), "conteudo")
        (self.dest / "relatorio.txt").write_text("existente", encoding="utf-8")
        copied_again = Path(bridge.fs_copy(str(file), str(self.dest)))
        self.assertEqual(copied_again.name, "relatorio.txt 2")
        self.assertEqual((self.dest / "relatorio.txt").read_text(encoding="utf-8"), "existente")

    def test_copy_directory_and_reject_recursive_copy(self):
        folder = self.source / "projeto"
        folder.mkdir()
        (folder / "a.txt").write_text("a", encoding="utf-8")
        copied = Path(bridge.fs_copy(str(folder), str(self.dest)))
        self.assertEqual((copied / "a.txt").read_text(encoding="utf-8"), "a")
        with self.assertRaises(ValueError):
            bridge.fs_copy(str(folder), str(folder))

    def test_move_and_collision(self):
        file = self.source / "arquivo.txt"
        file.write_text("x", encoding="utf-8")
        moved = Path(bridge.fs_move(str(file), str(self.dest)))
        self.assertTrue(moved.exists())
        with self.assertRaises(FileExistsError):
            bridge.fs_move(str(moved), str(self.dest))

    def test_search_is_case_insensitive_and_bounded(self):
        (self.source / "Manual Savana.txt").write_text("x", encoding="utf-8")
        (self.source / "outro.txt").write_text("x", encoding="utf-8")
        results = bridge.fs_search(str(self.source), "sAvAnA", 1)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["n"], "Manual Savana.txt")

    def test_installer_password_is_sent_only_through_stdin(self):
        class RecordingPipe:
            def __init__(self):
                self.data = bytearray()
                self.closed = False

            def write(self, value):
                self.data.extend(value)

            def close(self):
                self.closed = True

        pipe = RecordingPipe()
        process = type("Process", (), {"stdin": pipe, "terminate": lambda self: None})()
        old_log = bridge.LOG
        bridge.LOG = str(self.root / "install.log")
        try:
            with patch.object(bridge, "sh", side_effect=[(0, "disk"), (0, "")]):
                with patch.object(bridge.subprocess, "Popen", return_value=process) as popen:
                    result = bridge.install_start({
                        "disk": "/dev/sda",
                        "user": "savana",
                        "host": "savana-lion",
                        "password": "secret-value",
                        "confirmation": "APAGAR /dev/sda",
                    })
            self.assertEqual(result, {"ok": True})
            args, kwargs = popen.call_args
            self.assertIn("--password-stdin", args[0])
            self.assertEqual(kwargs["stdin"], bridge.subprocess.PIPE)
            self.assertNotIn("SAVANA_PASS", kwargs["env"])
            self.assertEqual(bytes(pipe.data), b"secret-value\\n")
            self.assertTrue(pipe.closed)
        finally:
            bridge.LOG = old_log

    def test_installer_rejects_multiline_password(self):
        with patch.object(bridge, "sh") as shell:
            result = bridge.install_start({
                "disk": "/dev/sda",
                "user": "savana",
                "host": "savana-lion",
                "password": "first\\nsecond",
                "confirmation": "APAGAR /dev/sda",
            })
        self.assertEqual(result, {"err": "dados inválidos"})
        shell.assert_not_called()

    def test_copy_directory_rejects_nested_symlinks(self):
        outside = self.root / "outside-secret.txt"
        outside.write_text("not part of selected folder", encoding="utf-8")
        folder = self.source / "project-with-link"
        folder.mkdir()
        (folder / "inside.txt").write_text("inside", encoding="utf-8")
        try:
            (folder / "outside-link.txt").symlink_to(outside)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            bridge.fs_copy(str(folder), str(self.dest))
        self.assertEqual(outside.read_text(encoding="utf-8"), "not part of selected folder")
        self.assertFalse((self.dest / folder.name).exists())

    def test_directory_listing_is_bounded(self):
        for index in range(bridge.MAX_DIRECTORY_ENTRIES + 2):
            (self.source / f"entry-{index:05d}").touch()
        result = bridge.fs_list(str(self.source))
        self.assertLessEqual(len(result["items"]), bridge.MAX_DIRECTORY_ENTRIES)
        self.assertTrue(result["truncated"])

    def test_raw_file_open_rejects_oversized_file(self):
        oversized = self.source / "oversized.bin"
        with oversized.open("wb") as stream:
            stream.truncate(bridge.MAX_RAW_BYTES + 1)
        with self.assertRaises(ValueError):
            bridge.open_raw_file(str(oversized))

    def test_request_body_reader_enforces_size_and_json_object(self):
        with self.assertRaises(ValueError):
            bridge.read_json_body(io.BytesIO(b"x"), bridge.MAX_REQUEST_BYTES + 1)
        with self.assertRaises(ValueError):
            bridge.read_json_body(io.BytesIO(b"[]"), 2)
        self.assertEqual(bridge.read_json_body(io.BytesIO(b'{"ok":true}'), 11), {"ok": True})

    def test_bridge_rejects_remote_host_and_origin(self):
        self.assertTrue(bridge.request_origin_allowed("127.0.0.1:8765", "null"))
        self.assertTrue(bridge.request_origin_allowed("localhost:8765", None))
        self.assertFalse(bridge.request_origin_allowed("evil.example", "null"))
        self.assertFalse(bridge.request_origin_allowed("127.0.0.1:8765", "https://evil.example"))

    def test_search_requires_query(self):
        with self.assertRaises(ValueError):
            bridge.fs_search(str(self.source), "  ")

    def test_restore_rejects_path_traversal(self):
        old_trash, old_home = bridge.TRASH, bridge.HOME
        try:
            bridge.TRASH = str(self.root / "trash")
            bridge.HOME = str(self.root / "home")
            (self.root / "trash/files").mkdir(parents=True)
            (self.root / "trash/info").mkdir(parents=True)
            with self.assertRaises(ValueError):
                bridge.restore("../../outside")
            with self.assertRaises(ValueError):
                bridge.restore("..\\outside")
            self.assertFalse((self.root / "outside").exists())
        finally:
            bridge.TRASH, bridge.HOME = old_trash, old_home

    def test_restore_moves_only_named_trash_item(self):
        old_trash, old_home = bridge.TRASH, bridge.HOME
        try:
            bridge.TRASH = str(self.root / "trash")
            bridge.HOME = str(self.root / "home")
            (self.root / "trash/files").mkdir(parents=True)
            (self.root / "trash/info").mkdir(parents=True)
            (self.root / "home").mkdir()
            (self.root / "trash/files/arquivo.txt").write_text("restaurado")
            bridge.restore("arquivo.txt")
            self.assertEqual((self.root / "home/arquivo.txt").read_text(), "restaurado")
            self.assertFalse((self.root / "trash/files/arquivo.txt").exists())
        finally:
            bridge.TRASH, bridge.HOME = old_trash, old_home

    def test_symlink_copy_is_rejected(self):
        target = self.source / "target.txt"
        target.write_text("x", encoding="utf-8")
        link = self.source / "link.txt"
        try:
            link.symlink_to(target)
        except OSError:
            self.skipTest("symlinks unavailable")
        with self.assertRaises(ValueError):
            bridge.fs_copy(str(link), str(self.dest))


if __name__ == "__main__":
    unittest.main()
