"""Вкладка «Содержимое» с внутренними подвкладками (кнопки сверху, без QTabBar)."""
from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QTableWidget,
                             QTableWidgetItem, QHeaderView, QPushButton,
                             QAbstractItemView, QLabel, QDialog,
                             QStackedWidget)
from PyQt5.QtCore import Qt, QSize, QUrl, QThread, pyqtSignal
from PyQt5.QtGui import QIcon, QDesktopServices, QPixmap, QFontMetrics
from ui.worker_keeper import keep_until_finished
from core.i18n import I18n


class _FetchWorker(QThread):
    """Читает содержимое сборки (разбор jar-ов, NBT) вне интерфейса."""
    done = pyqtSignal(object)
    error = pyqtSignal(str)

    def __init__(self, fn):
        super().__init__()
        self._fn = fn

    def run(self):
        try:
            self.done.emit(self._fn())
        except Exception as e:
            self.error.emit(str(e))


class _BaseContentTable(QWidget):
    columns: list = []
    folder_name: str = ""
    project_type: str = ""
    can_download: bool = False

    def __init__(self, inspector, build=None, parent=None):
        super().__init__(parent)
        self.inspector = inspector
        self._build = dict(build or {})
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)

        head = QHBoxLayout()
        head.addStretch()
        self.open_btn = QPushButton(I18n.tr("content_btn_open_folder", "Открыть папку"))
        self.open_btn.clicked.connect(self._open_folder)
        head.addWidget(self.open_btn)
        self.download_btn = QPushButton(I18n.tr("content_btn_download", "Скачать"))
        self.download_btn.setObjectName("PrimaryGreen")
        self.download_btn.setVisible(self.can_download)
        self.download_btn.clicked.connect(self._open_browse)
        head.addWidget(self.download_btn)
        refresh = QPushButton(I18n.tr("content_btn_refresh", "Обновить"))
        refresh.clicked.connect(self.reload)
        head.addWidget(refresh)
        layout.addLayout(head)

        self.table = QTableWidget(0, len(self.columns))
        self.table.setHorizontalHeaderLabels([I18n.tr(c, c) for c in self.columns])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setIconSize(QSize(32, 32))
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        for i in range(1, len(self.columns)):
            self.table.horizontalHeader().setSectionResizeMode(i, QHeaderView.Stretch)
        layout.addWidget(self.table, 1)

        self._loaded = False
        self._fetch_worker = None

    def _effective_build(self):
        build = dict(self._build or {})
        build.setdefault("game_dir", str(self.inspector.game_dir))
        if not build.get("version"):
            try:
                import json
                bdir = Path(self.inspector.game_dir).parent
                with open(bdir / "config.json", "r", encoding="utf-8") as f:
                    meta = json.load(f)
                build.setdefault("version", meta.get("version", ""))
                build.setdefault("loader", meta.get("loader", "vanilla"))
                build.setdefault("name", meta.get("name", bdir.name))
            except Exception:
                build.setdefault("version", "")
                build.setdefault("loader", "vanilla")
                build.setdefault("name", Path(self.inspector.game_dir).parent.name)
        return build

    def _open_browse(self):
        if not self.project_type or not self.can_download:
            return
        from ui.dialogs.browse_dialog import BrowseDialog
        build = self._effective_build()
        cf_key = ""
        try:
            from core.config import Config
            cf_key = Config().get("curseforge_api_key", "") or ""
        except Exception:
            pass
        dlg = BrowseDialog(build, self.project_type, self.folder_name, cf_key, self)
        if dlg.exec_() == QDialog.Accepted:
            self.reload()

    def _folder_path(self) -> Path:
        base = Path(self.inspector.game_dir)
        return base / self.folder_name if self.folder_name else base

    def _open_folder(self):
        path = self._folder_path()
        try:
            path.mkdir(parents=True, exist_ok=True)
        except Exception:
            pass
        if path.is_dir():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))

    def reload(self):
        self._loaded = True
        self.table.setRowCount(0)
        prev = self._fetch_worker
        if prev is not None and prev.isRunning():
            try:
                prev.done.disconnect()
                prev.error.disconnect()
            except TypeError:
                pass
            keep_until_finished(prev)
        self.table.setRowCount(1)
        self.table.setSpan(0, 0, 1, len(self.columns))
        self.table.setItem(0, 0, QTableWidgetItem(I18n.tr("content_loading", "Загрузка…")))
        self._fetch_worker = _FetchWorker(self._fetch)
        self._fetch_worker.done.connect(self._on_fetch_done)
        self._fetch_worker.error.connect(self._on_fetch_error)
        self._fetch_worker.start()

    def _on_fetch_done(self, rows):
        if self.sender() is not self._fetch_worker:
            return
        self.table.clearSpans()
        self.table.setRowCount(len(rows))
        for r, row in enumerate(rows):
            for c, (text, icon) in enumerate(row):
                item = QTableWidgetItem(str(text) if text is not None else "")
                if icon is not None and not icon.isNull():
                    item.setIcon(QIcon(QPixmap.fromImage(icon)))
                self.table.setItem(r, c, item)

    def _on_fetch_error(self, err):
        if self.sender() is not self._fetch_worker:
            return
        self.table.clearSpans()
        self.table.setRowCount(1)
        self.table.setItem(0, 0, QTableWidgetItem(
            I18n.tr("content_error", "Ошибка: {err}").format(err=err)
        ))

    def _fetch(self):
        return []


