from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QPlainTextEdit)
from PyQt5.QtCore import QTimer
from ui.theme import load_theme
from core.config import Config
from core.i18n import I18n


class NotesWidget(QWidget):
    def __init__(self, build_dir, parent=None):
        super().__init__(parent)
        self.build_dir = Path(build_dir)
        self.notes_path = self.build_dir / "notes.txt"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        lbl = QLabel(I18n.tr("notes_title", "Заметки"))
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(lbl)

        hint = QLabel(I18n.tr("notes_hint", "Автосохранение в notes.txt в корне сборки."))
        hint.setStyleSheet("color: #9a9aa4; font-size: 11px;")
        layout.addWidget(hint)

        theme = load_theme(Config().get("theme", "dark"))

        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText(I18n.tr("notes_placeholder", "Ваши заметки о сборке…"))
        self.editor.setStyleSheet(
            f"QPlainTextEdit {{ background: {theme['bg']}; color: {theme['text']}; "
            f"border: 1px solid {theme['border']}; border-radius: 8px; padding: 8px; }}"
        )
        layout.addWidget(self.editor, 1)

        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._save)

        self.editor.textChanged.connect(self._on_text_changed)
        self._load()

    def _load(self):
        if self.notes_path.is_file():
            try:
                self.editor.setPlainText(self.notes_path.read_text(encoding="utf-8"))
            except Exception:
                pass

    def _on_text_changed(self):
        self._timer.start(800)

    def _save(self):
        try:
            self.notes_path.parent.mkdir(parents=True, exist_ok=True)
            self.notes_path.write_text(self.editor.toPlainText(), encoding="utf-8")
        except Exception:
            pass

    def stop(self):
        self._save()
        self._timer.stop()