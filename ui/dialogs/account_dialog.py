"""Диалог входа в Yggdrasil-сервис (Ely.by / LittleSkin / custom)."""
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel,
                             QLineEdit, QComboBox, QPushButton, QFormLayout,
                             QMessageBox, QProgressDialog)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QUrl
from PyQt5.QtGui import QDesktopServices

from core.yggdrasil_manager import YggdrasilManager, SERVICES, YggdrasilError
from core.i18n import I18n


class _AuthWorker(QThread):
    done = pyqtSignal(dict)
    error = pyqtSignal(str)

    def __init__(self, ym, api_url, username, password, totp):
        super().__init__()
        self.ym = ym
        self.api_url = api_url
        self.username = username
        self.password = password
        self.totp = totp

    def run(self):
        try:
            profile = self.ym.authenticate(self.api_url, self.username, self.password, self.totp)
            self.done.emit(profile)
        except YggdrasilError as e:
            self.error.emit(str(e))
        except Exception as e:
            self.error.emit(I18n.tr("auth_unexpected_error", "Неожиданная ошибка: {err}").format(err=e))


class AccountDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.ym = YggdrasilManager(config)
        self._worker = None
        self._progress = None

        self.setWindowTitle(I18n.tr("auth_window_title", "Вход в аккаунт"))
        self.setFixedSize(480, 450)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)

        title = QLabel(I18n.tr("auth_title", "Вход в аккаунт Minecraft"))
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)

        hint = QLabel(I18n.tr(
            "auth_hint",
            "Выберите сервис, укажите логин и пароль. Скин будет виден в игре, "
            "если сервер поддерживает этот сервис или установлен CustomSkinLoader."
        ))
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #9a9aa4; font-size: 11px;")
        layout.addWidget(hint)

        form = QFormLayout()
        form.setSpacing(8)

        self.service_cb = QComboBox()
        for key, srv in SERVICES.items():
            self.service_cb.addItem(srv["name"], key)
        self.service_cb.addItem(I18n.tr("auth_service_custom", "Другой (URL)"), "custom")
        self.service_cb.currentIndexChanged.connect(self._on_service_changed)
        form.addRow(I18n.tr("auth_service", "Сервис:"), self.service_cb)

        self.custom_url_lbl = QLabel(I18n.tr("auth_custom_url", "API URL:"))
        self.custom_url_edit = QLineEdit()
        self.custom_url_edit.setPlaceholderText("https://example.com/api/yggdrasil")
        self.custom_url_lbl.setVisible(False)
        self.custom_url_edit.setVisible(False)
        form.addRow(self.custom_url_lbl, self.custom_url_edit)

        self.warning_lbl = QLabel(I18n.tr(
            "auth_custom_warning",
            "Может не работать. Используйте, только если уверены в сервисе "
            "и знаете его API URL."
        ))
        self.warning_lbl.setWordWrap(True)
        self.warning_lbl.setStyleSheet("color: #d95252; font-size: 11px;")
        self.warning_lbl.setVisible(False)
        form.addRow("", self.warning_lbl)

        self.login_edit = QLineEdit()
        self.login_edit.setPlaceholderText(I18n.tr("auth_login_placeholder", "Ник или email"))
        form.addRow(I18n.tr("auth_login", "Логин:"), self.login_edit)

        self.pass_edit = QLineEdit()
        self.pass_edit.setEchoMode(QLineEdit.Password)
        self.pass_edit.setPlaceholderText(I18n.tr("auth_password_placeholder", "Пароль"))
        form.addRow(I18n.tr("auth_password", "Пароль:"), self.pass_edit)

        self.totp_edit = QLineEdit()
        self.totp_edit.setPlaceholderText(I18n.tr("auth_totp_placeholder", "Оставьте пустым, если 2FA выключена"))
        form.addRow(I18n.tr("auth_totp", "Код 2FA:"), self.totp_edit)

        layout.addLayout(form)
        layout.addStretch()

        btn_row = QHBoxLayout()
        self.register_btn = QPushButton(I18n.tr("auth_register", "Регистрация"))
        self.register_btn.clicked.connect(self._open_register)
        btn_row.addWidget(self.register_btn)
        btn_row.addStretch()
        cancel_btn = QPushButton(I18n.tr("btn_cancel", "Отмена"))
        cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(cancel_btn)
        self.login_btn = QPushButton(I18n.tr("auth_login_btn", "Войти"))
        self.login_btn.setObjectName("PrimaryGreen")
        self.login_btn.clicked.connect(self._on_login)
        self.pass_edit.returnPressed.connect(self._on_login)
        btn_row.addWidget(self.login_btn)
        layout.addLayout(btn_row)

        self._on_service_changed()

    def _current_service(self):
        key = self.service_cb.currentData()
        return key, SERVICES.get(key, {})

    def _on_service_changed(self):
        key, _srv = self._current_service()
        is_custom = (key == "custom")
        self.custom_url_lbl.setVisible(is_custom)
        self.custom_url_edit.setVisible(is_custom)
        self.warning_lbl.setVisible(is_custom)
        self.login_edit.setFocus()

    def _open_register(self):
        key, srv = self._current_service()
        if key == "custom":
            url = self.custom_url_edit.text().strip()
            if not url:
                QMessageBox.information(
                    self, I18n.tr("auth_register", "Регистрация"),
                    I18n.tr("auth_register_custom_hint",
                            "Откройте сайт выбранного сервиса в браузере и зарегистрируйтесь.")
                )
                return
            QDesktopServices.openUrl(QUrl(url))
            return
        QDesktopServices.openUrl(QUrl(srv.get("register") or srv.get("site") or ""))

    def _on_login(self):
        if self._worker is not None and self._worker.isRunning():
            return

        key, srv = self._current_service()
        if key == "custom":
            api_url = self.custom_url_edit.text().strip()
            if not api_url:
                QMessageBox.warning(self, I18n.tr("error", "Ошибка"),
                                    I18n.tr("auth_custom_url_empty", "Укажите API URL сервиса."))
                return
            service_key = "custom"
        else:
            api_url = srv["api"]
            service_key = key

        username = self.login_edit.text().strip()
        password = self.pass_edit.text()
        totp = self.totp_edit.text().strip() or None
        if not username or not password:
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"),
                                I18n.tr("auth_fields_empty", "Введите логин и пароль."))
            return

        self.login_btn.setEnabled(False)
        self._progress = QProgressDialog(I18n.tr("auth_progress", "Вход в аккаунт…"), None, 0, 0, self)
        self._progress.setWindowTitle(I18n.tr("auth_window_title", "Вход в аккаунт"))
        self._progress.setWindowModality(Qt.WindowModal)
        self._progress.setMinimumDuration(0)
        self._progress.setCancelButton(None)
        self._progress.show()

        self._worker = _AuthWorker(self.ym, api_url, username, password, totp)
        self._worker.done.connect(lambda p: self._on_success(p, service_key, api_url))
        self._worker.error.connect(self._on_error)
        self._worker.start()

    def _on_success(self, profile, service_key, api_url):
        self._close_progress()
        self.login_btn.setEnabled(True)

        accounts = dict(self.config.get("accounts") or {})
        accounts[service_key] = {
            "username": profile["name"],
            "uuid": profile["uuid"],
            "service": service_key,
            "api_url": api_url,
        }
        self.config.set("accounts", accounts)
        self.config.set("active_account", service_key)
        QMessageBox.information(
            self, I18n.tr("success", "Готово"),
            I18n.tr("auth_success",
                    "Вы вошли как {name}.\nСкин будет применяться при следующем запуске игры.").format(name=profile['name'])
        )
        self.accept()

    def _on_error(self, msg):
        self._close_progress()
        self.login_btn.setEnabled(True)
        QMessageBox.critical(self, I18n.tr("auth_error_title", "Ошибка входа"), msg)

    def _close_progress(self):
        if self._progress:
            self._progress.close()
            self._progress = None

    def closeEvent(self, e):
        if self._worker is not None and self._worker.isRunning():
            try:
                self._worker.done.disconnect()
                self._worker.error.disconnect()
            except TypeError:
                pass
            self._worker.wait(3000)
        self._close_progress()
        super().closeEvent(e)