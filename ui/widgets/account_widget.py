"""Вкладка «Аккаунт»: вход/выход Yggdrasil, превью скина с сервера."""
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QMessageBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QImage
import requests

from ui.widgets.skin_view import SkinView
from ui.dialogs.account_dialog import AccountDialog
from ui.dialogs.confirm_dialog import ConfirmDialog
from core.yggdrasil_manager import YggdrasilManager
from core.i18n import I18n


class _SkinFetchWorker(QThread):
    done = pyqtSignal(QImage, str)
    error = pyqtSignal(str)

    def __init__(self, ym, api_url, uuid):
        super().__init__()
        self.ym = ym
        self.api_url = api_url
        self.uuid = uuid

    def run(self):
        try:
            profile = self.ym.get_profile(self.api_url, self.uuid)
            if not profile or not profile.get("skin_url"):
                self.error.emit(I18n.tr("account_skin_not_found", "Скин не найден на сервере."))
                return
            r = requests.get(profile["skin_url"], timeout=15)
            r.raise_for_status()
            img = QImage()
            img.loadFromData(r.content)
            if img.isNull():
                self.error.emit(I18n.tr("account_skin_read_error", "Не удалось прочитать изображение скина."))
                return
            self.done.emit(img, profile.get("model", "classic"))
        except Exception as e:
            self.error.emit(str(e))


class AccountWidget(QWidget):
    skin_changed = pyqtSignal()

    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.ym = YggdrasilManager(config)
        self._fetch_worker = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        self.title = QLabel(I18n.tr("account_title", "Аккаунт"))
        self.title.setObjectName("BigTitle")
        layout.addWidget(self.title)

        body = QHBoxLayout()
        body.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(10)

        self.status_lbl = QLabel()
        self.status_lbl.setWordWrap(True)
        self.status_lbl.setObjectName("AccountStatus")
        left.addWidget(self.status_lbl)

        self.login_btn = QPushButton(I18n.tr("account_login", "Войти в аккаунт"))
        self.login_btn.setFixedHeight(40)
        self.login_btn.setObjectName("PrimaryGreen")
        self.login_btn.clicked.connect(self._on_login)
        left.addWidget(self.login_btn)

        self.logout_btn = QPushButton(I18n.tr("account_logout", "Выйти"))
        self.logout_btn.setFixedHeight(40)
        self.logout_btn.clicked.connect(self._on_logout)
        left.addWidget(self.logout_btn)

        left.addStretch()
        body.addLayout(left, 0)

        right = QVBoxLayout()
        self.skin_view = SkinView()
        right.addWidget(self.skin_view, 1)
        self.nick_lbl = QLabel()
        self.nick_lbl.setAlignment(Qt.AlignCenter)
        self.nick_lbl.setObjectName("SkinName")
        right.addWidget(self.nick_lbl)
        body.addLayout(right, 1)

        layout.addLayout(body, 1)
        self._update_ui()

    def _update_ui(self):
        acc = self.ym.get_active()
        if acc:
            self.status_lbl.setText(
                I18n.tr("account_logged_in", "Вы вошли как <b>{name}</b>.").format(name=acc["username"])
            )
            self.login_btn.setVisible(False)
            self.logout_btn.setVisible(True)
            self.nick_lbl.setText(acc["username"])
            self._fetch_skin(acc)
        else:
            self.status_lbl.setText(I18n.tr(
                "account_not_logged_in",
                "Вы не вошли в аккаунт.\nСкин в игре не будет отображаться, пока вы не войдёте."
            ))
            self.login_btn.setVisible(True)
            self.logout_btn.setVisible(False)
            self.nick_lbl.setText("")
            self.skin_view.clear()

    def _fetch_skin(self, acc):
        if self._fetch_worker is not None and self._fetch_worker.isRunning():
            return
        self._fetch_worker = _SkinFetchWorker(self.ym, acc.get("api_url"), acc.get("uuid"))
        self._fetch_worker.done.connect(self._on_skin_fetched)
        self._fetch_worker.error.connect(self._on_skin_error)
        self._fetch_worker.start()

    def _on_skin_fetched(self, img, model):
        self.skin_view.set_skin(img, model)
        self.skin_changed.emit()

    def _on_skin_error(self, msg):
        print(f"AccountWidget: не удалось загрузить скин — {msg}")

    def _on_login(self):
        dlg = AccountDialog(self.config, self)
        if dlg.exec_() == dlg.Accepted:
            self._update_ui()

    def _on_logout(self):
        acc = self.ym.get_active()
        if not acc:
            return
        cdlg = ConfirmDialog(
            I18n.tr("account_logout_title", "Выход"),
            I18n.tr("account_logout_confirm",
                    "Вы уверены, что хотите выйти из аккаунта {name}?").format(name=acc["username"]),
            parent=self,
        )
        if cdlg.exec_() == cdlg.Accepted:
            self.ym.logout()
            self._update_ui()
            self.skin_changed.emit()