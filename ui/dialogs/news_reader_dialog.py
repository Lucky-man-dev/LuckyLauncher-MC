from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QScrollArea, QWidget, QFrame,
                             QSizePolicy)
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices
from core.i18n import I18n


class NewsReaderDialog(QDialog):
    def __init__(self, item, parent=None):
        super().__init__(parent)
        self.setWindowTitle(item.get("title", I18n.tr("news_reader_title", "Новость")))
        self.resize(700, 600)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        # Дата
        date_text = item.get("date", "")
        if date_text:
            date_lbl = QLabel(date_text)
            date_lbl.setStyleSheet("color: #9a9aa4; font-size: 11px;")
            layout.addWidget(date_lbl)

        # Заголовок
        title_lbl = QLabel(item.get("title", ""))
        title_lbl.setWordWrap(True)
        title_lbl.setStyleSheet("font-size: 18px; font-weight: 700;")
        layout.addWidget(title_lbl)

        # Разделитель
        sep = QFrame()
        sep.setFrameShape(QFrame.HLine)
        sep.setStyleSheet("color: #2a2a32;")
        layout.addWidget(sep)

        # Текст (прокрутка)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        text_layout = QVBoxLayout(content)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(8)

        # Для своих новостей — полный text; для официальных — description
        body = item.get("text") or item.get("description") or ""
        body_lbl = QLabel(body)
        body_lbl.setWordWrap(True)
        body_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        body_lbl.setStyleSheet("font-size: 13px;")
        text_layout.addWidget(body_lbl)
        text_layout.addStretch(1)

        scroll.setWidget(content)
        layout.addWidget(scroll, 1)

        # Кнопки
        btn_row = QHBoxLayout()
        btn_row.addStretch()

        link = item.get("link") or item.get("url") or ""
        if link.startswith("http://") or link.startswith("https://"):
            open_btn = QPushButton(I18n.tr("news_reader_open_site", "Открыть на сайте"))
            open_btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(link)))
            btn_row.addWidget(open_btn)

        close_btn = QPushButton(I18n.tr("btn_cancel", "Закрыть"))
        close_btn.setObjectName("PrimaryGreen")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(close_btn)

        layout.addLayout(btn_row)