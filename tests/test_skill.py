import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from package_skill import SKILL, FILES, build


class SkillReleaseTest(unittest.TestCase):
    def test_release_art_and_author(self):
        with tempfile.TemporaryDirectory() as tmp, ZipFile(build(Path(tmp))) as archive:
            files = set(archive.namelist())
            self.assertIn("tomorrow-bookmark/ui/spring-trellis.png", files)
            self.assertNotIn("tomorrow-bookmark/ui/floral-paper.jpg", files)
            self.assertIn(b'author: "5ysy5"', archive.read("tomorrow-bookmark/SKILL.md"))
            self.assertIn(b'spring-trellis.png', archive.read("tomorrow-bookmark/ui/index.html"))
            self.assertTrue(archive.read("tomorrow-bookmark/ui/spring-trellis.png").startswith(b"\x89PNG\r\n\x1a\n"))

    def test_requirements_before_install(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        skill = (SKILL / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("Python 3.9", readme.split("## 交给 Agent 安装")[0])
        self.assertIn("Python 3.9", skill)
        self.assertTrue(skill.startswith("---\nname: tomorrow-bookmark\n"))
        for text in (skill, readme):
            self.assertNotIn("runtime.ps1", text)
            self.assertNotIn("无需预装 Python", text)

    def test_install_archive_in_empty_project(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            project = root / "新项目"
            dest = project / ".agents/skills"
            with ZipFile(build(root)) as archive:
                self.assertEqual(set(archive.namelist()), {"tomorrow-bookmark/" + n for n in FILES})
                archive.extractall(dest)
            skill = dest / "tomorrow-bookmark"
            self.assertTrue((skill / "SKILL.md").is_file())
            self.assertTrue((skill / "assets/sakura-cat.png").is_file())
            before = set(project.rglob("*"))
            cmd = [sys.executable, "-B", "-S", str(skill / "scripts/bookmark.py"),
                   "status", "--project", str(project)]
            info = json.loads(subprocess.check_output(cmd, cwd=root))
            self.assertEqual(info["phase"], "empty")
            self.assertEqual(before, set(project.rglob("*")))
