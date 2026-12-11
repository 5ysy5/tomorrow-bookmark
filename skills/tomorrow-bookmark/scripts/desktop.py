"""Optional Windows companion for the project bookmark. Requires PyQt5."""
import argparse
import json
import os
import time
from math import sin, cos, pi
from pathlib import Path
import subprocess
import sys
import tempfile
import threading

if __name__ == "__main__" and sys.version_info < (3, 9):
    raise SystemExit("桌面小猫需要 Python 3.9 或更高版本。请先安装或切换 Python。")

# Qt 5's inferred plugin directory can lose non-ASCII characters on Windows.
_plugins = Path(sys.executable).parent / "PyQt5/Qt5/plugins"
if (_plugins / "platforms/qwindows.dll").is_file():
    os.environ["QT_PLUGIN_PATH"] = str(_plugins)

from PyQt5.QtCore import QElapsedTimer, QLockFile, QPoint, QPointF, QSettings, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QColor, QCursor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PyQt5.QtWidgets import QApplication, QFileDialog, QLabel, QMenu, QSystemTrayIcon

from bookmark import project_key, running, status
from deskmenu import Controls

ASSETS = Path(__file__).resolve().parents[1] / "assets"
REACTIONS = {
    "pet": (2900, "呼噜呼噜，再摸一下嘛～"),
    "feed": (3600, "咔嚓！小鱼饼干真香。"),
    "play": (10000, "点一下毛线球，帮我接住它！"),
    "caught": (2000, "接住啦！再来一回？"),
}
PHASES = {
    "running": ("进行中", "我在核对上次那一步啦"),
    "paused": ("已暂停", "项目暂停中，右键可以恢复"),
    "empty": ("未夹书签", "还没有书签，双击看看吧"),
    "saved": ("已保存", "进度记好啦，安心休息吧"),
    "stale": ("待核对", "项目有变化，记得核对书签"),
    "blocked": ("有卡点", "遇到卡点了，双击看看吧"),
    "done": ("已完成", "这一步完成啦！"),
    "unknown": ("待查看", "暂时读不到书签"),
}


def screen_area(point):
    return (QApplication.screenAt(point) or QApplication.primaryScreen()).availableGeometry()


def bounded(widget, point, area):
    return QPoint(max(area.left(), min(point.x(), area.right() + 1 - widget.width())),
                  max(area.top(), min(point.y(), area.bottom() + 1 - widget.height())))


class Bubble(QLabel):
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(QColor("#fff9f2"))
        painter.setPen(QColor("#deb9b1"))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 14, 14)
        painter.end()
        super().paintEvent(event)


