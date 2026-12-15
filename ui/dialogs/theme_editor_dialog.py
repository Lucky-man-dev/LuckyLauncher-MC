from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QFormLayout, QPushButton, 
                             QColorDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                             QFileDialog, QMessageBox)
from PyQt5.QtGui import QColor
import json
import shutil
from ui.assets_helper import ASSETS_DIR
from core.i18n import I18n
from core.config import Config

class ThemeEditorDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(I18n.tr("theme_editor_title", "Настройка кастомной темы"))
        self.setFixedSize(450, 600)
        
        self.config = Config()
        
        self.layout = QVBoxLayout(self)
        self.form = QFormLayout()
        
        self.colors = {
            "bg": ("color_bg", "Фон"),
            "panel": ("color_panel", "Панели"),
            "hover": ("color_hover", "Наведение"),
            "border": ("color_border", "Границы"),
            "text": ("color_text", "Основной текст"),
            "text_sec": ("color_text_sec", "Второстепенный текст"),
            "mint": ("color_mint", "Акцент (Мята)"),
            "green": ("color_green", "Кнопки"),
            "card": ("color_card", "Карточки")
        }
        
        self.color_btns = {}
        self.load_current_theme()
        
        for key, (i18n_key, default) in self.colors.items():
            btn = QPushButton()
            btn.setFixedSize(100, 30)
            btn.clicked.connect(lambda checked, k=key: self._pick_color(k))
            self.color_btns[key] = btn
            self.form.addRow(I18n.tr(i18n_key, default), btn)
            self._update_btn_color(key)
            
        self.form.addRow(QLabel("<hr>"))
        
        bg_layout = QHBoxLayout()
        self.btn_pick_bg = QPushButton(I18n.tr("btn_pick_bg", "Выбрать..."))
        self.btn_pick_bg.clicked.connect(self._pick_bg_image)
        
        self.btn_reset_bg = QPushButton(I18n.tr("btn_reset_bg", "Сбросить"))
        self.btn_reset_bg.clicked.connect(self._reset_bg_image)
        
        bg_layout.addWidget(self.btn_pick_bg)
        bg_layout.addWidget(self.btn_reset_bg)
        
        self.form.addRow(I18n.tr("theme_bg_label", "Фоновое изображение:"), bg_layout)
        self._update_bg_btn_state()
            
        self.layout.addLayout(self.form)
        self.layout.addStretch()
        
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._save_theme)
        buttons.rejected.connect(self.reject)
        self.layout.addWidget(buttons)

    def load_current_theme(self):
        theme_file = self.config.custom_data_dir / "custom_theme.json"
        self.theme_data = {}
        if theme_file.exists():
            try:
                with open(theme_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                self.theme_data = data if isinstance(data, dict) else {}
            except Exception:
                pass
                
        defaults = {
            "name": "Кастомная",
            "bg": "#0d0d10", "panel": "#151519", "hover": "#1e1e24",
            "border": "#2a2a32", "text": "#ffffff", "text_sec": "#9a9aa4",
            "mint": "#7ee8b0", "green": "#4cd964", "card": "#1a1a20",
            "background": ""
        }
        for k, v in defaults.items():
            # испорченное значение в файле (null, не-строка) заменяем стандартным — иначе редактор упадёт на color.upper()
            if not (isinstance(self.theme_data.get(k), str) and self.theme_data[k].strip()): self.theme_data[k] = v

    def _update_btn_color(self, key):
        color = self.theme_data.get(key, "#ffffff")
        btn = self.color_btns[key]
        btn.setStyleSheet(f"background-color: {color}; border: 1px solid #888; border-radius: 4px;")
        btn.setText(color.upper())

    def _pick_color(self, key):
        current = QColor(self.theme_data.get(key, "#ffffff"))
        color = QColorDialog.getColor(current, self, f"Выберите цвет: {key}")
        if color.isValid():
            self.theme_data[key] = color.name()
            self._update_btn_color(key)

    def _update_bg_btn_state(self):
        bg_file = self.config.custom_data_dir / "custom_bg.png"
        if bg_file.exists() and self.theme_data.get("background") == "custom_bg.png":
            self.btn_pick_bg.setText(I18n.tr("btn_change_bg", "Заменить..."))
            self.btn_reset_bg.setVisible(True)
        else:
            self.btn_pick_bg.setText(I18n.tr("btn_pick_bg", "Выбрать..."))
            self.btn_reset_bg.setVisible(False)

    def _pick_bg_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите фоновое изображение", "", "Images (*.png *.jpg *.jpeg)")
        if not path: return
        
        dest = self.config.custom_data_dir / "custom_bg.png"
        try:
            shutil.copyfile(path, dest)
            self.theme_data["background"] = "custom_bg.png"
            self._update_bg_btn_state()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось скопировать файл:\n{e}")

    def _reset_bg_image(self):
        bg_file = self.config.custom_data_dir / "custom_bg.png"
        if bg_file.exists():
            try:
                bg_file.unlink()
            except Exception as e:
                print(f"Ошибка удаления фона: {e}")
        self.theme_data["background"] = ""
        self._update_bg_btn_state()

    def _save_theme(self):
        theme_file = self.config.custom_data_dir / "custom_theme.json"
        try:
            with open(theme_file, "w", encoding="utf-8") as f:
                json.dump(self.theme_data, f, indent=4)
            self.accept()
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить тему:\n{e}")