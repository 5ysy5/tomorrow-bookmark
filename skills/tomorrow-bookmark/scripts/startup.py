"""First-run project selection for the Windows application."""
from pathlib import Path


def last_project(projects):
    for entry in projects:
        if not isinstance(entry, str):
            continue
        try:
            path = Path(entry)
            if path.is_absolute() and path.is_dir():
                return path.resolve()
        except (OSError, ValueError):
            continue
    return None


def choose(settings, force=False):
    from PyQt5.QtCore import Qt, QStandardPaths
    from PyQt5.QtGui import QPixmap
    from PyQt5.QtWidgets import QDialog, QFileDialog, QLabel, QPushButton, QVBoxLayout
    if not force:
        recent = last_project(settings.value("projects", [], type=list))
        if recent:
            return recent
    window = QDialog()
    window.setWindowTitle("小猫书签 · Tomorrow Bookmark")
    window.setFixedWidth(398)
    window.setStyleSheet("""
        QDialog {background:#fff9f4}
        QLabel {font:14px 'Microsoft YaHei UI';color:#67504a}
        #heading {font-size:21px;font-weight:bold}
        QPushButton {padding:11px;border:1px solid #dbbfba;border-radius:10px;
          background:#f6d7d8;font:15px 'Microsoft YaHei UI';color:#573f39}
        #local {background:#e6edf6;border-color:#ccd5e1}
        QPushButton:hover, #local:hover {background:#f0c1c6}
    """)
    layout = QVBoxLayout(window)
    layout.setContentsMargins(26, 22, 26, 26)
    layout.setSpacing(13)
    cat = QLabel()
    cat.setAlignment(Qt.AlignCenter)
    artwork = Path(__file__).resolve().parents[1] / "assets/desktop-cat.png"
    cat.setPixmap(QPixmap(str(artwork)).scaledToWidth(225, Qt.SmoothTransformation))
    layout.addWidget(cat)
    heading = QLabel("从哪里开始记？")
    heading.setObjectName("heading")
    layout.addWidget(heading)
    note = QLabel("选择文件夹后，小猫会在本机检查项目变动。保存时会写入书签、状态和历史。也可以先用独立的个人便签。")
    note.setWordWrap(True)
    layout.addWidget(note)
    folder = QPushButton("选择项目文件夹")
    local = QPushButton("先用个人便签")
    local.setObjectName("local")
    layout.addWidget(folder)
    layout.addWidget(local)
    chosen = []

    def select(personal=False):
        if personal:
            path = Path(QStandardPaths.writableLocation(QStandardPaths.GenericDataLocation)) / "TomorrowBookmark" / "Notes"
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError:
                note.setText("无法创建个人便签目录，请选择可写的项目文件夹。")
                return
        else:
            value = QFileDialog.getExistingDirectory(window, "选择项目文件夹", str(Path.home()))
            if not value:
                return
            path = Path(value)
        chosen.append(path.resolve())
        window.accept()

    folder.clicked.connect(lambda: select(False))
    local.clicked.connect(lambda: select(True))
    return chosen[0] if window.exec_() and chosen else None
