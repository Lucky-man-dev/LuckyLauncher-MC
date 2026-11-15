from PyQt5.QtWidgets import (QFrame, QHBoxLayout, QLabel, QPushButton,
                             QVBoxLayout, QProgressBar)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPixmap, QPainter, QColor, QImage
from ui.widgets.build_tile import get_build_icon_pixmap
from core.config import Config
from core.i18n import I18n

def _grass_block_pixmap(size=56) -> QPixmap:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.fillRect(0, size // 3, size, size - size // 3, QColor("#7a5230"))
    p.fillRect(0, 0, size, size // 3, QColor("#4cd964"))
    p.end()
    return QPixmap.fromImage(img)

class ActionBar(QFrame):
    play_clicked = pyqtSignal()
    stop_clicked = pyqtSignal()
    change_build_clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("ActionBar")
        self.setFixedHeight(84)

        self._build = None
        self._is_busy = False

        layout = QHBoxLayout(self)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        self.icon = QLabel()
        self.icon.setFixedSize(56, 56)
        layout.addWidget(self.icon)

        text_box = QVBoxLayout()
        text_box.setSpacing(4)
        
        self.title_lbl = QLabel(I18n.tr("msg_no_build", "Сборка не выбрана"))
        self.title_lbl.setStyleSheet("font-size: 16px; font-weight: 600;")
        text_box.addWidget(self.title_lbl)
        
        self.sub_lbl = QLabel(I18n.tr("msg_no_build_sub", "Откройте вкладку «Сборки», чтобы выбрать версию"))
        self.sub_lbl.setStyleSheet("font-size: 12px; opacity: 0.7;")
        text_box.addWidget(self.sub_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setFixedHeight(8)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setVisible(False)
        text_box.addWidget(self.progress_bar)
        layout.addLayout(text_box, 1)

        self.play_btn = QPushButton(I18n.tr("btn_play", "▶  Играть"))
        self.play_btn.setObjectName("PrimaryGreen")
        self.play_btn.setFixedSize(160, 44)
        self.play_btn.clicked.connect(self._on_play_btn_clicked)
        layout.addWidget(self.play_btn)

        self.change_btn = QPushButton("▸")
        self.change_btn.setFixedSize(44, 44)
        self.change_btn.clicked.connect(self.change_build_clicked.emit)
        layout.addWidget(self.change_btn)

        self.set_build(None)

    def _on_play_btn_clicked(self):
        if self._is_busy: self.stop_clicked.emit()
        else: self.play_clicked.emit()

    def set_build(self, build):
        self._build = build
        if self._is_busy: return 

        if not build:
            self.title_lbl.setText(I18n.tr("msg_no_build", "Сборка не выбрана"))
            self.sub_lbl.setText(I18n.tr("msg_no_build_sub", "Откройте вкладку «Сборки», чтобы выбрать версию"))
            self.play_btn.setEnabled(False)
            self.play_btn.setText(I18n.tr("btn_no_build", "🚫  Играть"))
            self.icon.setPixmap(_grass_block_pixmap(56))
        else:
            self.title_lbl.setText(f"{build.get('version', '')}")
            loader = build.get("loader", "vanilla").lower()
            self.sub_lbl.setText(f"{loader.capitalize()} · {build.get('name', '')}")
            self.play_btn.setEnabled(True)
            self.play_btn.setText(I18n.tr("btn_play", "▶  Играть"))
            
            # ИСПОЛЬЗУЕМ НАШУ ФУНКЦИЮ
            show_badges = Config().get("show_badges", True)
            icon_pix = get_build_icon_pixmap(build, show_badges)
            # Масштабируем холст 72x84 до 56x56 для панели
            self.icon.setPixmap(icon_pix.scaled(56, 56, Qt.KeepAspectRatio, Qt.SmoothTransformation))

    def set_busy(self, busy: bool):
        self._is_busy = busy
        if busy:
            self.play_btn.setEnabled(True)
            self.play_btn.setText(I18n.tr("btn_stop", "■  Остановить"))
            self.play_btn.setStyleSheet("""
                QPushButton { background-color: #ff4d4d; color: white; border: none; border-radius: 8px; font-weight: 600; font-size: 14px; }
                QPushButton:hover { background-color: #ff6666; }
            """)
            self.change_btn.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_bar.setValue(0)
            self.sub_lbl.setVisible(False)
            self.title_lbl.setText(I18n.tr("msg_preparing", "Подготовка..."))
        else:
            self.play_btn.setStyleSheet("") 
            self.change_btn.setEnabled(True)
            self.progress_bar.setVisible(False)
            self.sub_lbl.setVisible(True)
            self.set_build(self._build)

    def set_progress(self, text: str, percent: int):
        self.title_lbl.setText(text)
        self.progress_bar.setValue(percent)

    def set_game_running(self):
        self.progress_bar.setVisible(False)
        self.title_lbl.setText(I18n.tr("msg_running", "Игра запущена"))
        self.play_btn.setText(I18n.tr("btn_stop_game", "■  Остановить игру"))