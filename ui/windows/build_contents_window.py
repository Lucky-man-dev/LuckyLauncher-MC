from pathlib import Path
from PyQt5.QtWidgets import QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QListWidget, QListWidgetItem, QStackedWidget, QLabel, QPushButton, QFrame
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeySequence
from PyQt5.QtWidgets import QShortcut
from ui.theme import get_stylesheet
from core.instance_inspector import InstanceInspector
from core.config import Config
from core.i18n import I18n
from ui.pages.build_content.journal_widget import JournalWidget
from ui.pages.build_content.versions_widget import VersionsWidget
from ui.pages.build_content.settings_widget import SettingsWidget
from ui.pages.build_content.notes_widget import NotesWidget
from ui.pages.build_content.screenshots_widget import ScreenshotsWidget
from ui.pages.build_content.content_widget import ContentWidget

class BuildContentsWindow(QMainWindow):
    def __init__(self, config, build, parent=None, on_changed=None):
        super().__init__(parent)
        self.config, self.build, self.on_changed = config, dict(build), on_changed
        self._closed = False
        self.setWindowTitle(I18n.tr("contents_title", "Содержимое — {name}").format(name=build.get('name', 'сборка')))
        self.resize(1100, 750)
        
        theme = config.get("theme", "dark")
        self.setStyleSheet(get_stylesheet(theme))
        
        game_dir = Path(build.get("game_dir") or "")
        bdir = Path(game_dir).parent if game_dir else Path("")
        self.inspector = InstanceInspector(game_dir)
        
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)
        
        self.nav = QListWidget()
        self.nav.setObjectName("ContentsNav")
        self.nav.setSpacing(2)
        body.addWidget(self.nav)
        
        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        
        self._add_tab(I18n.tr("contents_nav_journal", "Журнал"), JournalWidget(game_dir))
        self._add_tab(I18n.tr("contents_nav_versions", "Версии"), VersionsWidget(self.build, self.config))
        self._add_tab(I18n.tr("contents_nav_settings", "Настройки"), SettingsWidget(self.build, self.config, on_saved=self._on_build_saved))
        self._add_tab(I18n.tr("contents_nav_notes", "Заметки"), NotesWidget(bdir))
        self._add_tab(I18n.tr("contents_nav_screenshots", "Скриншоты"), ScreenshotsWidget(game_dir))
        self._add_tab(I18n.tr("contents_nav_content", "Содержимое"), ContentWidget(self.inspector, self.build))
        
        self._fit_nav_width()
        self.nav.currentRowChanged.connect(self._on_nav_changed)
        self.nav.setCurrentRow(0)
        QShortcut(QKeySequence("F11"), self, activated=self._toggle_fullscreen)

    def _add_tab(self, title, widget):
        item = QListWidgetItem(title)
        self.nav.addItem(item)
        self.stack.addWidget(widget)
        
    def _fit_nav_width(self):
        hint = max([self.nav.sizeHintForRow(i) for i in range(self.nav.count())] + [0])
        width = max(self.nav.sizeHintForColumn(0) + 32, 150)
        self.nav.setFixedWidth(width)
        
    def _toggle_fullscreen(self):
        if self.isFullScreen(): self.showNormal()
        else: self.showFullScreen()
        
    def _on_nav_changed(self, idx):
        self.stack.setCurrentIndex(idx)
        widget = self.stack.widget(idx)
        if hasattr(widget, "refresh"): widget.refresh()
        elif hasattr(widget, "reload"): widget.reload()
        
    def _on_build_saved(self):
        if self.on_changed:
            try: self.on_changed()
            except Exception: pass
            
    def closeEvent(self, event):
        self._closed = True
        for i in range(self.stack.count()):
            stop = getattr(self.stack.widget(i), "stop", None)
            if callable(stop):
                try: stop()
                except Exception: pass
        super().closeEvent(event)