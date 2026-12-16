from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QComboBox, 
                             QFormLayout, QMessageBox, QPushButton, QHBoxLayout,
                             QLineEdit, QSpinBox, QTabWidget, QFileDialog, QDialog,
                             QApplication, QCheckBox)
from PyQt5.QtCore import Qt, pyqtSignal
import sys
import os
from core.i18n import I18n
from ui.theme import get_stylesheet

class SettingsPage(QWidget):
    # Сигнал, который сообщит MainWindow, что настройки внешнего вида изменились
    appearance_changed = pyqtSignal()

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        self.title = QLabel(I18n.tr("nav_settings", "Настройки"))
        self.title.setObjectName("BigTitle")
        layout.addWidget(self.title)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._tab_general(), I18n.tr("settings_general", "Общее"))
        self.tabs.addTab(self._tab_java(), I18n.tr("settings_java", "Java"))
        self.tabs.addTab(self._tab_customization(), I18n.tr("settings_customization", "Кастомизация"))
        self.tabs.addTab(self._tab_integrations(), I18n.tr("settings_integrations", "Интеграции"))
        
        layout.addWidget(self.tabs, 1)

    def _show_restart_dialog(self):
        msg_box = QMessageBox(self)
        msg_box.setWindowTitle(I18n.tr("success", "Успех"))
        msg_box.setText(I18n.tr("msg_saved_restart", "Настройки сохранены!\nПожалуйста, перезапустите лаунчер для применения."))
        msg_box.setIcon(QMessageBox.Information)
        
        btn_restart = msg_box.addButton(I18n.tr("btn_restart", "Перезапустить"), QMessageBox.AcceptRole)
        btn_later = msg_box.addButton(I18n.tr("btn_later", "Позже"), QMessageBox.RejectRole)
        
        msg_box.exec_()
        
        if msg_box.clickedButton() == btn_restart:
            self._restart_app()

    def _restart_app(self):
        QApplication.quit()
        os.execl(sys.executable, sys.executable, *sys.argv)

    def _tab_general(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(20, 20, 20, 20)
        l.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        self.username_edit = QLineEdit(self.config.get("username", "Player"))
        form.addRow(I18n.tr("settings_username", "Ник (offline)"), self.username_edit)

        self.mem_spin = QSpinBox()
        self.mem_spin.setRange(512, 32768)
        self.mem_spin.setSingleStep(256)
        self.mem_spin.setSuffix(" MB")
        self.mem_spin.setValue(int(self.config.get("memory", 2048)))
        form.addRow(I18n.tr("settings_memory", "Память по умолчанию"), self.mem_spin)

        l.addLayout(form)
        l.addStretch()

        save = QPushButton(I18n.tr("btn_save", "Сохранить"))
        save.setObjectName("PrimaryGreen")
        save.setFixedHeight(36)
        save.clicked.connect(self._save_general)
        l.addWidget(save, alignment=Qt.AlignRight)
        return w

    def _tab_java(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(20, 20, 20, 20)
        l.setSpacing(12)

        self.java_path_edit = QLineEdit(self.config.get("java_path") or "")
        self.java_path_edit.setPlaceholderText(I18n.tr("settings_auto_detect", "Автоопределение"))
        l.addWidget(QLabel(I18n.tr("settings_java_path", "Путь к Java:")))
        l.addWidget(self.java_path_edit)

        row = QHBoxLayout()
        pick = QPushButton(I18n.tr("btn_select", "Выбрать…"))
        pick.clicked.connect(self._pick_java)
        row.addWidget(pick)
        row.addStretch()
        l.addLayout(row)
        l.addStretch()

        save = QPushButton(I18n.tr("btn_save", "Сохранить"))
        save.setObjectName("PrimaryGreen")
        save.setFixedHeight(36)
        save.clicked.connect(self._save_java)
        l.addWidget(save, alignment=Qt.AlignRight)
        return w

    def _tab_customization(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(20, 20, 20, 20)
        l.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)

        # Язык
        self.lang_cb = QComboBox()
        for lang_id, lang_name in I18n.get_available_languages():
            self.lang_cb.addItem(lang_name, lang_id)
        cur_lang = self.config.get("language", "ru_RU")
        idx = self.lang_cb.findData(cur_lang)
        if idx >= 0: self.lang_cb.setCurrentIndex(idx)
        form.addRow(I18n.tr("settings_language", "Язык интерфейса:"), self.lang_cb)

        # Тема
        theme_layout = QHBoxLayout()
        self.theme_cb = QComboBox()
        self.theme_cb.addItem(I18n.tr("theme_dark", "Тёмная"), "dark")
        self.theme_cb.addItem(I18n.tr("theme_light", "Светлая"), "light")
        self.theme_cb.addItem(I18n.tr("theme_custom", "Кастомная"), "custom")
        cur_theme = self.config.get("theme", "dark")
        idx_t = self.theme_cb.findData(cur_theme)
        if idx_t >= 0: self.theme_cb.setCurrentIndex(idx_t)
        
        self.btn_edit_theme = QPushButton(I18n.tr("btn_configure_theme", "Настроить..."))
        self.btn_edit_theme.clicked.connect(self._open_theme_editor)
        
        theme_layout.addWidget(self.theme_cb, 1)
        theme_layout.addWidget(self.btn_edit_theme)
        form.addRow(I18n.tr("settings_theme", "Тема:"), theme_layout)

        l.addLayout(form)
        l.addSpacing(20)

        # ГЛОБАЛЬНАЯ НАСТРОЙКА БЕЙДЖЕЙ
        self.cb_badges = QCheckBox(I18n.tr("settings_show_badges_global", "Показывать бейджи загрузчиков на иконках сборок"))
        self.cb_badges.setChecked(self.config.get("show_badges", True))
        self.cb_badges.toggled.connect(self._toggle_badges)
        l.addWidget(self.cb_badges)
        # --------------------------------

        l.addStretch()

        save = QPushButton(I18n.tr("btn_save", "Сохранить"))
        save.setObjectName("PrimaryGreen")
        save.setFixedHeight(36)
        save.clicked.connect(self._save_customization)
        l.addWidget(save, alignment=Qt.AlignRight)
        return w

    def _toggle_badges(self, checked):
        """Мгновенно применяет настройку бейджей."""
        self.config.set("show_badges", checked)
        self.appearance_changed.emit()

    def _open_theme_editor(self):
        from ui.dialogs.theme_editor_dialog import ThemeEditorDialog
        dlg = ThemeEditorDialog(self)
        if dlg.exec_() == QDialog.Accepted:
            QApplication.instance().setStyleSheet(get_stylesheet("custom"))
            self.appearance_changed.emit()
            idx = self.theme_cb.findData("custom")
            if idx >= 0: self.theme_cb.setCurrentIndex(idx)

    def _tab_integrations(self):
        w = QWidget()
        l = QVBoxLayout(w)
        l.setContentsMargins(20, 20, 20, 20)
        l.setSpacing(12)

        form = QFormLayout()
        form.setSpacing(10)
        self.cf_key_edit = QLineEdit(self.config.get("curseforge_api_key", ""))
        self.cf_key_edit.setPlaceholderText("Пусто — используется встроенный ключ")
        form.addRow(I18n.tr("settings_cf_key", "CurseForge API key"), self.cf_key_edit)
        self.news_url_edit = QLineEdit(self.config.get("news_feed_url", ""))
        self.news_url_edit.setPlaceholderText("Пусто — адрес, зашитый в сборку")
        form.addRow(I18n.tr("settings_news_url", "URL своей ленты новостей"), self.news_url_edit)
        l.addLayout(form)
        
        hint = QLabel(I18n.tr("settings_cf_hint", "Получить ключ: <a href='https://console.curseforge.com/' style='color: #7ee8b0;'>console.curseforge.com</a> → API Keys.\nModrinth работает без ключа."))
        hint.setOpenExternalLinks(True)
        hint.setWordWrap(True)
        hint.setStyleSheet("opacity: 0.7; font-size: 11px;")
        l.addWidget(hint)
        news_hint = QLabel(I18n.tr("settings_news_hint", "Адрес файла news.json со своими новостями (формат — examples/news.example.json). Пусто — адрес, зашитый в сборку."))
        news_hint.setWordWrap(True)
        news_hint.setStyleSheet("opacity: 0.7; font-size: 11px;")
        l.addWidget(news_hint)
        l.addStretch()

        save = QPushButton(I18n.tr("btn_save", "Сохранить"))
        save.setObjectName("PrimaryGreen")
        save.setFixedHeight(36)
        save.clicked.connect(self._save_integrations)
        l.addWidget(save, alignment=Qt.AlignRight)
        return w

    def _save_general(self):
        self.config.set("username", self.username_edit.text().strip() or "Player")
        self.config.set("memory", self.mem_spin.value())
        QMessageBox.information(self, I18n.tr("success", "Успех"), I18n.tr("msg_saved", "Сохранено"))

    def _save_java(self):
        self.config.set("java_path", self.java_path_edit.text().strip() or None)
        QMessageBox.information(self, I18n.tr("success", "Успех"), I18n.tr("msg_saved", "Сохранено"))

    def _save_customization(self):
        self.config.set("language", self.lang_cb.currentData())
        self.config.set("theme", self.theme_cb.currentData())
        self._show_restart_dialog()

    def _save_integrations(self):
        self.config.set("curseforge_api_key", self.cf_key_edit.text().strip())
        self.config.set("news_feed_url", self.news_url_edit.text().strip())
        QMessageBox.information(self, I18n.tr("success", "Успех"), I18n.tr("msg_saved", "Сохранено"))

    def _pick_java(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите java")
        if path:
            self.java_path_edit.setText(path)