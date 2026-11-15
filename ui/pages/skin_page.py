from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QPushButton, QFileDialog, QInputDialog,
                             QListWidget, QListWidgetItem, QMessageBox)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QImage, QIcon
from ui.widgets.skin_view import SkinView
from ui.assets_helper import get_asset
from core.i18n import I18n

class SkinPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        from core.skin_manager import SkinManager
        self.sm = SkinManager(config.app_dir)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)

        title = QLabel(I18n.tr("skin_title", "Скин"))
        title.setObjectName("BigTitle")
        layout.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(20)

        left = QVBoxLayout()
        left.setSpacing(10)

        folder_icon = get_asset("icons", "folder.png")
        pencil_icon = get_asset("icons", "pencil.png")

        self.upload_btn = QPushButton(I18n.tr("skin_upload", "Загрузить PNG"))
        self.upload_btn.setFixedHeight(40)
        if folder_icon: self.upload_btn.setIcon(QIcon(folder_icon))
        self.upload_btn.clicked.connect(self._upload)
        left.addWidget(self.upload_btn)

        self.rename_btn = QPushButton(I18n.tr("skin_rename", "Назвать скин"))
        self.rename_btn.setFixedHeight(40)
        if pencil_icon: self.rename_btn.setIcon(QIcon(pencil_icon))
        self.rename_btn.clicked.connect(self._rename)
        left.addWidget(self.rename_btn)

        left.addSpacing(8)
        lbl = QLabel(I18n.tr("skin_my_skins", "МОИ СКИНЫ"))
        lbl.setObjectName("SectionTitle")
        left.addWidget(lbl)

        self.list_widget = QListWidget()
        self.list_widget.itemClicked.connect(self._on_pick)
        left.addWidget(self.list_widget, 1)
        body.addLayout(left, 0)

        right = QVBoxLayout()
        right.setSpacing(8)

        self.skin_view = SkinView()
        right.addWidget(self.skin_view, 1)

        self.skin_name = QLabel(I18n.tr("skin_not_selected", "Скин не выбран"))
        self.skin_name.setAlignment(Qt.AlignCenter)
        self.skin_name.setStyleSheet("font-size: 15px; font-weight: 600; color: #2e9e6b;") # Изменено на зеленый для светлой темы
        right.addWidget(self.skin_name)

        hint = QLabel(I18n.tr("skin_hint", "Двойной клик — пауза/продолжить авто-вращение"))
        hint.setAlignment(Qt.AlignCenter)
        hint.setStyleSheet("font-size: 11px; opacity: 0.6;")
        right.addWidget(hint)

        body.addLayout(right, 1)
        layout.addLayout(body, 1)
        self._reload()

    def _reload(self):
        self.list_widget.clear()
        skins = self.sm.list_skins()
        if not skins:
            self.sm.get_default_skin()
            skins = self.sm.list_skins()
        for s in skins:
            it = QListWidgetItem(s["name"])
            it.setData(Qt.UserRole, s["path"])
            self.list_widget.addItem(it)
        if skins:
            self.list_widget.setCurrentRow(0)
            self._show_skin(skins[0])

    def _on_pick(self, item):
        path = item.data(Qt.UserRole)
        self._show_skin({"name": item.text(), "path": path})

    def _show_skin(self, s):
        img = QImage(s["path"])
        if img.isNull(): return
        self.skin_view.set_skin(img)
        self.skin_name.setText(s["name"])

    def _upload(self):
        path, _ = QFileDialog.getOpenFileName(self, I18n.tr("skin_choose_png", "Выберите PNG-скин"), "", "Images (*.png)")
        if not path: return
        try:
            self.sm.import_skin(path)
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self._reload()

    def _rename(self):
        item = self.list_widget.currentItem()
        if not item: return
        new_name, ok = QInputDialog.getText(self, I18n.tr("skin_rename", "Назвать скин"), I18n.tr("skin_rename_prompt", "Новое имя:"), text=item.text())
        if not ok or not new_name.strip(): return
        try:
            self.sm.rename_skin(item.text(), new_name.strip())
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self._reload()