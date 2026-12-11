"""Project switcher and settings pages for the desktop companion."""
from pathlib import Path
from PyQt5.QtCore import Qt, QTimer, QSize
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt5.QtWidgets import (QWidget, QApplication, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout,
                             QLabel, QPushButton, QCheckBox, QSlider, QScrollArea, QSizePolicy)

LABELS = {"empty":"未夹书签", "saved":"已保存", "done":"已完成", "running":"进行中",
          "stale":"待核对", "blocked":"有卡点", "unknown":"待查看","paused":"已暂停"}
COLORS = {"running":"#93d8af", "done":"#f6b4c4", "paused":"#b9c7ed", "stale":"#eac685",
          "blocked":"#f1a68c", "saved":"#b4d1ec"}
STYLE = """
#card { background:#29282e; border:1px solid #514d55; border-radius:15px }
QLabel, QPushButton, QCheckBox { color:#f6f1ee; font:14px 'Microsoft YaHei UI' }
QPushButton { padding:6px 8px; border:none; border-radius:7px; text-align:left }
QPushButton:hover, QPushButton:focus { background:#454553 }
QPushButton:disabled {color:#918d9b}
#title {font-size:16px;font-weight:bold}
#phase, #exit {color:#f2bbc9}
#sub {font-size:12px;color:#c1c6d6}
#active {background:#424151;color:#fdd1db}
#rule {background:#484650}
QScrollArea, QScrollArea > QWidget > QWidget {background:transparent;border:none}
QScrollBar:vertical {background:#38363f;width:6px}
QScrollBar::handle:vertical {background:#817884;border-radius:3px;min-height:18px}
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical {height:0}
QSlider::groove:horizontal {height:5px;border-radius:2px;background:#585861}
QSlider::sub-page:horizontal {background:#9bb9e3;border-radius:2px}
QSlider::handle:horizontal {width:14px;margin:-5px 0;border-radius:7px;background:#c4dbfa}
QCheckBox::indicator {width:15px;height:15px;border-radius:8px;background:#63626d}
QCheckBox::indicator:checked {background:#adccf7;border:3px solid #4a607b;width:11px;height:11px}
"""