class Cat(QLabel):
    result = pyqtSignal(object)

    def __init__(self, root, settings):
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.root, self.settings = root, settings
        self.projects = list(dict.fromkeys([root] + [Path(p) for p in
                             settings.value("projects", [], type=list) if isinstance(p, str) and Path(p).is_absolute()]))
        self.paused = {Path(p) for p in settings.value("paused", [], type=list) if isinstance(p, str)}
        self.phases = {}
        self.stamps = {}
        self.reading = set()
        self.gaze = None
        self.dragging = False
        self.focus_until = 0
        self.last_cursor = None
        self.last_move = 0
        self.setWindowTitle("桌面小猫 · " + root.name)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("长按摸头 · 右键喂食或玩耍 · 单击看进度 · 双击打开书签")
        image = QPixmap(str(ASSETS / "desktop-cat.png"))
        if image.isNull():
            raise FileNotFoundError(ASSETS / "desktop-cat.png")
        # Original sprite's content rectangle, leaving a small transparent margin.
        sheet = QPixmap(str(ASSETS / "cat-interactions.png"))
        if sheet.isNull():
            raise FileNotFoundError(ASSETS / "cat-interactions.png")
        self.poses = {"sleep": image.copy(235, 37, 1502, 729),
                      "pet": sheet.copy(33, 19, 952, 479),
                      "feed": sheet.copy(35, 526, 957, 471),
                      "play": sheet.copy(30, 1038, 961, 471)}
        atlas = QPixmap(str(ASSETS / "cat-states.png"))
        self.poses.update(empty=atlas.copy(60, 42, 503, 534), done=atlas.copy(689, 41, 514, 553),
                          blocked=atlas.copy(86, 632, 473, 596), running=atlas.copy(680, 658, 502, 573),
                          lift=QPixmap(str(ASSETS / "lift.png")), watch=self.poses["play"])
        self.setAlignment(Qt.AlignHCenter | Qt.AlignBottom)
        self.action = "sleep"
        self.elapsed = QElapsedTimer()
        self.effects = QTimer(self, interval=33)
        self.effects.timeout.connect(self.update)
        self.rest = QTimer(self, singleShot=True)
        self.rest.timeout.connect(self.finish)
        self.hold = QTimer(self, singleShot=True)
        self.hold.timeout.connect(self.pet_held)
        self.handled = False
        self.controls = Controls(self, settings)
        self.bubble = Bubble("", self, Qt.ToolTip | Qt.FramelessWindowHint |
                             Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.bubble.setAttribute(Qt.WA_ShowWithoutActivating)
        self.bubble.setAttribute(Qt.WA_TranslucentBackground)
        self.bubble.setStyleSheet("color:#655048;padding:8px 14px;font:13px 'Microsoft YaHei UI'")
        self.dismiss = QTimer(self, singleShot=True)
        self.dismiss.timeout.connect(self.bubble.hide)
        self.clicked = QTimer(self, singleShot=True)
        self.clicked.timeout.connect(self.ask)
        self.press = None
        self.phase = None
        self.requested = False
        self.result.connect(self.accept_result)
        self.setup_tray()
        self.resize_cat()
        pos = settings.value("position")
        if isinstance(pos, QPoint) and QApplication.screenAt(pos):
            self.place(pos, screen_area(pos))
        else:
            self.home()
        self.controls.size_slider.valueChanged.connect(self.resize_cat)
        self.controls.alpha_slider.valueChanged.connect(self.apply_options)
        self.controls.bubbles.toggled.connect(self.apply_options)
        self.controls.tracking.toggled.connect(self.apply_options)
        self.apply_options()
        self.poll = QTimer(self, interval=30000)
        self.poll.timeout.connect(self.refresh_all)
        self.poll.start()
        self.clock = QTimer(self, interval=1000)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.follow = QTimer(self, interval=70)
        self.follow.timeout.connect(lambda: self.track(QCursor.pos()))
        self.follow.start()
        self.refresh_all()

    def display_phase(self):
        return "paused" if self.root in self.paused and self.phase != "running" else self.phase

    def pose_name(self):
        if self.dragging:
            return "lift"
        if self.action != "sleep":
            return "pet" if self.action == "caught" else self.action
        if self.gaze:
            return "watch"
        phase = self.display_phase()
        if phase == "paused":
            return "sleep"
        if self.focus_left() and phase not in ("blocked", "running", "done"):
            return "running"
        return {"blocked":"blocked", "stale":"blocked", "running":"running",
                "empty":"empty", "done":"done"}.get(phase, "sleep")

    def track(self, point):
        if point != self.last_cursor:
            self.last_cursor, self.last_move = point, time.monotonic()
        delta = point - self.geometry().topLeft() - QPoint(round(.27*self.width()), round(.6*self.height()))
        distance = max(18, (delta.x()**2 + delta.y()**2)**.5)
        watched = (self.controls.tracking.isChecked() and self.isVisible() and not self.controls.isVisible()
                   and not self.focus_left() and not self.dragging and not self.press
                   and self.action == "sleep" and distance < max(165, self.width()*1.65)
                   and time.monotonic() - self.last_move < 2.4)
        gaze = (delta.x()/distance, delta.y()/distance) if watched else None
        if bool(self.gaze) != bool(gaze):
            self.gaze = gaze
            self.draw_pose()
        elif gaze != self.gaze:
            self.gaze = gaze
            self.update()

    def paint_eyes(self):
        # The two iris centres are in the coordinates of the front-facing pose.
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        scale = min(self.width()/961, self.height()/471)
        painter.translate((self.width()-961*scale)/2, self.height()-471*scale)
        painter.scale(scale, scale)
        painter.setPen(Qt.NoPen)
        dx, dy = self.gaze
        for x, y in [(201,305), (338,278)]:
            painter.setBrush(QColor("#fff9f0"))
            painter.drawEllipse(QPointF(x,y), 38, 39)
            pupil = QPointF(x+10*dx, y+8*dy)
            painter.setBrush(QColor("#5c3729"))
            painter.drawEllipse(pupil, 28, 31)
            painter.setBrush(QColor("#995f3b"))
            painter.drawEllipse(pupil+QPointF(0,15), 18, 10)
            painter.setBrush(QColor("#fffdf8"))
            painter.drawEllipse(pupil+QPointF(-8,-11), 8, 8)
            painter.drawEllipse(pupil+QPointF(10,5), 3, 3)
        painter.end()

    def setup_tray(self):
        self.tray = QSystemTrayIcon(QIcon(str(ASSETS / "sakura-cat.png")), self)
        self.tray.setToolTip("小猫书签 · " + self.root.name)
        menu = QMenu(self)
        menu.addAction("显示小猫", self.recall)
        menu.addAction("隐藏小猫", self.hide_cat)
        menu.addAction("回到右下角", self.reset_position)
        menu.addAction("我的项目", self.show_projects)
        menu.addAction("打开书签", lambda: self.open_panel())
        menu.addSeparator()
        menu.addAction("退出桌面小猫", self.close)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self.recall() if reason in
                                    (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def recall(self):
        self.show()
        self.raise_()

    def hide_cat(self):
        if self.tray.isVisible():
            self.controls.hide()
            self.bubble.hide()
            self.hide()

    def reset_position(self):
        self.home()
        self.recall()

    def show_projects(self):
        self.recall()
        self.controls.popup(self)
        self.refresh_all()

    def pick_folder(self):
        folder = QFileDialog.getExistingDirectory(None, "选择书签项目", str(self.root.parent))
        if folder:
            self.choose_project(Path(folder))

    def choose_project(self, path):
        path = path.resolve()
        if not path.is_dir():
            self.say("找不到项目文件夹，请重新添加")
            return
        self.projects = [path] + [p for p in self.projects if p != path]
        self.root = path
        self.setWindowTitle("桌面小猫 · " + path.name)
        self.clicked.stop()
        self.bubble.hide()
        self.gaze = None
        self.finish()
        self.phase = None
        self.accept_phase(self.phases.get(path, "unknown"))
        self.save()
        self.refresh()
        if self.controls.bubbles.isChecked():
            self.say("当前项目 · " + (path.name or str(path))[:22])

    def remove_project(self, root):
        if root not in self.projects or len(self.projects) < 2:
            return
        if root == self.root:
            other = next((p for p in self.projects if p != root and p.is_dir()), None)
            if not other:
                self.say("请先添加可用的项目文件夹")
                return
            self.choose_project(other)
        self.projects.remove(root)
        self.phases.pop(root, None)
        self.paused.discard(root)
        self.save()

    def toggle_pause(self):
        if self.phase == "running":
            return
        self.paused.symmetric_difference_update({self.root})
        self.save()
        self.accept_phase(self.phase or "unknown")
        if self.controls.bubbles.isChecked():
            self.say("已暂停此项目的提醒" if self.root in self.paused else "已恢复项目提醒")

    def focus_left(self):
        return max(0, int(self.focus_until - time.monotonic() + .999))

    def toggle_focus(self):
        starting = not self.focus_left()
        self.focus_until = time.monotonic() + 1500 if starting else 0
        self.gaze = None
        self.tick_focus()
        self.draw_pose()
        if self.controls.bubbles.isChecked():
            self.say("专注 25 分钟，我来陪你读书" if starting else "专注已结束")

    def tick_focus(self):
        seconds = self.focus_left()
        if self.focus_until and not seconds:
            self.focus_until = 0
            self.draw_pose()
            if self.isVisible() and self.controls.bubbles.isChecked():
                self.say("25 分钟到啦，伸个懒腰吧！")
            elif self.tray.isVisible() and self.controls.bubbles.isChecked():
                self.tray.showMessage("小猫书签", "专注结束，休息一下吧。")
        self.controls.focus.setText("结束专注 · %02d:%02d" % divmod(seconds, 60)
                                    if seconds else "专注陪伴 · 25 分")

    def tick(self):
        self.tick_focus()
        for root in self.projects:
            if running(root):
                if self.phases.get(root) != "running":
                    if root == self.root:
                        self.accept_phase("running")
                    else:
                        self.phases[root] = "running"
                        self.controls.update_rows()
            elif self.phases.get(root) == "running":
                self.refresh(root)
            elif root not in self.paused:
                try:
                    stamp = (root / ".tomorrow-bookmark.json").stat().st_mtime_ns
                except OSError:
                    stamp = None
                if self.stamps.get(root, stamp) != stamp:
                    self.refresh(root)
                self.stamps[root] = stamp

    def refresh_all(self):
        for path in self.projects:
            if path == self.root or path not in self.phases or (path not in self.paused and self.controls.isVisible()):
                self.refresh(path)

    def place(self, pos, area):
        self.move(bounded(self, pos, area))

    def home(self):
        area = QApplication.primaryScreen().availableGeometry()
        self.place(QPoint(area.right() - self.width() - 35, area.bottom() + 1 - self.height()), area)
        self.save()

    def resize_cat(self):
        old = self.geometry()
        width = self.controls.size_slider.value()
        self.setFixedSize(width, round(width * 729 / 1502))
        self.draw_pose()
        self.place(QPoint(old.center().x() - width // 2, old.bottom() + 1 - self.height()),
                   screen_area(old.center()))
        if self.isVisible():
            self.save()

    def draw_pose(self):
        ratio = self.devicePixelRatioF()
        pose = self.poses[self.pose_name()]
        pix = pose.scaled(round(self.width() * ratio), round(self.height() * ratio),
                          Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pix.setDevicePixelRatio(ratio)
        self.setPixmap(pix)

    def react(self, kind):
        self.clicked.stop()
        self.hold.stop()
        self.requested = False
        self.action = kind
        self.draw_pose()
        self.elapsed.start()
        self.effects.start()
        duration, message = REACTIONS[kind]
        self.rest.start(duration)
        if self.controls.bubbles.isChecked():
            self.say(message)
            self.dismiss.start(min(duration, 4500))

    def finish(self):
        self.rest.stop()
        self.effects.stop()
        self.action = "sleep"
        self.draw_pose()

    def pet_held(self):
        if self.press is not None and not self.dragging:
            self.handled = True
            self.react("pet")

    def ball_radius(self):
        return max(10, round(self.width() * .083))

    def ball_center(self):
        # Roll from paw to tail. The horizontal speed eases at both ends.
        t = self.elapsed.elapsed() / 1000
        x = self.width() * (.5 - .39 * cos(pi * t / 1.85))
        y = self.height() - self.ball_radius() - 2 - 3 * abs(sin(t * pi * 1.62))
        return QPoint(round(x), round(y))

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.pose_name() == "watch":
            self.paint_eyes()
            return
        if self.action == "sleep":
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        if self.action == "play":
            center = self.ball_center()
            radius = self.ball_radius()
            painter.translate(center)
            painter.rotate(center.x() / radius * 180 / pi)
            painter.scale(radius / 12, radius / 12)
            painter.setBrush(QColor("#ed94aa"))
            painter.setPen(QPen(QColor("#a95269"), 1.2))
            painter.drawEllipse(QPointF(), 11.5, 11.5)
            painter.setBrush(Qt.NoBrush)
            painter.setPen(QPen(QColor("#ffe3df"), 1.3, cap=Qt.RoundCap))
            for x in (-9, -5, -1):
                strand = QPainterPath(QPointF(x, -6))
                strand.quadTo(x + 7, 0, x + 4, 9)
                painter.drawPath(strand)
            for y in (-6, -2, 2):
                strand = QPainterPath(QPointF(0, y - 3))
                strand.quadTo(5, y - 3, 10, y + 2)
                painter.drawPath(strand)
        else:
            # Hand-drawn hearts drift up over the back, clear of the face.
            heart = QPainterPath(QPointF(0, 5))
            heart.cubicTo(-12, -3, -4, -9, 0, -4)
            heart.cubicTo(4, -9, 12, -3, 0, 5)
            painter.setPen(QPen(QColor("#bb6676"), .9))
            painter.setBrush(QColor("#f49bae"))
            for i in range(3):
                t = (self.elapsed.elapsed() / 1450 - i / 3) % 1
                painter.save()
                painter.setOpacity(sin(pi * t))
                painter.translate(self.width() * (.65 + .115 * i + .02 * sin(6 * t)),
                                  self.height() * (.57 - .48 * t))
                factor = self.width() / 160 * (1 if i == 1 else .78)
                painter.scale(factor, factor)
                painter.rotate(13 * (i - 1))
                painter.drawPath(heart)
                painter.restore()
        painter.end()

    def apply_options(self):
        self.setWindowOpacity(self.controls.alpha_slider.value() / 100)
        if not self.controls.bubbles.isChecked():
            self.bubble.hide()
        if not self.controls.tracking.isChecked():
            self.gaze = None
            self.draw_pose()
        self.save()

    def save(self):
        self.settings.setValue("position", self.pos())
        self.settings.setValue("width", self.width())
        self.settings.setValue("opacity", self.controls.alpha_slider.value())
        self.settings.setValue("bubbles", self.controls.bubbles.isChecked())
        self.settings.setValue("tracking", self.controls.tracking.isChecked())
        self.settings.setValue("projects", [str(p) for p in self.projects])
        self.settings.setValue("paused", [str(p) for p in self.paused])

    def say(self, message):
        self.bubble.setText(message)
        self.bubble.adjustSize()
        shape = self.geometry()
        area = screen_area(shape.center())
        y = shape.top() - self.bubble.height() - 6
        if y < area.top():
            y = shape.bottom() + 6
        pos = QPoint(shape.center().x() - self.bubble.width() // 2, y)
        self.bubble.move(bounded(self.bubble, pos, area))
        self.bubble.show()
        self.dismiss.start(3800)

    def ask(self):
        self.requested = True
        self.refresh()

    def refresh(self, root=None):
        root = root or self.root
        if root in self.reading:
            return
        self.reading.add(root)

        def read():
            try:
                phase = status(root)["phase"] if root.is_dir() else "unknown"
            except (OSError, ValueError, RuntimeError, TypeError, KeyError):
                phase = "unknown"
            try:
                self.result.emit((root, phase))
            except RuntimeError:
                pass  # the desktop window closed while this scan was in flight

        threading.Thread(target=read, daemon=True).start()

    def accept_result(self, result):
        root, phase = result
        self.reading.discard(root)
        if root not in self.projects:
            return
        self.phases[root] = phase
        if root == self.root:
            self.accept_phase(phase)
        elif self.controls.isVisible():
            self.controls.update_rows()

    def accept_phase(self, phase):
        previous, self.phase = self.phase, phase
        self.phases[self.root] = phase
        label, message = PHASES.get(self.display_phase(), PHASES["unknown"])
        self.controls.update_rows()
        self.tray.setToolTip("小猫书签 · " + self.root.name + " · " + label)
        self.draw_pose()
        if self.isVisible() and self.controls.bubbles.isChecked() and (self.requested or
                (previous and previous != phase and not self.controls.isVisible() and
                 not self.focus_left() and self.root not in self.paused)):
            self.say(message)
        self.requested = False

    def open_panel(self, view=None):
        self.clicked.stop()
        self.hold.stop()
        self.finish()
        self.bubble.hide()
        try:
            cmd = [sys.executable, "-B", str(Path(__file__).with_name("bookmark.py")),
                   "open", "--project", str(self.root)]
            if view:
                cmd.extend(["--view", view])
            subprocess.Popen(cmd, cwd=self.root)
        except OSError:
            self.say("暂时无法打开书签")

    def mousePressEvent(self, event):
        self.bubble.hide()
        self.clicked.stop()
        self.hold.stop()
        if event.button() == Qt.RightButton:
            self.finish()
            self.controls.popup(self)
            self.refresh_all()
        elif event.button() == Qt.LeftButton:
            self.handled = False
            if self.action == "play":
                delta = event.pos() - self.ball_center()
                if QPoint.dotProduct(delta, delta) <= (self.ball_radius() + 6) ** 2:
                    self.react("caught")
                    self.handled = True
                    return
            self.press = event.globalPos()
            self.offset = self.press - self.pos()
            self.dragging = False
            self.hold.start(550)
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.press is None:
            return
        point = event.globalPos()
        if not self.dragging and (point - self.press).manhattanLength() >= QApplication.startDragDistance():
            self.dragging = True
            self.hold.stop()
            self.bubble.hide()
            self.finish()
        if self.dragging:
            self.place(point - self.offset, screen_area(point))

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.press is not None:
            self.hold.stop()
            self.press = None
            self.setCursor(Qt.OpenHandCursor)
            if self.dragging:
                self.dragging = False
                self.gaze = None
                self.draw_pose()
                self.save()
            elif not self.handled and self.action != "play":
                self.clicked.start(QApplication.doubleClickInterval())

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            if self.action in ("play", "caught"):
                self.mousePressEvent(event)
                return
            self.press = None
            self.setCursor(Qt.OpenHandCursor)
            self.open_panel()

    def closeEvent(self, event):
        self.tray.hide()
        self.follow.stop()
        self.clock.stop()
        self.hold.stop()
        self.effects.stop()
        self.rest.stop()
        self.dismiss.stop()
        self.controls.hide()
        self.bubble.hide()
        self.poll.stop()
        self.clicked.stop()
        self.save()
        self.settings.sync()
        super().closeEvent(event)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", type=Path)
    parser.add_argument("--choose", action="store_true")
    parser.add_argument("--panel", action="store_true")
    args = parser.parse_args()
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    app = QApplication(["tomorrow-bookmark"])
    app.setWindowIcon(QIcon(str(ASSETS / "sakura-cat.png")))
    settings = QSettings("TomorrowBookmark", "DesktopCat")
    from startup import choose
    first = not settings.contains("projects") and not args.project
    root = args.project.resolve() if args.project else choose(settings, args.choose)
    if root is None:
        return
    if not root.is_dir():
        from PyQt5.QtWidgets import QMessageBox
        QMessageBox.warning(None, "小猫书签", "找不到指定的项目文件夹。")
        return
    if args.panel:
        subprocess.Popen([sys.executable, "-B", str(Path(__file__).with_name("bookmark.py")),
                          "open", "--project", str(root)], cwd=root)
        return
    key = project_key(root)
    lock = QLockFile(str(Path(tempfile.gettempdir()) / "tomorrow-cat-manager.lock"))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        # Let this user's existing cat switch to the requested directory.
        settings.setValue("launch", json.dumps([time.time_ns(), str(root)]))
        settings.sync()
        return
    if not settings.contains("width"):
        old = QSettings("TomorrowBookmark", "Cat-" + key)
        for field in ("width", "opacity", "position", "bubbles", "tracking", "projects", "paused"):
            if old.contains(field):
                settings.setValue(field, old.value(field))
    settings.remove("launch")
    cat = Cat(root, settings)
    def check_launch():
        settings.sync()
        request = settings.value("launch")
        if request:
            settings.remove("launch")
            try:
                stamp, path = json.loads(request)
                if 0 <= time.time_ns() - stamp < 15000000000 and Path(path).is_absolute():
                    cat.recall()
                    cat.choose_project(Path(path))
            except (ValueError, TypeError, OSError):
                pass
    cat.clock.timeout.connect(check_launch)
    app.setQuitOnLastWindowClosed(False)
    cat.setAttribute(Qt.WA_DeleteOnClose)
    cat.destroyed.connect(app.quit)
    app.screenRemoved.connect(lambda _: cat.home())
    cat.show()
    if first:
        QTimer.singleShot(300, lambda: cat.say("右键管理项目 · 双击打开书签"))
    app.exec_()


if __name__ == "__main__":
    main()
