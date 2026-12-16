import os
from PyQt5.QtWidgets import QFrame, QVBoxLayout, QPushButton
from PyQt5.QtCore import Qt, pyqtSignal, QSize
from PyQt5.QtGui import QIcon
from ui.assets_helper import get_asset, get_colored_icon, ASSETS_DIR
from core.i18n import I18n

class Sidebar(QFrame):
    page_changed = pyqtSignal(int)
    about_clicked = pyqtSignal()

    PAGES = [
        ("home", 0, "nav_home"),
        ("builds", 1, "nav_builds"),
        ("java", 2, "nav_java"),
        ("skin", 3, "nav_skin"),
        ("news", 4, "nav_news"),
        ("settings", 5, "nav_settings"),
    ]

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("Sidebar")
        self.setFixedWidth(72)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        self.buttons = []
        for icon_name, idx, i18n_key in self.PAGES:
            btn = QPushButton()
            btn.setObjectName("SidebarBtn")
            btn.setFixedSize(48, 48)
            btn.setToolTip(I18n.tr(i18n_key, icon_name.capitalize()))
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(QSize(28, 28))
            btn.setProperty("icon_name", icon_name)

            if not get_asset("sidebar", f"{icon_name}.png"):
                texts = {"home": "⌂", "news": "📰", "builds": "▦", "java": "☕", "skin": "👤", "settings": "⚙"}
                btn.setText(texts.get(icon_name, ""))
                btn.setStyleSheet("font-size: 20px;")

            btn.clicked.connect(lambda _=False, i=idx: self.select(i))
            layout.addWidget(btn, alignment=Qt.AlignHCenter)
            self.buttons.append(btn)

        layout.addStretch(1)

        # --- Логотип студии внизу ---
        self.studio_btn = QPushButton()
        self.studio_btn.setObjectName("StudioBtn")
        self.studio_btn.setFixedSize(48, 48)
        self.studio_btn.setCursor(Qt.PointingHandCursor)
        self.studio_btn.setToolTip(I18n.tr("about_title", "О лаунчере"))
        self.studio_btn.setIconSize(QSize(32, 32))

        logo_path = ASSETS_DIR / "images" / "Logo_of_the_lucky_apps_studio.png"
        if logo_path.exists():
            self.studio_btn.setIcon(QIcon(str(logo_path)))
        else:
            self.studio_btn.setText("L")
            self.studio_btn.setStyleSheet("font-size: 20px; font-weight: 800;")

        self.studio_btn.clicked.connect(self.about_clicked.emit)
        layout.addWidget(self.studio_btn, alignment=Qt.AlignHCenter)

        self.select(0)

    def select(self, idx):
        for i, btn in enumerate(self.buttons):
            is_active = (i == idx)
            btn.setProperty("active", "true" if is_active else "false")

            icon_name = btn.property("icon_name")
            icon_path = get_asset("sidebar", f"{icon_name}.png")

            if icon_path:
                color = "#ddffff00" if is_active else "#9a9aa4"
                pixmap = get_colored_icon(icon_path, color)
                if pixmap:
                    btn.setIcon(QIcon(pixmap))
                    btn.setText("")

            btn.style().unpolish(btn)
            btn.style().polish(btn)

        self.page_changed.emit(idx)