class ModsTable(_BaseContentTable):
    columns = ["content_col_picture", "content_col_name", "content_col_version", "content_col_source"]
    folder_name = "mods"
    project_type = "mod"
    can_download = True

    def _fetch(self):
        return [[("", m.get("icon")), (m["name"], None), (m["version"] or "—", None), (m["source"], None)]
                for m in self.inspector.get_mods()]


class ResourcepacksTable(_BaseContentTable):
    columns = ["content_col_picture", "content_col_name", "content_col_format", "content_col_source"]
    folder_name = "resourcepacks"
    project_type = "resourcepack"
    can_download = True

    def _fetch(self):
        return [[("", p.get("icon")), (p["name"], None), (p["format"], None), (p["source"], None)]
                for p in self.inspector.get_resourcepacks()]


class ShadersTable(_BaseContentTable):
    columns = ["content_col_name", "content_col_source"]
    folder_name = "shaderpacks"
    project_type = "shader"
    can_download = True

    def __init__(self, inspector, build=None, parent=None):
        super().__init__(inspector, build, parent)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeToContents)

    def _fetch(self):
        return [[(s["name"], None), (s["source"], None)] for s in self.inspector.get_shaders()]


class WorldsTable(_BaseContentTable):
    columns = ["content_col_picture", "content_col_name", "content_col_gametype", "content_col_lastplayed"]
    folder_name = "saves"

    def _fetch(self):
        return [[("", w.get("icon")), (w["name"], None), (w["game_type"], None), (w["last_played"], None)]
                for w in self.inspector.get_worlds()]


class ServersTable(_BaseContentTable):
    columns = ["content_col_picture", "content_col_name", "content_col_ip"]
    folder_name = ""

    def __init__(self, inspector, build=None, parent=None):
        super().__init__(inspector, build, parent)
        self.open_btn.setText(I18n.tr("content_btn_open_build_folder", "Открыть папку сборки"))

    def _folder_path(self) -> Path:
        root = Path(self.inspector.game_dir).parent
        return root if (root / "config.json").is_file() else Path(self.inspector.game_dir)

    def _fetch(self):
        return [[("", s.get("icon")), (s["name"], None), (s["ip"], None)]
                for s in self.inspector.get_servers()]


class ContentWidget(QWidget):
    def __init__(self, inspector, build=None, parent=None):
        super().__init__(parent)
        self.inspector, self.build = inspector, build or {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(0)

        self.tab_row = QHBoxLayout()
        self.tab_row.setSpacing(4)
        self.tab_row.setContentsMargins(0, 0, 0, 8)
        layout.addLayout(self.tab_row)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack, 1)

        from core.instance_inspector import HAS_NBT
        if not HAS_NBT:
            warn = QLabel(I18n.tr("content_nbt_warning",
                                  "Для просмотра миров и серверов установите nbtlib:\n  pip install nbtlib"))
            warn.setStyleSheet("background: #2a1e1e; color: #ffb3b3; border: 1px solid #5a3030; border-radius: 8px; padding: 8px;")
            warn.setWordWrap(True)
            layout.addWidget(warn)

        self._buttons = []
        self._add_tab(I18n.tr("content_tab_mods", "Моды"), ModsTable(inspector, self.build))
        self._add_tab(I18n.tr("content_tab_resourcepacks", "Ресурспаки"), ResourcepacksTable(inspector, self.build))
        self._add_tab(I18n.tr("content_tab_shaders", "Шейдеры"), ShadersTable(inspector, self.build))
        self._add_tab(I18n.tr("content_tab_worlds", "Миры"), WorldsTable(inspector, self.build))
        self._add_tab(I18n.tr("content_tab_servers", "Сервера"), ServersTable(inspector, self.build))

        # Фиксируем ширину всех кнопок по самой длинной (учёт русских/английских слов)
        max_w = 0
        for b in self._buttons:
            fm = QFontMetrics(b.font())
            w = fm.horizontalAdvance(b.text()) + 40
            max_w = max(max_w, w)
        for b in self._buttons:
            b.setMinimumWidth(max_w)

        self.tab_row.addStretch(1)
        self._set_active(0)

    def _add_tab(self, title, widget):
        btn = QPushButton(title)
        btn.setCheckable(True)
        btn.setObjectName("ContentTabBtn")
        btn.setCursor(Qt.PointingHandCursor)
        btn.clicked.connect(lambda _=False, b=btn: self._on_tab_clicked(b))
        self.tab_row.addWidget(btn)
        self._buttons.append(btn)
        self.stack.addWidget(widget)

    def _on_tab_clicked(self, btn):
        idx = self._buttons.index(btn)
        self._set_active(idx)
        self._on_tab_changed(idx)

    def _set_active(self, idx):
        for i, b in enumerate(self._buttons):
            b.setChecked(i == idx)

    def _on_tab_changed(self, index):
        if index < 0:
            return
        self.stack.setCurrentIndex(index)
        widget = self.stack.widget(index)
        if hasattr(widget, "reload"):
            widget.reload()

    def refresh(self):
        self._on_tab_changed(self.stack.currentIndex())

    def stop(self):
        for i in range(self.stack.count()):
            w = getattr(self.stack.widget(i), "_fetch_worker", None)
            if w is not None and w.isRunning():
                try:
                    w.done.disconnect()
                    w.error.disconnect()
                except TypeError:
                    pass
                keep_until_finished(w)