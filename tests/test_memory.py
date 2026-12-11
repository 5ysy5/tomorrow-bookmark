import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/tomorrow-bookmark/scripts"))
import bookmark
import panel


class MemoryTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.fields = dict(课题="阅读", 进度="原稿", 待解决="需要复查", 下一步="核实样本")
        bookmark.save(self.root, self.fields, "")

    def test_memory_survives_save_and_compares(self):
        root = self.root
        old = bookmark.status(root)
        bookmark.record(root, old["revision"], "done", "抽样测试通过", "写总结", "暂无")
        bookmark.save(root, dict(self.fields, 进度="原稿和校订"), old["revision"])
        info = bookmark.status(root)
        self.assertFalse(info["canResume"])
        self.assertIn("抽样测试通过", info["daily"])
        self.assertIn("核实样本", info["context"])
        self.assertIn("已完成", info["check"])
        compare = bookmark.history(root)["items"][0]["diff"]
        self.assertEqual(compare["进度"], ["原稿", "原稿和校订"])
        self.assertNotIn("课题", compare)
        bookmark.save(root, dict(self.fields, 下一步="检查第二批"), info["revision"])
        info = bookmark.status(root)
        self.assertTrue(info["canResume"])
        self.assertIn("抽样测试通过", info["daily"])
        self.assertIn("需要复查", info["daily"])

    def test_running_visible_and_released(self):
        with bookmark.activity(self.root):
            self.assertEqual(bookmark.status(self.root)["phase"], "running")
            self.assertFalse(bookmark.status(self.root)["canResume"])
        self.assertEqual(bookmark.status(self.root)["phase"], "saved")

    @unittest.skipUnless(shutil.which("git"), "Git required")
    def test_git_evidence_is_not_completion(self):
        def git(*args):
            subprocess.run(["git","-c","user.name=Test","-c","user.email=test@example.invalid",
                            "-c","commit.gpgsign=false",*args], cwd=self.root, check=True,
                           stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        git("init")
        note = self.root / "notes.md"
        note.write_text("v1")
        git("add", "notes.md")
        git("commit","-m","baseline")
        before = bookmark.status(self.root)
        bookmark.save(self.root, self.fields, before["revision"])
        git("commit","--allow-empty","-m","核实样本")
        after = bookmark.status(self.root)
        self.assertEqual(after["phase"], "stale")
        self.assertTrue(after["canResume"])
        self.assertIn("核实样本", after["commits"][0])
        self.assertIn("Git",after["draft"]["进度"])
        self.assertIn("核实样本",after["daily"])
        self.assertNotEqual(before["token"],after["token"])

    def test_missing_and_result(self):
        before = bookmark.status(self.root)
        bookmark.save(self.root, dict(self.fields, 下一步="读[说明](missing.md)"), before["revision"])
        now = bookmark.status(self.root)
        self.assertIn("missing.md",now["check"])
        self.assertFalse(now["canResume"])
        self.assertIn("missing.md",now["daily"])
        self.assertNotIn(str(self.root),now["context"])

    def test_panel_launch_target(self):
        with patch.object(panel, "Panel") as cls, patch.object(panel.webbrowser,"open") as browser:
            host = cls.return_value.__enter__.return_value
            host.origin = "http://127.0.0.1:1"
            host.prefix = "/x/"
            host.running = False
            host.updated = -99999999
            panel.serve(self.root, "history")
            browser.assert_called_once_with(host.origin + host.prefix + "#history")
