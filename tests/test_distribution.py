import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/tomorrow-bookmark/scripts"))
import panel
import bookmark


class DistributionTest(unittest.TestCase):
    def test_no_cli_can_use_bookmarks(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(panel, 'find_codex', side_effect=ValueError("missing")):
            root = Path(folder).resolve()
            bookmark.save(root, dict(课题="示例",进度="完成初稿",待解决="校对",下一步="检查引用"), "")
            with panel.Panel(root) as server:
                data = server.snapshot()
                self.assertFalse(data["hasCodex"])
                self.assertIn("检查引用", data["context"])
                self.assertIn("今日", data["daily"])
                self.assertTrue(data["editable"])

    def test_remember_last_valid_project(self):
        from startup import last_project
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder).resolve()
            self.assertEqual(last_project([str(first / 'moved'), str(first)]), first)
            self.assertIsNone(last_project(["", "relative", str(first / "missing")]))
