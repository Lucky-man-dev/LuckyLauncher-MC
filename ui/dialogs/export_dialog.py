from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QRadioButton, QButtonGroup, QHBoxLayout, QPushButton, QFileDialog)

class ExportDialog(QDialog):
    FORMATS = [("lucky", "Lucky Launcher (.zip)"), ("prism", "Prism Launcher (.zip)"), ("modrinth", "Modrinth App (.mrpack)"), ("curseforge", "CurseForge App (.zip)")]
    EXT = {"lucky": "zip", "prism": "zip", "modrinth": "mrpack", "curseforge": "zip"}

    def __init__(self, build_name, parent=None):
        super().__init__(parent)
        self.build_name = build_name
        self._result = None
        self.setWindowTitle("Экспорт сборки")
        self.setFixedSize(460, 340)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        layout.addWidget(QLabel("Формат:"))
        self.group = QButtonGroup(self)
        for key, label in self.FORMATS:
            rb = QRadioButton(label)
            rb.setProperty("format_key", key)
            self.group.addButton(rb)
            layout.addWidget(rb)
            if key == "lucky": rb.setChecked(True)
        layout.addStretch()
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        ok = QPushButton("Экспортировать…"); ok.setObjectName("PrimaryGreen"); ok.clicked.connect(self._on_ok)
        row.addWidget(cancel); row.addWidget(ok)
        layout.addLayout(row)

    def _selected_format(self):
        btn = self.group.checkedButton()
        return btn.property("format_key") if btn else "lucky"

    def _on_ok(self):
        fmt = self._selected_format()
        ext = self.EXT[fmt]
        path, _ = QFileDialog.getSaveFileName(self, "Куда сохранить?", f"{self.build_name}.{ext}", f"*.{ext}")
        if not path: return
        if not path.lower().endswith("." + ext): path += "." + ext
        self._result = (fmt, path)
        self.accept()

    def value(self):
        return self._result