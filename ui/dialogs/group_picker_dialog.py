from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QComboBox, QLineEdit, QHBoxLayout, QPushButton)

class GroupPickerDialog(QDialog):
    def __init__(self, current_group, all_groups, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Выбрать группу")
        self.setFixedSize(420, 220)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)
        layout.addWidget(QLabel("Существующая группа:"))
        self.combo = QComboBox()
        self.combo.addItems(sorted(set(all_groups or [])))
        if current_group in all_groups: self.combo.setCurrentText(current_group)
        self.combo.currentTextChanged.connect(self._on_combo_changed)
        layout.addWidget(self.combo)
        layout.addWidget(QLabel("Или новая:"))
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Новая группа")
        layout.addWidget(self.edit)
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        ok = QPushButton("OK"); ok.setObjectName("PrimaryGreen"); ok.clicked.connect(self.accept)
        row.addWidget(cancel); row.addWidget(ok)
        layout.addLayout(row)

    def _on_combo_changed(self, text):
        if text: self.edit.clear()

    def value(self) -> str:
        typed = self.edit.text().strip()
        return typed or self.combo.currentText() or "Мои сборки"