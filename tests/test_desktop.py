import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/tomorrow-bookmark/scripts"))

try:
    from PyQt5.QtCore import QPoint, QRect, QSettings, Qt
    from PyQt5.QtWidgets import QApplication
    from PyQt5.QtTest import QTest
except ImportError:
    raise unittest.SkipTest("Optional desktop tests need PyQt5")

import desktop


class DesktopTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.settings = QSettings(str(self.root / "settings.ini"), QSettings.IniFormat)
        self.pet = desktop.Cat(self.root, self.settings)
        self.addCleanup(self.pet.close)
        self.pet.show()
        self.app.processEvents()

    def test_position_and_settings(self):
        p = self.pet
        self.assertTrue(p.testAttribute(Qt.WA_TranslucentBackground))
        self.assertTrue(p.windowFlags() & Qt.WindowStaysOnTopHint)
        self.assertTrue(p.pixmap().hasAlphaChannel())
        self.assertEqual(p.geometry().bottom(), self.app.primaryScreen().availableGeometry().bottom())
        self.assertTrue(0.4 < p.height() / p.width() < 0.55)
        p.controls.size_slider.setValue(210)
        p.controls.alpha_slider.setValue(72)
        p.controls.bubbles.setChecked(False)
        p.place(QPoint(-5000, 800), QRect(-1366, 0, 1366, 768))
        self.assertEqual(p.pos(), QPoint(-1366, 768 - p.height()))
        p.home()
        p.save()
        other = desktop.Cat(self.root, self.settings)
        self.addCleanup(other.close)
        self.assertEqual(other.width(), 210)
        self.assertAlmostEqual(other.windowOpacity(), .72, delta=.01)
        self.assertFalse(other.controls.bubbles.isChecked())
        self.assertEqual(other.pos(), p.pos())

    def test_clicks_and_menu(self):
        p = self.pet
        with patch.object(desktop.subprocess, "Popen") as launch:
            QTest.mouseClick(p, Qt.LeftButton)
            QTest.qWait(self.app.doubleClickInterval() + 100)
            self.assertTrue(p.bubble.isVisible())
            launch.assert_not_called()
            QTest.mouseDClick(p, Qt.LeftButton)
            self.assertEqual(launch.call_count, 1)
            self.assertEqual(launch.call_args.args[0][-3:], ["open", "--project", str(self.root)])
        QTest.mouseClick(p, Qt.RightButton)
        self.assertTrue(p.controls.isVisible())
        self.assertTrue(self.app.primaryScreen().availableGeometry().contains(p.controls.geometry()))
        p.controls.close()

    def test_status_change_is_read_only(self):
        p = self.pet
        p.accept_phase("saved")
        p.bubble.hide()
        p.accept_phase("saved")
        self.assertFalse(p.bubble.isVisible())
        p.accept_phase("done")
        self.assertTrue(p.bubble.isVisible())
        self.assertIn("完成", p.bubble.text())
        p.controls.bubbles.setChecked(False)
        p.accept_phase("blocked")
        self.assertFalse(p.bubble.isVisible())
        self.assertFalse((self.root / "BOOKMARK.md").exists())

    def test_hold_and_release_does_not_open_bookmark(self):
        p = self.pet
        original = p.geometry()
        with patch.object(desktop.subprocess, "Popen") as launch:
            QTest.mousePress(p, Qt.LeftButton, pos=QPoint(40, 44))
            QTest.qWait(680)
            QTest.mouseRelease(p, Qt.LeftButton, pos=QPoint(40, 44))
            self.assertEqual(p.action, "pet")
            self.assertFalse(p.clicked.isActive())
            self.assertFalse(p.hold.isActive())
            launch.assert_not_called()
        self.assertEqual(p.geometry(), original)
        self.assertTrue(p.effects.isActive())
        p.finish()
        self.assertFalse(p.effects.isActive())
        self.assertEqual(p.action, "sleep")
        self.assertEqual(p.geometry(), original)

    def test_snack_ball_and_catch(self):
        p = self.pet
        p.controls.bubbles.setChecked(False)
        for kind in ("feed", "play"):
            QTest.mouseClick(p, Qt.RightButton)
            QTest.mouseClick(p.controls.buttons[kind], Qt.LeftButton)
            self.assertFalse(p.controls.isVisible())
            self.assertEqual(p.action, kind)
            self.assertFalse(p.bubble.isVisible())
            self.assertTrue(p.pixmap().hasAlphaChannel())
        point = p.ball_center()
        QTest.qWait(260)
        self.assertNotEqual(point, p.ball_center())
        QTest.mouseClick(p, Qt.LeftButton, pos=p.ball_center())
        self.assertEqual(p.action, "caught")
        self.assertFalse(p.clicked.isActive())
        QTest.qWait(2400)
        self.assertEqual(p.action, "sleep")
        self.assertFalse(p.effects.isActive())
        self.assertFalse((self.root / "BOOKMARK.md").exists())

    def test_drag_cancels_hold(self):
        from PyQt5.QtGui import QMouseEvent
        from PyQt5.QtCore import QEvent, QPointF
        p = self.pet
        QTest.mousePress(p, Qt.LeftButton, pos=QPoint(35, 40))
        point = QPoint(10, 10)
        self.app.sendEvent(p, QMouseEvent(QEvent.MouseMove, QPointF(point),
                           QPointF(p.mapToGlobal(point)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
        self.assertFalse(p.hold.isActive())
        self.assertEqual(p.pose_name(), "lift")
        QTest.mouseRelease(p, Qt.LeftButton)
        self.assertEqual(p.action, "sleep")
        self.assertFalse(p.clicked.isActive())
        self.assertEqual(p.pos(), self.settings.value("position"))

    def test_project_switch_focus_and_routes(self):
        p = self.pet
        other = self.root / "第二个项目"
        other.mkdir()
        p.choose_project(other)
        self.assertEqual(p.root, other)
        self.assertEqual(len(p.projects), 2)
        p.choose_project(other)
        self.assertEqual(len(p.projects), 2)
        p.accept_phase("done")
        self.assertEqual(p.pose_name(), "done")
        p.react("pet")
        p.accept_phase("blocked")
        p.finish()
        self.assertEqual(p.pose_name(), "blocked")
        with patch.object(desktop.subprocess, "Popen") as launch:
            p.open_panel("history")
            self.assertIn(str(other), launch.call_args.args[0])
            self.assertIn("history", launch.call_args.args[0])
        p.toggle_focus()
        self.assertGreater(p.focus_left(), 1400)
        p.toggle_focus()
        self.assertEqual(p.focus_left(), 0)
        p.remove_project(other)
        self.assertEqual(p.root, self.root)
        self.assertTrue(other.exists())

    def test_mouse_and_tray(self):
        p = self.pet
        p.accept_phase("saved")
        p.track(p.geometry().center() + QPoint(40, 0))
        self.assertTrue(p.gaze)
        self.assertEqual(p.pose_name(), "watch")
        p.track(QPoint(-10000,-10000))
        self.assertEqual(p.pose_name(), "sleep")
        p.hide()
        p.recall()
        self.assertTrue(p.isVisible())
        self.assertIn("小猫",p.tray.toolTip())
