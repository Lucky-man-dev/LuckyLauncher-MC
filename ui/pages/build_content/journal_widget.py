from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QPlainTextEdit)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont, QTextCursor
from ui.theme import load_theme
from core.config import Config
from core.i18n import I18n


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
        lbl = QLabel(I18n.tr("journal_title", "Журнал Minecraft"))
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        head.addWidget(lbl)
        head.addStretch()

        self.autoscroll = QPushButton(I18n.tr("journal_autoscroll_on", "Автоскролл: вкл"))
        self.autoscroll.setCheckable(True)
        self.autoscroll.setChecked(True)
        self.autoscroll.toggled.connect(self._toggle_autoscroll)
        head.addWidget(self.autoscroll)

        refresh = QPushButton(I18n.tr("content_btn_refresh", "Обновить"))
        refresh.clicked.connect(self._reload)
        head.addWidget(refresh)

        open_btn = QPushButton(I18n.tr("journal_open_logs", "Открыть папку логов"))
        open_btn.clicked.connect(self._open_logs)
        head.addWidget(open_btn)

        layout.addLayout(head)

        theme = load_theme(Config().get("theme", "dark"))

        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.text.setFont(QFont("Consolas", 10))
        self.text.setStyleSheet(
            f"QPlainTextEdit {{ background: {theme['bg']}; color: {theme['text']}; "
            f"border: 1px solid {theme['border']}; border-radius: 8px; padding: 8px; }}"
        )
        layout.addWidget(self.text, 1)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._reload)
        self._timer.start(800)

        self._reload(force=True)

    def _toggle_autoscroll(self, on):
        key = "journal_autoscroll_on" if on else "journal_autoscroll_off"
        default = "Автоскролл: вкл" if on else "Автоскролл: выкл"
        self.autoscroll.setText(I18n.tr(key, default))

    def _reload(self, force=False):
        if not self.log_path.is_file():
            if force and self.text.toPlainText() == "":
                self.text.setPlainText(I18n.tr(
                    "journal_no_log", "Лог не найден. Запустите игру, чтобы появился latest.log."))
            return
        try:
            mtime = self.log_path.stat().st_mtime
        except OSError:
            return
        if not force and mtime == self._last_mtime:
            return
        self._last_mtime = mtime

        try:
            with open(self.log_path, "r", encoding="utf-8", errors="replace") as f:
                content = f.read()
        except Exception as e:
            self.text.setPlainText(I18n.tr("journal_read_error", "Не удалось прочитать лог: {err}").format(err=e))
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