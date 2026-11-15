from pathlib import Path
import shutil
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, 
                             QPushButton, QFileDialog, QMessageBox, QListWidget, 
                             QListWidgetItem, QListView, QAbstractItemView)
from PyQt5.QtCore import Qt, QSize
from PyQt5.QtGui import QPixmap, QIcon
from ui.assets_helper import ASSETS_DIR
from core.i18n import I18n
from core.config import Config

class IconPickerDialog(QDialog):
    def __init__(self, current_icon=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(I18n.tr("icon_picker_title", "Выбрать иконку сборки"))
        self.setFixedSize(540, 460) # Чуть уменьшили высоту
        
        self.config = Config()
        self._selected_icon = current_icon or ""
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        self.list_widget = QListWidget()
        self.list_widget.setViewMode(QListView.IconMode)
        self.list_widget.setIconSize(QSize(64, 64))
        self.list_widget.setGridSize(QSize(90, 90))
        self.list_widget.setSpacing(10)
        self.list_widget.setResizeMode(QListView.Adjust)
        self.list_widget.setMovement(QListView.Static)
        self.list_widget.setSelectionMode(QAbstractItemView.SingleSelection)
        
        self._populate_icons()
        self.list_widget.itemDoubleClicked.connect(self.accept)
        layout.addWidget(self.list_widget, 1)

        row = QHBoxLayout()
        self.btn_custom = QPushButton(I18n.tr("icon_picker_custom", "Загрузить свою..."))
        self.btn_custom.clicked.connect(self._upload_custom)
        row.addWidget(self.btn_custom)
        
        self.btn_reset = QPushButton(I18n.tr("icon_picker_reset", "Сбросить"))
        self.btn_reset.clicked.connect(self._reset)
        row.addWidget(self.btn_reset)
        row.addStretch()
        layout.addLayout(row)

        bottom = QHBoxLayout()
        bottom.addStretch()
        cancel = QPushButton(I18n.tr("btn_cancel", "Отмена"))
        cancel.clicked.connect(self.reject)
        ok = QPushButton(I18n.tr("btn_select", "Применить"))
        ok.setObjectName("PrimaryGreen")
        ok.clicked.connect(self._on_ok)
        bottom.addWidget(cancel)
        bottom.addWidget(ok)
        layout.addLayout(bottom)

    def _populate_icons(self):
        self.list_widget.clear()
        
        builtin_dir = ASSETS_DIR / "images" / "build_icons"
        if builtin_dir.exists():
            for img_path in sorted(builtin_dir.glob("*.png")):
                item = QListWidgetItem(QIcon(str(img_path)), img_path.stem.capitalize())
                item.setData(Qt.UserRole, f"builtin:{img_path.name}")
                item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
                self.list_widget.addItem(item)
                
        loaders_dir = ASSETS_DIR / "images" / "loaders"
        if loaders_dir.exists():
            for img_path in sorted(loaders_dir.glob("*.png")):
                item = QListWidgetItem(QIcon(str(img_path)), img_path.stem.capitalize())
                item.setData(Qt.UserRole, f"builtin:{img_path.name}")
                item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
                self.list_widget.addItem(item)
                
        user_dir = self.config.build_icons_dir
        if user_dir.exists():
            for img_path in sorted(user_dir.glob("*.png")):
                item = QListWidgetItem(QIcon(str(img_path)), img_path.stem)
                item.setData(Qt.UserRole, f"user:{img_path.name}")
                item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
                self.list_widget.addItem(item)
                
        if self._selected_icon:
            for i in range(self.list_widget.count()):
                if self.list_widget.item(i).data(Qt.UserRole) == self._selected_icon:
                    self.list_widget.setCurrentRow(i)
                    break

    def _upload_custom(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите изображение", "", "Изображения (*.png *.jpg *.jpeg)")
        if not path: return
        
        pix = QPixmap(path)
        if pix.isNull():
            QMessageBox.warning(self, "Ошибка", "Не удалось загрузить изображение")
            return
            
        filename = Path(path).name
        dest = self.config.build_icons_dir / filename
        try:
            shutil.copyfile(path, dest)
            item = QListWidgetItem(QIcon(path), Path(filename).stem)
            item.setData(Qt.UserRole, f"user:{filename}")
            item.setTextAlignment(Qt.AlignHCenter | Qt.AlignBottom)
            self.list_widget.addItem(item)
            self.list_widget.setCurrentItem(item)
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось скопировать: {e}")

    def _reset(self):
        self._selected_icon = ""
        self.list_widget.clearSelection()
        self.accept()

    def _on_ok(self):
        item = self.list_widget.currentItem()
        if item:
            self._selected_icon = item.data(Qt.UserRole)
        self.accept()

    def value(self) -> str:
        return self._selected_icon