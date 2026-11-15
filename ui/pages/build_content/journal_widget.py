from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QTextCursor


class JournalWidget(QWidget):
    def __init__(self, game_dir, parent=None):
        super().__init__(parent)
        self.game_dir = Path(game_dir)
        self.log_path = self.game_dir / "logs" / "latest.log"
        self._last_mtime = 0

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        head = QHBoxLayout()
        lbl = QLabel("Журнал Minecraft")
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        head.addWidget(lbl)
        head.addStretch()

        self.autoscroll = QPushButton("Автоскролл: вкл")
        self.autoscroll.setCheckable(True)
        self.autoscroll.setChecked(True)
        self.autoscroll.toggled.connect(self._toggle_autoscroll)
        head.addWidget(self.autoscroll)

        refresh = QPushButton("Обновить")
        refresh.clicked.connect(self._reload)
        head.addWidget(refresh)

        open_btn = QPushButton("Открыть папку логов")
        open_btn.clicked.connect(self._open_logs)
        head.addWidget(open_btn)

        layout.addLayout(head)

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(QFont("Consolas", 10))
        self.text.setStyleSheet(
            "QPlainTextEdit { background: #0d0d10; color: #e0e0e0; "
            "border: 1px solid #2a2a32; border-radius: 8px; padding: 8px; }")
        layout.addWidget(self.text, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._reload)
        self._timer.start(800)

        self._reload(force=True)

    def _toggle_autoscroll(self, on):
        self.autoscroll.setText(f"Автоскролл: {'вкл' if on else 'выкл'}")

    def _reload(self, force=False):
        if not self.log_path.is_file():
            if force and self.text.toPlainText() == "":
                self.text.setPlainText(
                    "Лог не найден. Запустите игру, чтобы появился latest.log.")
            return
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return
        if not force and mtime == self._last_mtime:
            return
        self._last_mtime = mtime

        try:
            with open(self.log_path, "r", encoding="utf-8",
                      errors="replace") as f:
                content = f.read()
        except Exception as e:
            self.text.setPlainText(f"Не удалось прочитать лог: {e}")
            return

        sb = self.text.verticalScrollBar()
        at_bottom = (sb.value() >= sb.maximum() - 2)

        self.text.setPlainText(content)
        if at_bottom and self.autoscroll.isChecked():
            self.text.moveCursor(QTextCursor.End)
            sb.setValue(sb.maximum())

    def _open_logs(self):
        from PyQt5.QtGui import QDesktopServices
        from PyQt5.QtCore import QUrl
        logs = self.game_dir / "logs"
        logs.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(logs)))

    def stop(self):
        self._timer.stop()