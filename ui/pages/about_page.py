from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QScrollArea, QFrame, QSizePolicy)
from PyQt5.QtCore import Qt, QUrl
from PyQt5.QtGui import QDesktopServices, QPixmap
from core.i18n import I18n
from ui.assets_helper import ASSETS_DIR


class _Section(QFrame):
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)

        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(lbl)

        self.body = QVBoxLayout()
        self.body.setSpacing(6)
        layout.addLayout(self.body)

    def add_text(self, text, style="font-size: 12px; opacity: 0.85;"):
        lbl = QLabel(text)
        lbl.setWordWrap(True)
        lbl.setStyleSheet(style)
        self.body.addWidget(lbl)
        return lbl

    def add_link(self, text, url):
        btn = QPushButton(text)
        btn.setCursor(Qt.PointingHandCursor)
        btn.setStyleSheet(
            "QPushButton { background: transparent; border: none; color: #7ee8b0; "
            "text-align: left; padding: 0; font-size: 12px; }"
            "QPushButton:hover { color: #4cd964; }"
        )
        btn.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(url)))
        self.body.addWidget(btn)
        return btn


class AboutPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config

        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)

        # Заголовок: логотип студии + логотип лаунчера + заголовок
        title_row = QHBoxLayout()
        title_row.setSpacing(12)

        studio_lbl = QLabel()
        studio_lbl.setFixedSize(44, 44)
        studio_lbl.setAlignment(Qt.AlignCenter)
        studio_path = ASSETS_DIR / "images" / "Logo_of_the_lucky_apps_studio.png"
        if studio_path.exists():
            studio_lbl.setPixmap(
                QPixmap(str(studio_path)).scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        title_row.addWidget(studio_lbl)

        launcher_lbl = QLabel()
        launcher_lbl.setFixedSize(44, 44)
        launcher_lbl.setAlignment(Qt.AlignCenter)
        launcher_path = ASSETS_DIR / "images" / "Lucky_launcher_logo.png"
        if launcher_path.exists():
            launcher_lbl.setPixmap(
                QPixmap(str(launcher_path)).scaled(44, 44, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            )
        title_row.addWidget(launcher_lbl)

        title = QLabel(I18n.tr("about_title", "О лаунчере"))
        title.setObjectName("BigTitle")
        title_row.addWidget(title)
        title_row.addStretch(1)

        outer.addLayout(title_row)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)

        # --- Блок 1: О лаунчере ---
        sec1 = _Section(I18n.tr("about_launcher_title", "Lucky Launcher"))
        sec1.add_text(I18n.tr(
            "about_launcher_desc",
            "Lucky Launcher — кастомный лаунчер для Minecraft с поддержкой всех современных "
            "модлоадеров. Изолированные сборки, управление скинами, импорт/экспорт, кастомные "
            "темы и многое другое."
        ))
        sec1.add_text(
            I18n.tr("about_launcher_ai_note",
                    "Проект написан с помощью ИИ (DeepSeek) и изначально был экспериментом. "
                    "Сейчас это полноценный лаунчер, который развивается как открытый проект."),
            style="font-size: 12px; opacity: 0.7; font-style: italic;"
        )
        lay.addWidget(sec1)

        # --- Блок 2: О студии ---
        sec2 = _Section(I18n.tr("about_studio_title", "Студия"))
        sec2.add_text(I18n.tr(
            "about_studio_desc",
            "Lucky Apps Studio — студия из одного человека (меня) и ИИ-ассистента. "
            "Мы вместе делаем разные проекты, иногда связанные с майнкрафтом."
        ))
        sec2.add_text(
            I18n.tr("about_studio_members",
                    "Состав:\n• Разработчик, идея, дизайн — lucky_man\n"
                    "• Код, архитектура, отладка — ИИ-ассистент (DeepSeek)"),
            style="font-size: 12px; opacity: 0.85;"
        )
        lay.addWidget(sec2)

        # --- Блок 3: Обратная связь ---
        sec3 = _Section(I18n.tr("about_contact_title", "Обратная связь"))
        sec3.add_text(I18n.tr(
            "about_contact_desc",
            "Нашли баг, есть идея или просто хотите написать? "
            "Пишите на почту — я отвечу."
        ))
        sec3.add_link(I18n.tr("about_contact_email", "📧 luckyman.dev.minecraft@gmail.com"), "mailto:luckyman.dev.minecraft@gmail.com")
        lay.addWidget(sec3)

        # --- Блок 4: Ссылки ---
        sec4 = _Section(I18n.tr("about_links_title", "Ссылки"))
        sec4.add_link(I18n.tr("about_link_github", "GitHub"), "https://github.com/Lucky-man-dev/LuckyLauncher-MC")
        lay.addWidget(sec4)

        lay.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)