from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QLineEdit, QHBoxLayout, QPushButton, QMessageBox)

class RenameDialog(QDialog):
    def __init__(self, current_name, existing_names=None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Переименовать сборку")
        self.setFixedSize(420, 190)
        self._existing = set(existing_names or [])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Новое название:"))
        self.edit = QLineEdit(current_name)
        self.edit.selectAll()
        layout.addWidget(self.edit)
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Переименовать"); ok.setObjectName("PrimaryGreen"); ok.clicked.connect(self._on_ok)
        row.addWidget(cancel); row.addWidget(ok)
        layout.addLayout(row)
        self._original = current_name
        self.edit.returnPressed.connect(self._on_ok)

    def _on_ok(self):
        new_name = self.edit.text().strip()
        if not new_name: QMessageBox.warning(self, "Ошибка", "Название не может быть пустым"); return
        if new_name != self._original and new_name in self._existing:
            QMessageBox.warning(self, "Ошибка", "Сборка с таким названием уже существует"); return
        self.accept()

    def value(self) -> str:
        return self.edit.text().strip()