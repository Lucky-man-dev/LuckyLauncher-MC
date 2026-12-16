from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QListView, QListWidget, QListWidgetItem,
                             QPushButton)
from PyQt5.QtCore import Qt, QSize, QUrl
from PyQt5.QtGui import QPixmap, QIcon, QDesktopServices
from core.i18n import I18n


class ScreenshotsWidget(QWidget):
    def __init__(self, game_dir, parent=None):
        super().__init__(parent)
        self.game_dir = Path(game_dir)
        self.shots_dir = self.game_dir / "screenshots"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        head = QHBoxLayout()
        lbl = QLabel(I18n.tr("screenshots_title", "Скриншоты"))
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        head.addWidget(lbl)
        head.addStretch()

        refresh = QPushButton(I18n.tr("content_btn_refresh", "Обновить"))
        refresh.clicked.connect(self._reload)
        head.addWidget(refresh)

        open_btn = QPushButton(I18n.tr("screenshots_open_folder", "Открыть папку"))
        open_btn.clicked.connect(self._open_folder)
        head.addWidget(open_btn)
        layout.addLayout(head)

        self.list = QListWidget()
        self.list.setViewMode(QListView.IconMode)
        self.list.setIconSize(QSize(180, 100))
        self.list.setSpacing(10)
        self.list.setResizeMode(QListView.Adjust)
        self.list.setWordWrap(True)
        self.list.setMovement(QListView.Static)
        self.list.itemDoubleClicked.connect(self._open_item)
        self.list.setStyleSheet(
            "QListWidget { background: transparent; border: none; }"
            "QListWidget::item { color: #cfcfd8; }"
            "QListWidget::item:selected { background: #1e1e24; color: #7ee8b0; }")
        layout.addWidget(self.list, 1)

        self._reload()

    def _reload(self):
        self.list.clear()
        if not self.shots_dir.is_dir():
            item = QListWidgetItem(I18n.tr("screenshots_empty", "Папка скриншотов пуста"))
            item.setFlags(Qt.NoItemFlags)
            self.list.addItem(item)
            return
        files = sorted(
            [f for f in self.shots_dir.iterdir()
             if f.is_file() and f.suffix.lower() in (".png", ".jpg", ".jpeg")],
            key=lambda f: f.stat().st_mtime, reverse=True)
        if not files:
            item = QListWidgetItem(I18n.tr("screenshots_no_shots", "Скриншотов нет"))
            item.setFlags(Qt.NoItemFlags)
            self.list.addItem(item)
            return
        for f in files:
            pix = QPixmap(str(f))
            if pix.isNull():
                continue
            thumb = pix.scaled(180, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            item = QListWidgetItem(QIcon(thumb), f.name)
            item.setData(Qt.UserRole, str(f))
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            self.list.addItem(item)

    def _open_item(self, item):
        path = item.data(Qt.UserRole)
        if path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def _open_folder(self):
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.shots_dir)))

    def stop(self):
        pass