import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/tomorrow-bookmark/scripts"))
import bookmark
import panel


class BookmarkTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.book = self.root / bookmark.BOOK
        self.fields = {"课题": "项目", "进度": "已选样", "待解决": "待评估", "下一步": "读取[样本](样本.md)"}

    def test_missing_input_through_project_alias(self):
        nested = self.root / "subdir"
        nested.mkdir()
        alias = nested / ".."
        bookmark.save(self.root, self.fields, "")
        info = bookmark.status(alias)
        self.assertEqual(info["missing"], ["样本.md"])
        self.assertEqual(info["phase"], "blocked")
        self.assertFalse(info["canResume"])
        self.assertEqual(bookmark.project_key(alias), bookmark.project_key(self.root))

    def test_state_and_versions(self):
        self.assertEqual(bookmark.status(self.root)["phase"], "empty")
        bookmark.save(self.root, self.fields, "")
        self.assertEqual(bookmark.status(self.root)["phase"], "blocked")
        source = self.root / "样本.md"
        source.write_text("1")
        previous = bookmark.status(self.root)
        self.assertEqual(previous["phase"], "stale")
        self.assertEqual(previous["changed"], ["样本.md"])
        bookmark.save(self.root, self.fields, previous["revision"])
        self.assertEqual(bookmark.status(self.root)["phase"], "saved")
        source.write_text("123")
        self.assertEqual(bookmark.status(self.root)["phase"], "stale")
        source.unlink()
        self.assertEqual(bookmark.status(self.root)["missing"], ["样本.md"])
        self.book.write_text("other")
        with self.assertRaises(ValueError):
            bookmark.save(self.root, self.fields, previous["revision"])
        self.assertEqual(self.book.read_text(), "other")

    def test_legacy_and_reminder(self):
        self.book.write_text("# 研究书签\n- 课题：实验\n- 进度：已采样\n- 待解决：比较\n- 下一步：检查结果\n", encoding="utf8")
        before = self.book.read_bytes()
        self.assertTrue(bookmark.status(self.root)["legacy"])
        self.assertEqual(before, self.book.read_bytes())
        os.utime(self.book, (100, 100))
        (self.root / "new").write_text("x")
        event = {"session_id": "a", "hook_event_name": "UserPromptSubmit", "prompt": "检查这次实验"}
        self.assertFalse(bookmark.reminder(self.root, event))
        event["prompt"] = "今天就到这里"
        with tempfile.TemporaryDirectory() as reminders, patch.object(bookmark.tempfile, "gettempdir", return_value=reminders):
            self.assertIn("systemMessage", bookmark.reminder(self.root, event))
            event["hook_event_name"] = "PreCompact"
            self.assertFalse(bookmark.reminder(self.root, event))
            (self.root / "new").write_text("changed")
            self.assertIn("systemMessage", bookmark.reminder(self.root, event))
        self.assertEqual(before, self.book.read_bytes())

    def test_http_resume_and_conflict(self):
        (self.root / "样本.md").write_text("sample")
        server = panel.Panel(self.root)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = server.origin + server.prefix

        def post(route, body, origin=server.origin):
            req = Request(base + route, data=json.dumps(body).encode(),
                          headers={"Origin": origin, "Content-Type": "application/json"})
            with urlopen(req, timeout=4) as response:
                return json.load(response)

        with self.assertRaises(HTTPError) as denied:
            post("save", {}, origin="https://unrelated.invalid")
        self.assertEqual(denied.exception.code, 403)
        info = post("save", {"fields": self.fields, "revision": ""})
        changed = self.root / "notes"
        changed.write_text("new")
        with self.assertRaises(HTTPError):
            post("resume", {"token": info["token"]})
        with urlopen(base + "status", timeout=4) as response:
            info = json.load(response)
        finish = threading.Event()

        def stub(root):
            finish.wait(5)
            self.assertEqual(root, self.root)
            return {"phase": "done", "message": "已核对"}

        with patch.object(panel, "run_codex", side_effect=stub) as launch:
            self.assertEqual(post("resume", {"token": info["token"]})["phase"], "running")
            with self.assertRaises(HTTPError):
                post("resume", {"token": info["token"]})
            finish.set()
            for _ in range(100):
                if not server.running:
                    break
                threading.Event().wait(.02)
            launch.assert_called_once()
        self.assertEqual(server.snapshot()["phase"], "done")
        self.assertFalse(server.snapshot()["canResume"])
        self.assertEqual(server.snapshot()["message"], "已核对")
        changed.write_text("edited after success")
        self.assertFalse(server.snapshot()["canResume"])

    def test_codex_invocation_and_error(self):
        def fake_exec(args, **options):
            self.assertEqual(args[args.index("-C") + 1], str(self.root))
            self.assertEqual(options["cwd"], self.root)
            self.assertEqual(args[args.index("--sandbox") + 1], "workspace-write")
            self.assertIn("BOOKMARK.md", options["input"].decode())
            result = Path(args[args.index("--output-last-message") + 1])
            result.write_text('{"phase":"blocked","message":"缺少样本"}', encoding="utf8")
            return panel.subprocess.CompletedProcess(args, 0)

        with patch.object(panel, "find_codex", return_value=["codex"]), patch.object(panel.subprocess, "run", fake_exec):
            self.assertEqual(panel.run_codex(self.root)["phase"], "blocked")
        with patch.object(panel, "find_codex", return_value=["codex"]), patch.object(panel.subprocess, "run") as run:
            run.return_value.returncode = 1
            with self.assertRaisesRegex(ValueError, "续接中断"):
                panel.run_codex(self.root)

    def test_smart_draft_is_reviewable_and_keeps_prior_progress(self):
        (self.root / "样本.md").write_text("sample")
        bookmark.save(self.root, self.fields, "")
        raw = self.book.read_bytes()
        revision = bookmark.status(self.root)["revision"]
        bookmark.record(self.root, revision, "done", "已读完样本。", "比较两种切分方案。", "尚未对比")
        info = bookmark.status(self.root)
        draft = info["draft"]
        self.assertIn("已选样", draft["进度"])
        self.assertIn("已读完样本", draft["进度"])
        self.assertEqual(draft["下一步"], "比较两种切分方案。")
        self.assertEqual(draft["待解决"], "尚未对比")
        self.assertEqual(self.book.read_bytes(), raw)
        bookmark.record(self.root, revision, "blocked", "样本不可读")
        blocked = bookmark.status(self.root)
        self.assertIn("样本不可读", blocked["draft"]["待解决"])
        self.assertEqual(blocked["draft"]["下一步"], self.fields["下一步"])
        with self.assertRaises(ValueError):
            bookmark.save(self.root, draft, revision, token=info["token"])
        self.assertEqual(self.book.read_bytes(), raw)

    def test_history_and_restore_preserve_the_displaced_version(self):
        self.book.write_text("# 研究书签\n\n- 课题：旧项目\n- 进度：原始\n- 待解决：无\n- 下一步：检查\n附注保留\n", encoding="utf8")
        before = self.book.read_bytes()
        initial = bookmark.status(self.root)
        bookmark.save(self.root, self.fields, initial["revision"])
        saved = bookmark.status(self.root)
        versions = bookmark.history(self.root)["items"]
        self.assertEqual(len(versions), 1)
        self.assertEqual(versions[0]["fields"]["课题"], "旧项目")
        self.assertEqual(saved["count"], 0)
        version = versions[0]["id"]
        with self.assertRaises(ValueError):
            bookmark.restore(self.root, version, initial["revision"])
        with self.assertRaises(ValueError):
            bookmark.restore(self.root, "../BOOKMARK", saved["revision"])
        bookmark.restore(self.root, version, saved["revision"])
        self.assertIn("附注保留", self.book.read_text(encoding="utf8"))
        self.assertEqual(bookmark.status(self.root)["fields"]["进度"], "原始")
        items = bookmark.history(self.root)["items"]
        self.assertEqual([entry["fields"]["课题"] for entry in items], ["项目", "旧项目"])
        archived = self.root / bookmark.HISTORY / (version + ".md")
        self.assertEqual(archived.read_bytes(), before)
        archived.write_text("corrupt")
        with self.assertRaises(ValueError):
            bookmark.restore(self.root, version, bookmark.status(self.root)["revision"])
        self.assertEqual(bookmark.history(self.root)["damaged"], 1)


if __name__ == "__main__":
    unittest.main()
