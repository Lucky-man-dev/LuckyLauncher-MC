from pathlib import Path

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QFileDialog, QInputDialog,
                             QListWidget, QListWidgetItem, QMessageBox,
                             QTabWidget, QMenu)
from PyQt5.QtCore import Qt, QSize, QUrl, pyqtSignal
from PyQt5.QtGui import QImage, QIcon, QPixmap, QDesktopServices

from ui.widgets.skin_view import SkinView
from ui.widgets.account_widget import AccountWidget
from ui.assets_helper import get_asset
from ui.dialogs.confirm_dialog import ConfirmDialog
from ui.dialogs.rename_dialog import RenameDialog
from core.i18n import I18n
from core.skin_manager import SkinManager


class _SkinListWidget(QListWidget):
    """QListWidget с поддержкой drag&drop PNG."""
    file_dropped = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            for url in event.mimeData().urls():
                if url.toLocalFile().lower().endswith(".png"):
                    event.acceptProposedAction()
                    return
        event.ignore()

    def dragMoveEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()
            return
        event.ignore()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = url.toLocalFile()
            if path.lower().endswith(".png"):
                self.file_dropped.emit(path)
                event.acceptProposedAction()
                return
        event.ignore()


class SkinPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self.sm = SkinManager(config.app_dir)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(24, 20, 24, 20)
        main_layout.setSpacing(14)

        title = QLabel(I18n.tr("skin_title", "Скин"))
        title.setObjectName("BigTitle")
        main_layout.addWidget(title)

        self.tabs = QTabWidget()
        main_layout.addWidget(self.tabs, 1)

        # ---------- Вкладка 1: Локальные скины ----------
        self.local_tab = QWidget()
        local_layout = QHBoxLayout(self.local_tab)
        local_layout.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(10)

        folder_icon = get_asset("icons", "folder.png")
        pencil_icon = get_asset("icons", "pencil.png")

        self.upload_btn = QPushButton(I18n.tr("skin_upload", "Загрузить PNG"))
        self.upload_btn.setFixedHeight(40)
        if folder_icon:
            self.upload_btn.setIcon(QIcon(folder_icon))
        self.upload_btn.clicked.connect(self._upload)
        left.addWidget(self.upload_btn)

        self.rename_btn = QPushButton(I18n.tr("skin_rename", "Назвать скин"))
        self.rename_btn.setFixedHeight(40)
        if pencil_icon:
            self.rename_btn.setIcon(QIcon(pencil_icon))
        self.rename_btn.clicked.connect(self._rename)
        left.addWidget(self.rename_btn)

        self.apply_btn = QPushButton(I18n.tr("skin_apply", "Применить"))
        self.apply_btn.setFixedHeight(40)
        self.apply_btn.setObjectName("PrimaryGreen")
        self.apply_btn.clicked.connect(self._apply)
        left.addWidget(self.apply_btn)

        left.addSpacing(8)
        lbl = QLabel(I18n.tr("skin_my_skins", "МОИ СКИНЫ"))
        lbl.setObjectName("SectionTitle")
        left.addWidget(lbl)

        self.list_widget = _SkinListWidget()
        self.list_widget.setIconSize(QSize(32, 32))
        self.list_widget.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._show_context_menu)
        self.list_widget.itemClicked.connect(self._on_pick)
        self.list_widget.file_dropped.connect(self._import_with_dialog)
        left.addWidget(self.list_widget, 1)

        local_layout.addLayout(left, 0)

        right = QVBoxLayout()
        right.setSpacing(8)

        self.skin_view = SkinView()
        right.addWidget(self.skin_view, 1)

        self.skin_name = QLabel(I18n.tr("skin_not_selected", "Скин не выбран"))
        self.skin_name.setAlignment(Qt.AlignCenter)
        self.skin_name.setObjectName("SkinName")
        right.addWidget(self.skin_name)

        hint = QLabel(I18n.tr("skin_hint", "Двойной клик — пауза/продолжить авто-вращение"))
        hint.setAlignment(Qt.AlignCenter)
        hint.setObjectName("SkinHint")
        right.addWidget(hint)

        local_layout.addLayout(right, 1)
        self.tabs.addTab(self.local_tab, I18n.tr("skin_tab_local", "Локальные"))

        # ---------- Вкладка 2: Аккаунт ----------
        self.account_tab = AccountWidget(config, self)
        self.tabs.addTab(self.account_tab, I18n.tr("skin_tab_account", "Аккаунт"))

        self._reload()

    # ---------- список ----------
    def _reload(self):
        self.list_widget.clear()
        skins = self.sm.list_skins()
        if not skins:
            self.sm.get_default_skin()
            skins = self.sm.list_skins()

        active_skin = self.config.get("active_skin")
        current_row = 0
        for i, s in enumerate(skins):
            it = QListWidgetItem(s["name"])
            it.setData(Qt.UserRole, s["path"])
            it.setData(Qt.UserRole + 1, s.get("model", "classic"))
            it.setData(Qt.UserRole + 2, s["name"])

            pix = QPixmap(s["path"])
            if not pix.isNull():
                it.setIcon(QIcon(pix.scaled(32, 32, Qt.KeepAspectRatio, Qt.FastTransformation)))

            if s["name"] == active_skin:
                it.setText(f"{s['name']}  ✓")
                current_row = i

            self.list_widget.addItem(it)

        if skins:
            self.list_widget.setCurrentRow(current_row)
            self._show_skin(skins[current_row])
        else:
            self.skin_view.clear()
            self.skin_name.setText(I18n.tr("skin_not_selected", "Скин не выбран"))

    def _on_pick(self, item):
        if not item:
            return
        skin_name = item.data(Qt.UserRole + 2)
        path = item.data(Qt.UserRole)
        model = item.data(Qt.UserRole + 1)
        self._show_skin({"name": skin_name, "path": path, "model": model})

    def _show_skin(self, s):
        img = QImage(s["path"])
        if img.isNull():
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"),
                                I18n.tr("skin_load_error", "Не удалось загрузить изображение скина."))
            return
        self.skin_view.set_skin(img, s.get("model", "classic"))
        self.skin_name.setText(s["name"])

    # ---------- действия ----------
    def _upload(self):
        path, _ = QFileDialog.getOpenFileName(
            self, I18n.tr("skin_choose_png", "Выберите PNG-скин"), "", "Images (*.png)"
        )
        if not path:
            return
        self._import_with_dialog(path)

    def _import_with_dialog(self, path):
        default_name = Path(path).stem
        new_name, ok = QInputDialog.getText(
            self,
            I18n.tr("skin_rename", "Назвать скин"),
            I18n.tr("skin_rename_prompt", "Новое имя:"),
            text=default_name,
        )
        if not ok or not new_name.strip():
            return
        try:
            self.sm.import_skin(path, name=new_name.strip())
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self._reload()

    def _rename(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        old_name = item.data(Qt.UserRole + 2)
        dlg = RenameDialog(old_name, [s["name"] for s in self.sm.list_skins()], self)
        if dlg.exec_() != dlg.Accepted:
            return
        new_name = dlg.value()
        try:
            self.sm.rename_skin(old_name, new_name)
            if self.config.get("active_skin") == old_name:
                self.config.set("active_skin", new_name)
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self._reload()

    def _apply(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        skin_name = item.data(Qt.UserRole + 2)
        self.config.set("active_skin", skin_name)
        self._reload()
        QMessageBox.information(
            self,
            I18n.tr("success", "Готово"),
            I18n.tr("skin_applied", "Скин «{name}» применён.").format(name=skin_name),
        )

    def _delete(self):
        item = self.list_widget.currentItem()
        if not item:
            return
        skin_name = item.data(Qt.UserRole + 2)
        if skin_name == "default":
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"),
                                I18n.tr("skin_delete_default", "Скин по умолчанию нельзя удалить."))
            return
        if skin_name == self.config.get("active_skin"):
            QMessageBox.warning(
                self, I18n.tr("error", "Ошибка"),
                I18n.tr("skin_delete_active", "Нельзя удалить активный скин. Сначала выберите другой."),
            )
            return
        dlg = ConfirmDialog(
            I18n.tr("skin_delete_title", "Удаление"),
            I18n.tr("skin_delete_confirm", "Удалить скин «{name}»?").format(name=skin_name),
            danger=True, parent=self,
        )
        if dlg.exec_() != dlg.Accepted:
            return
        try:
            self.sm.delete_skin(skin_name)
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self._reload()

    # ---------- контекстное меню ----------
    def _show_context_menu(self, pos):
        item = self.list_widget.itemAt(pos)
        if not item:
            return
        self.list_widget.setCurrentItem(item)

        menu = QMenu(self)
        apply_act = menu.addAction(I18n.tr("skin_apply", "Применить"))
        rename_act = menu.addAction(I18n.tr("ctx_rename", "Переименовать"))
        delete_act = menu.addAction(I18n.tr("ctx_delete", "Удалить"))
        menu.addSeparator()
        folder_act = menu.addAction(I18n.tr("skin_open_folder", "Открыть папку скинов"))

        action = menu.exec_(self.list_widget.mapToGlobal(pos))
        if action == apply_act:
            self._apply()
        elif action == rename_act:
            self._rename()
        elif action == delete_act:
            self._delete()
        elif action == folder_act:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.sm.base_dir)))