class Controls(QWidget):
    def __init__(self, cat, settings):
        super().__init__(cat, Qt.Popup | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.cat = cat
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedWidth(298)
        frame = QFrame(self)
        frame.setObjectName("card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        self.setStyleSheet(STYLE)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(13, 11, 13, 12)
        layout.setSpacing(6)
        head = QHBoxLayout()
        layout.addLayout(head)
        icon = QLabel()
        icon.setPixmap(QPixmap(str(Path(__file__).resolve().parents[1] / "assets/sakura-cat.png"))
                       .scaledToWidth(31, Qt.SmoothTransformation))
        head.addWidget(icon)
        self.title = QLabel("小猫书签")
        self.title.setObjectName("title")
        head.addWidget(self.title, 1)
        self.phase = QLabel("待查看")
        self.phase.setObjectName("phase")
        head.addWidget(self.phase)
        self.main, self.options = QWidget(), QWidget()
        layout.addWidget(self.main)
        layout.addWidget(self.options)
        self.options.hide()
        home, prefs = QVBoxLayout(self.main), QVBoxLayout(self.options)
        for box in (home, prefs):
            box.setSpacing(4)
            box.setContentsMargins(0, 0, 0, 0)

        def separator(box):
            rule = QFrame()
            rule.setObjectName("rule")
            rule.setFixedHeight(1)
            box.addWidget(rule)

        def button(title, action, close=True):
            item = QPushButton(title)
            if close:
                item.clicked.connect(self.hide)
            item.clicked.connect(lambda _: action())
            return item

        separator(home)
        bar = QHBoxLayout()
        self.project_count = QLabel()
        self.project_count.setObjectName("sub")
        bar.addWidget(self.project_count, 1)
        bar.addWidget(button("＋ 添加项目", cat.pick_folder))
        home.addLayout(bar)
        self.listbox = QScrollArea()
        self.listbox.setWidgetResizable(True)
        self.listbox.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.listbox.setFrameShape(QFrame.NoFrame)
        home.addWidget(self.listbox)
        self.rows = {}
        self.pause = button("暂停项目", cat.toggle_pause)
        tools = QHBoxLayout()
        tools.addWidget(self.pause)
        tools.addWidget(button("打开书签", cat.open_panel))
        home.addLayout(tools)
        separator(home)
        grid = QGridLayout()
        home.addLayout(grid)
        self.routes = {}
        for i, (name, text) in enumerate([("edit","夹一枚书签"),("smart","智能更新"),
                                         ("history","历史书签"),("resume","从上次继续"),
                                         ("daily","今日总结"),("context","跨工具续接")]):
            item = button(text, lambda view=name: cat.open_panel(view))
            item.setStyleSheet("QPushButton {text-align:center;background:#37363f}"
                               "QPushButton:hover {background:#504b5a}")
            self.routes[name] = item
            grid.addWidget(item, i // 2, i % 2)
        separator(home)
        self.buttons = {}
        choices = QHBoxLayout()
        for kind, title, color in [("pet","摸摸头","#f6c2cf"),("feed","喂小鱼","#f9d6a4"),
                                   ("play","玩毛球","#bfdaff")]:
            item = button(title, lambda name=kind: cat.react(name))
            item.setStyleSheet("QPushButton {text-align:center; color:" + color + "}")
            self.buttons[kind] = item
            choices.addWidget(item)
        home.addLayout(choices)
        separator(home)
        bottom = QHBoxLayout()
        self.focus = button("专注陪伴 · 25 分", cat.toggle_focus)
        bottom.addWidget(self.focus, 1)
        bottom.addWidget(button("设置  ›", lambda: self.popup(cat, True), False))
        home.addLayout(bottom)
        separator(prefs)

        def slider(title, key, low, high, default, suffix):
            line = QHBoxLayout()
            label = QLabel(title)
            label.setFixedWidth(60)
            line.addWidget(label)
            control = QSlider(Qt.Horizontal)
            control.setRange(low, high)
            line.addWidget(control)
            value = QLabel()
            value.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            value.setObjectName("sub")
            value.setFixedWidth(46)
            line.addWidget(value)
            control.valueChanged.connect(lambda n: value.setText(f"{n}{suffix}"))
            control.setValue(settings.value(key, default, type=int))
            prefs.addLayout(line)
            return control

        self.size_slider = slider("大小", "width", 96, 300, 168, " px")
        self.alpha_slider = slider("不透明度", "opacity", 35, 100, 100, "%")
        for name, text in [("bubbles","书签和互动气泡"),("tracking","鼠标靠近时看向鼠标")]:
            check = QCheckBox(text)
            check.setChecked(settings.value(name, True, type=bool))
            setattr(self, name, check)
            prefs.addWidget(check)
        separator(prefs)
        prefs.addWidget(button("打开小猫书签", cat.open_panel))
        prefs.addWidget(button("回到右下角", cat.home))
        self.hide_button = button("隐藏到系统托盘", cat.hide_cat)
        prefs.addWidget(self.hide_button)
        exit_button = button("退出桌面小猫", cat.close)
        exit_button.setObjectName("exit")
        prefs.addWidget(exit_button)
        separator(prefs)
        prefs.addWidget(button("‹  返回我的项目", lambda: self.popup(cat), False))

    def rebuild(self):
        cat = self.cat
        self.rows.clear()
        self.project_count.setText("我的项目   " + str(len(cat.projects)))
        group = QWidget()
        box = QVBoxLayout(group)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(2)
        for root in cat.projects:
            row = QHBoxLayout()
            item = QPushButton()
            item.setFixedHeight(32)
            item.setIconSize(QSize(10, 10))
            item.status_label = QLabel(item)
            item.status_label.setAttribute(Qt.WA_TransparentForMouseEvents)
            item.status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            item.status_label.setGeometry(160, 0, 62, 32)
            item.setMinimumWidth(0)
            item.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
            if root == cat.root:
                item.setObjectName("active")
            item.setToolTip(str(root))
            item.clicked.connect(lambda _, path=root: self.switch(path))
            row.addWidget(item, 1)
            drop = QPushButton("×")
            drop.setFixedSize(27, 30)
            drop.setToolTip("从列表移除，不删除文件")
            drop.setEnabled(len(cat.projects) > 1)
            drop.clicked.connect(lambda _, path=root: self.forget(path))
            row.addWidget(drop)
            box.addLayout(row)
            self.rows[root] = item
        self.listbox.setWidget(group)
        self.listbox.setFixedHeight(34 * min(3, len(cat.projects)))
        self.update_rows()

    def switch(self, path):
        self.hide()
        self.cat.choose_project(path)

    def forget(self, path):
        self.hide()
        self.cat.remove_project(path)

    def update_rows(self):
        cat = self.cat
        for root, item in self.rows.items():
            phase = cat.phases.get(root, "unknown")
            if root in cat.paused and phase != "running":
                phase = "paused"
            name = root.name or str(root)
            if sum(1 for p in cat.projects if p.name == root.name) > 1:
                name = root.parent.name + "/" + name
            name = item.fontMetrics().elidedText(name, Qt.ElideMiddle, 129)
            color = COLORS.get(phase, "#c0becc")
            dot = QPixmap(24, 24)
            dot.fill(Qt.transparent)
            pen = QPainter(dot)
            pen.setRenderHint(QPainter.Antialiasing)
            pen.setBrush(QColor(color))
            pen.setPen(Qt.NoPen)
            pen.drawEllipse(2, 2, 20, 20)
            pen.end()
            item.setIcon(QIcon(dot))
            item.setText(name.replace("&","&&"))
            item.status_label.setText(LABELS.get(phase, "待查看"))
            item.status_label.setStyleSheet("color:" + color + ";font-size:13px")
        self.pause.setText("恢复项目" if cat.root in cat.paused else "暂停项目")
        self.pause.setEnabled(cat.phase != "running")
        self.routes["resume"].setEnabled(cat.root not in cat.paused)
        self.phase.setText(LABELS.get(cat.display_phase(), "待查看"))

    def popup(self, cat, options=False):
        self.rebuild()
        self.main.setVisible(not options)
        self.options.setVisible(options)
        self.title.setText("小猫设置" if options else "小猫书签")
        self.hide_button.setEnabled(cat.tray.isVisible())
        cat.tick_focus()
        self.adjustSize()
        shape = cat.geometry()
        area = (QApplication.screenAt(shape.center()) or QApplication.primaryScreen()).availableGeometry()
        y = shape.top() - self.height() - 8
        if y < area.top():
            y = shape.bottom() + 8
        x = shape.center().x() - self.width() // 2
        self.move(max(area.left(), min(x, area.right() + 1 - self.width())),
                  max(area.top(), min(y, area.bottom() + 1 - self.height())))
        self.show()
        self.raise_()
        QTimer.singleShot(0, self.ensure_current)

    def ensure_current(self):
        if self.cat.root in self.rows:
            self.listbox.ensureWidgetVisible(self.rows[self.cat.root], 0, 0)
