import os
from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton, QMenu, QAction)
from PyQt5.QtCore import Qt, pyqtSignal, QPoint, QSize
from PyQt5.QtGui import QPixmap, QPainter, QColor, QImage, QFont, QIcon
from ui.assets_helper import get_asset, ASSETS_DIR
from core.i18n import I18n

def _avatar_pixmap(letter, size=32) -> QPixmap:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor("#4cd964"))
    p.setPen(Qt.NoPen)
    p.drawEllipse(0, 0, size, size)
    p.setPen(QColor("#0a0a0a"))
    f = QFont("Arial", size // 2, QFont.Bold)
    p.setFont(f)
    p.drawText(0, 0, size, size, Qt.AlignCenter, letter.upper())
    p.end()
    return QPixmap.fromImage(img)


class Header(QFrame):
    close_clicked = pyqtSignal()
    minimize_clicked = pyqtSignal()
    maximize_clicked = pyqtSignal()
    logout_clicked = pyqtSignal()

    def __init__(self, theme="dark", parent=None):
        super().__init__(parent)
        self.setObjectName("Header")
        self.setFixedHeight(56)
        self.theme = theme

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 0, 8, 0)
        layout.setSpacing(12)

        # Логотип (картинка из assets/images/Lucky_launcher_logo.png)
        logo = QLabel()
        logo.setFixedSize(36, 36)
        logo.setAlignment(Qt.AlignCenter)
        logo_path = ASSETS_DIR / "images" / "Lucky_launcher_logo.png"
        if logo_path.exists():
            pix = QPixmap(str(logo_path)).scaled(36, 36, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo.setPixmap(pix)
        else:
            # Фоллбэк, если файла нет
            logo.setText("L")
            logo.setStyleSheet(
                "background-color: #ddffff00;"
                "color: #0a0a0a; font-size: 22px; font-weight: 800;"
                "border-radius: 8px;"
            )
        layout.addWidget(logo)

        # Название
        title = QLabel("LuckyLauncher")
        title.setObjectName("TitleLucky")
        layout.addWidget(title)

        # Навигация
        self.nav_label = QLabel("ГЛАВНАЯ")
        self.nav_label.setObjectName("NavLabel")
        layout.addSpacing(16)
        layout.addWidget(self.nav_label)
        layout.addStretch(1)

        # Профиль
        self.profile_btn = QPushButton()
        self.profile_btn.setObjectName("ProfileBtn")
        self.profile_btn.setFixedHeight(40)
        self.profile_btn.setCursor(Qt.PointingHandCursor)
        self._update_profile("Player")
        self.profile_btn.clicked.connect(self._open_profile_menu)
        layout.addWidget(self.profile_btn)

        # --- КНОПКИ ОКНА ---
        suffix = f"_{self.theme}"
        
        # Ключевой момент: используем image и задаем padding (8px сверху/снизу, 14px слева/справа),
        # чтобы картинка сжалась в центр кнопки и не обрезалась.
        btn_style = "QPushButton { border: none; background: transparent; padding: 8px 14px; }"
        
        # 1. Кнопка "Свернуть"
        min_norm = get_asset("window_btns", f"min_normal{suffix}.png")
        min_hov = get_asset("window_btns", f"min_hover{suffix}.png")
        self.min_btn = QPushButton()
        self.min_btn.setFixedSize(40, 32)
        self.min_btn.setCursor(Qt.PointingHandCursor)
        if min_norm and min_hov:
            self.min_btn.setStyleSheet(btn_style + f"""
                QPushButton {{ image: url('{min_norm}'); }}
                QPushButton:hover, QPushButton:pressed {{ image: url('{min_hov}'); background-color: rgba(128,128,128,0.2); }}
            """)
        else:
            self.min_btn.setText("—")
            self.min_btn.setObjectName("WindowBtn")
        self.min_btn.clicked.connect(self.minimize_clicked.emit)
        layout.addWidget(self.min_btn)

        # 2. Кнопка "Развернуть"
        max_norm = get_asset("window_btns", f"max_normal{suffix}.png")
        max_hov = get_asset("window_btns", f"max_hover{suffix}.png")
        self.max_btn = QPushButton()
        self.max_btn.setFixedSize(40, 32)
        self.max_btn.setCursor(Qt.PointingHandCursor)
        if max_norm and max_hov:
            self.max_btn.setStyleSheet(btn_style + f"""
                QPushButton {{ image: url('{max_norm}'); }}
                QPushButton:hover, QPushButton:pressed {{ image: url('{max_hov}'); background-color: rgba(128,128,128,0.2); }}
            """)
        else:
            self.max_btn.setText("□")
            self.max_btn.setObjectName("WindowBtn")
        self.max_btn.clicked.connect(self.maximize_clicked.emit)
        layout.addWidget(self.max_btn)

        # 3. Кнопка "Закрыть"
        close_norm = get_asset("window_btns", f"close_normal{suffix}.png")
        close_hov = get_asset("window_btns", f"close_hover{suffix}.png")
        self.close_btn = QPushButton()
        self.close_btn.setFixedSize(40, 32)
        self.close_btn.setCursor(Qt.PointingHandCursor)
        if close_norm and close_hov:
            self.close_btn.setStyleSheet(f"""
                QPushButton {{ border: none; background: transparent; padding: 8px 14px; image: url('{close_norm}'); }}
                QPushButton:hover, QPushButton:pressed {{ background-color: #e81123; image: url('{close_hov}'); }}
            """)
        else:
            self.close_btn.setText("✕")
            self.close_btn.setObjectName("WindowBtn")
        self.close_btn.clicked.connect(self.close_clicked.emit)
        layout.addWidget(self.close_btn)


    def set_page_name(self, name: str):
        self.nav_label.setText(name.upper())


    def _update_profile(self, username):
        icon = QIcon(_avatar_pixmap(username[0] if username else "?", 32))
        self.profile_btn.setIcon(icon)
        self.profile_btn.setIconSize(QSize(28, 28))
        self.profile_btn.setText(f"  {username}   ▾")


    def set_username(self, username):
        self._update_profile(username)


    def _open_profile_menu(self):
        menu = QMenu(self)
        act_logout = QAction(I18n.tr("btn_logout", "Выйти"), self)
        act_logout.triggered.connect(self.logout_clicked.emit)
        menu.addAction(act_logout)
        menu.exec_(self.profile_btn.mapToGlobal(QPoint(0, self.profile_btn.height())))