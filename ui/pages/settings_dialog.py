from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTabWidget, QPushButton, QLineEdit, QSpinBox, QComboBox, QFormLayout, QMessageBox)
from PyQt5.QtCore import Qt

class SettingsPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent); self.config = config
        layout = QVBoxLayout(self); layout.setContentsMargins(24, 20, 24, 20); layout.setSpacing(14)
        title = QLabel("Настройки"); title.setObjectName("BigTitle"); layout.addWidget(title)
        tabs = QTabWidget()
        tabs.addTab(self._tab_general(), "Общее")
        tabs.addTab(self._tab_java(), "Java")
        tabs.addTab(self._tab_language(), "Язык")
        tabs.addTab(self._tab_interface(), "Интерфейс")
        tabs.addTab(self._tab_integrations(), "Интеграции")
        layout.addWidget(tabs, 1)
    def _tab_general(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(20, 20, 20, 20); l.setSpacing(12)
        form = QFormLayout(); form.setSpacing(10)
        self.username_edit = QLineEdit(self.config.get("username", "Player")); form.addRow("Ник (offline)", self.username_edit)
        self.mem_spin = QSpinBox(); self.mem_spin.setRange(512, 16384); self.mem_spin.setSingleStep(256); self.mem_spin.setSuffix(" MB"); self.mem_spin.setValue(int(self.config.get("memory", 2048))); form.addRow("Память по умолчанию", self.mem_spin)
        l.addLayout(form); l.addStretch()
        save = QPushButton("Сохранить"); save.setObjectName("PrimaryGreen"); save.setFixedHeight(36); save.clicked.connect(self._save_general); l.addWidget(save, alignment=Qt.AlignRight)
        return w
    def _tab_java(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(20, 20, 20, 20); l.setSpacing(12)
        self.java_path_edit = QLineEdit(self.config.get("java_path") or ""); self.java_path_edit.setPlaceholderText("Автоопределение")
        l.addWidget(QLabel("Путь к java:")); l.addWidget(self.java_path_edit)
        row = QHBoxLayout(); pick = QPushButton("Выбрать…"); pick.clicked.connect(self._pick_java); row.addWidget(pick); row.addStretch(); l.addLayout(row); l.addStretch()
        save = QPushButton("Сохранить"); save.setObjectName("PrimaryGreen"); save.setFixedHeight(36); save.clicked.connect(self._save_java); l.addWidget(save, alignment=Qt.AlignRight)
        return w
    def _tab_language(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(20, 20, 20, 20); l.setSpacing(12)
        self.lang_cb = QComboBox(); self.lang_cb.addItems(["ru", "en"]); cur = self.config.get("language", "ru")
        if cur in ("ru", "en"): self.lang_cb.setCurrentText(cur)
        l.addWidget(QLabel("Язык интерфейса:")); l.addWidget(self.lang_cb); l.addStretch()
        save = QPushButton("Сохранить"); save.setObjectName("PrimaryGreen"); save.setFixedHeight(36); save.clicked.connect(lambda: self._save_key("language", self.lang_cb.currentText())); l.addWidget(save, alignment=Qt.AlignRight)
        return w
    def _tab_interface(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(20, 20, 20, 20); l.setSpacing(12)
        self.theme_cb = QComboBox(); self.theme_cb.addItems(["dark", "darker", "mint"]); self.theme_cb.setCurrentText(self.config.get("theme", "dark"))
        l.addWidget(QLabel("Тема:")); l.addWidget(self.theme_cb); l.addStretch()
        save = QPushButton("Сохранить"); save.setObjectName("PrimaryGreen"); save.setFixedHeight(36); save.clicked.connect(lambda: self._save_key("theme", self.theme_cb.currentText())); l.addWidget(save, alignment=Qt.AlignRight)
        return w
    def _tab_integrations(self):
        w = QWidget(); l = QVBoxLayout(w); l.setContentsMargins(20, 20, 20, 20); l.setSpacing(12)
        form = QFormLayout(); form.setSpacing(10)
        self.cf_key_edit = QLineEdit(self.config.get("curseforge_api_key", "")); self.cf_key_edit.setPlaceholderText("CurseForge API key (необязательно для Modrinth)"); form.addRow("CurseForge API key", self.cf_key_edit)
        l.addLayout(form)
        hint = QLabel("Получить ключ: <a href='https://console.curseforge.com/'>console.curseforge.com</a> → API Keys.\nModrinth работает без ключа.")
        hint.setOpenExternalLinks(True); hint.setWordWrap(True); hint.setStyleSheet("color: #9a9aa4; font-size: 11px;"); l.addWidget(hint); l.addStretch()
        save = QPushButton("Сохранить"); save.setObjectName("PrimaryGreen"); save.setFixedHeight(36); save.clicked.connect(self._save_integrations); l.addWidget(save, alignment=Qt.AlignRight)
        return w
    def _save_general(self): self.config.set("username", self.username_edit.text().strip() or "Player"); self.config.set("memory", self.mem_spin.value()); QMessageBox.information(self, "OK", "Сохранено")
    def _save_java(self): self.config.set("java_path", self.java_path_edit.text().strip() or None); QMessageBox.information(self, "OK", "Сохранено")
    def _save_integrations(self): self.config.set("curseforge_api_key", self.cf_key_edit.text().strip()); QMessageBox.information(self, "OK", "Сохранено")
    def _save_key(self, k, v): self.config.set(k, v); QMessageBox.information(self, "OK", "Сохранено")
    def _pick_java(self):
        from PyQt5.QtWidgets import QFileDialog
        path, _ = QFileDialog.getOpenFileName(self, "Выберите java")
        if path: self.java_path_edit.setText(path)