from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QScrollArea, QFrame, QSizePolicy)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from core.i18n import I18n
from core.news_manager import NewsManager


class _NewsWorker(QThread):
    done = pyqtSignal(list, bool, object)  # items, from_cache, error
    def __init__(self, nm, force=False):
        super().__init__()
        self.nm = nm
        self.force = force

    def run(self):
        try:
            items, from_cache, err = self.nm.get_news(force=self.force)
            self.done.emit(items, from_cache, err)
        except Exception as e:
            self.done.emit([], False, str(e))


class _NewsCard(QFrame):
    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.item = item
        self.setObjectName("Card")
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        date_lbl = QLabel(item.get("date", ""))
        date_lbl.setTextFormat(Qt.PlainText)  # текст из внешних источников не должен рендериться как HTML
        date_lbl.setStyleSheet("color: #9a9aa4; font-size: 11px;")
        layout.addWidget(date_lbl)

        title_lbl = QLabel(item.get("title", ""))
        title_lbl.setTextFormat(Qt.PlainText)
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(title_lbl)

        desc = item.get("description", "")
        if desc:
            desc_lbl = QLabel(desc)
            desc_lbl.setTextFormat(Qt.PlainText)
            desc_lbl.setWordWrap(True)
            desc_lbl.setStyleSheet("font-size: 12px; opacity: 0.85;")
            layout.addWidget(desc_lbl)

        # Кнопка «Читать →» открывает диалог-читалку (а не браузер).
        # Показываем её, если есть полный текст (text) или краткое описание (description),
        # либо если есть ссылка (тогда в диалоге будет кнопка «Открыть на сайте»).
        has_body = bool((item.get("text") or item.get("description") or "").strip())
        link = (item.get("link") or item.get("url") or "").strip()
        has_link = link.startswith(("http://", "https://"))
        if has_body or has_link:
            btn = QPushButton(I18n.tr("news_read_more", "Читать →"))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setStyleSheet(
                "QPushButton { background: transparent; border: none; color: #7ee8b0; "
                "text-align: left; padding: 0; font-size: 12px; }"
                "QPushButton:hover { color: #4cd964; }"
            )
            btn.clicked.connect(self._open_reader)
            layout.addWidget(btn)

    def _open_reader(self):
        from ui.dialogs.news_reader_dialog import NewsReaderDialog
        dlg = NewsReaderDialog(self.item, self)
        dlg.exec_()


class NewsPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.nm = NewsManager(config.app_dir)
        self._worker = None
        self._loading = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)

        head = QHBoxLayout()
        title = QLabel(I18n.tr("news_title", "Новости"))
        title.setObjectName("BigTitle")
        head.addWidget(title)
        head.addStretch()

        self.refresh_btn = QPushButton(I18n.tr("content_btn_refresh", "Обновить"))
        self.refresh_btn.clicked.connect(lambda: self._load(force=True))
        head.addWidget(self.refresh_btn)
        outer.addLayout(head)

        self.status_lbl = QLabel("")
        self.status_lbl.setStyleSheet("color: #9a9aa4; font-size: 12px;")
        self.status_lbl.setVisible(False)
        outer.addWidget(self.status_lbl)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self.cards_layout = QVBoxLayout(content)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)

        self._load(force=False)

    def _load(self, force=False):
        if self._loading:
            return
        self._loading = True
        self.refresh_btn.setEnabled(False)
        self.status_lbl.setText(I18n.tr("news_loading", "Загрузка новостей…"))
        self.status_lbl.setVisible(True)
        self._worker = _NewsWorker(self.nm, force=force)
        self._worker.done.connect(self._on_done)
        self._worker.start()

    def _on_done(self, items, from_cache, err):
        self._loading = False
        self.refresh_btn.setEnabled(True)
        self.status_lbl.setVisible(False)

        # Очищаем старые карточки
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()

        if err and not items:
            lbl = QLabel(I18n.tr("news_error", "Не удалось загрузить новости: {err}").format(err=err))
            lbl.setWordWrap(True)
            lbl.setStyleSheet("color: #ff6b6b; font-size: 12px;")
            self.cards_layout.addWidget(lbl)
            self.cards_layout.addStretch(1)
            return

        if err and items:
            warn = QLabel(I18n.tr("news_cached_warning", "Не удалось обновить, показаны последние новости."))
            warn.setWordWrap(True)
            warn.setStyleSheet("color: #ffb86b; font-size: 12px;")
            self.cards_layout.addWidget(warn)

        if not items:
            lbl = QLabel(I18n.tr("news_empty", "Новостей пока нет."))
            lbl.setStyleSheet("font-size: 12px; opacity: 0.7;")
            self.cards_layout.addWidget(lbl)
            self.cards_layout.addStretch(1)
            return

        launcher_items = [it for it in items if it.get("source") == "launcher"]
        mc_items = [it for it in items if it.get("source") != "launcher"]
        if launcher_items:
            self.cards_layout.addWidget(self._section_label(I18n.tr("news_section_launcher", "Новости лаунчера")))
            for it in launcher_items:
                self.cards_layout.addWidget(_NewsCard(it))
        if mc_items:
            self.cards_layout.addWidget(self._section_label(I18n.tr("news_section_minecraft", "Minecraft")))
            for it in mc_items:
                self.cards_layout.addWidget(_NewsCard(it))
        self.cards_layout.addStretch(1)

    @staticmethod
    def _section_label(text):
        lbl = QLabel(text)
        lbl.setObjectName("SectionTitle")
        return lbl