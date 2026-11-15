from pathlib import Path
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QLineEdit, QFileDialog, QFormLayout, QMessageBox, QProgressDialog)
from PyQt5.QtCore import Qt, QThread, pyqtSignal

class _ImportWorker(QThread):
    progress = pyqtSignal(int, int, str)
    finished = pyqtSignal(bool, dict, str)
    def __init__(self, import_manager, path, fmt, target_name):
        super().__init__()
        self.im, self.path, self.fmt, self.target_name = import_manager, path, fmt, target_name
    def run(self):
        try:
            data = self.im.import_build(self.path, self.fmt, self.target_name, progress_cb=lambda d, t, s: self.progress.emit(d, t, s))
            self.finished.emit(True, data, "")
        except Exception as e:
            self.finished.emit(False, {}, str(e))

class ImportDialog(QDialog):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self._worker = None
        self._progress = None
        self._detected_fmt = None
        self._imported = None
        self.setWindowTitle("Импортировать сборку")
        self.setFixedSize(540, 360)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        title = QLabel("Импорт сборки"); title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)
        hint = QLabel("Поддерживаются: Lucky (.zip), Prism (.zip), Modrinth (.mrpack), CurseForge (.zip)"); hint.setStyleSheet("color: #9a9aa4; font-size: 11px;"); hint.setWordWrap(True)
        layout.addWidget(hint)
        row = QHBoxLayout()
        self.path_edit = QLineEdit(); self.path_edit.setPlaceholderText("Путь к файлу архива…"); self.path_edit.textChanged.connect(self._on_path_changed)
        row.addWidget(self.path_edit, 1)
        browse = QPushButton("Обзор…"); browse.clicked.connect(self._browse); row.addWidget(browse)
        layout.addLayout(row)
        form = QFormLayout(); form.setSpacing(8)
        self.fmt_lbl = QLabel("—"); form.addRow("Формат", self.fmt_lbl)
        self.name_edit = QLineEdit(); self.name_edit.setPlaceholderText("Оставьте пустым — взять из архива"); form.addRow("Название", self.name_edit)
        layout.addLayout(form)
        self.info_lbl = QLabel(""); self.info_lbl.setStyleSheet("color: #9a9aa4; font-size: 12px;"); self.info_lbl.setWordWrap(True)
        layout.addWidget(self.info_lbl)
        layout.addStretch()
        bottom = QHBoxLayout(); bottom.addStretch()
        cancel = QPushButton("Отмена"); cancel.clicked.connect(self.reject)
        self.ok_btn = QPushButton("Импортировать"); self.ok_btn.setObjectName("PrimaryGreen"); self.ok_btn.setEnabled(False); self.ok_btn.clicked.connect(self._start_import)
        bottom.addWidget(cancel); bottom.addWidget(self.ok_btn)
        layout.addLayout(bottom)

    def _browse(self):
        path, _ = QFileDialog.getOpenFileName(self, "Выберите архив сборки", "", "Архивы сборок (*.zip *.mrpack);;Все файлы (*)")
        if path: self.path_edit.setText(path)

    def _on_path_changed(self, text):
        self._detected_fmt = None; self.fmt_lbl.setText("—"); self.info_lbl.setText(""); self.ok_btn.setEnabled(False)
        if not text.strip(): return
        path = Path(text.strip())
        if not path.is_file(): self.fmt_lbl.setText("файл не найден"); return
        from core.import_manager import ImportManager, ImportFormat
        from core.build_manager import BuildManager
        try:
            im = ImportManager(BuildManager(self.config.app_dir))
            fmt = im.detect_format(path)
        except Exception as e: self.fmt_lbl.setText(f"ошибка: {e}"); return
        if not fmt: self.fmt_lbl.setText("не удалось определить"); self.info_lbl.setText("Файл не похож ни на один из поддерживаемых форматов."); return
        self._detected_fmt = fmt
        self.fmt_lbl.setText(ImportFormat.LABELS.get(fmt, fmt))
        self.info_lbl.setText(f"Файл: {path.name}")
        self.ok_btn.setEnabled(True)
        if not self.name_edit.text().strip(): self.name_edit.setPlaceholderText(path.stem)

    def _start_import(self):
        path = self.path_edit.text().strip()
        if not path or not self._detected_fmt: return
        from core.import_manager import ImportManager
        from core.build_manager import BuildManager
        bm = BuildManager(self.config.app_dir)
        im = ImportManager(bm)
        target = self.name_edit.text().strip() or None
        self.ok_btn.setEnabled(False)
        self._progress = QProgressDialog("Подготовка импорта…", None, 0, 100, self)
        self._progress.setWindowTitle("Импорт сборки"); self._progress.setWindowModality(Qt.WindowModal)
        self._progress.setMinimumDuration(0); self._progress.setAutoClose(False); self._progress.setAutoReset(False); self._progress.setCancelButton(None)
        self._progress.setValue(0); self._progress.show()
        self._worker = _ImportWorker(im, path, self._detected_fmt, target)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished.connect(self._on_finished)
        self._worker.start()

    def _on_progress(self, done, total, label):
        if not self._progress: return
        self._progress.setValue(int(done * 100 / max(total, 1)))
        self._progress.setLabelText(f"{label}\n({done} из {total})")

    def _on_finished(self, ok, data, err):
        if self._progress: self._progress.close(); self._progress = None
        self.ok_btn.setEnabled(True)
        if not ok: QMessageBox.critical(self, "Ошибка импорта", err); return
        warnings = data.get("import_warnings") or []
        summary = data.get("import_summary") or {}
        lines = [f"Сборка «{data.get('name')}» успешно импортирована."]
        if summary:
            lines.append("\nИмпортировано:")
            labels = {"mods": "модов", "resourcepacks": "ресурспаков", "shaderpacks": "шейдеров", "saves": "миров", "config_files": "файлов конфигов"}
            for key, label in labels.items():
                if summary.get(key): lines.append(f"  • {label}: {summary[key]}")
            if summary.get("servers_dat"): lines.append("  • servers.dat: есть")
            if not any(summary.get(k) for k in labels): lines.append("  • (файлов игры не обнаружено)")
        if warnings: lines.append(f"\nНе удалось скачать {len(warnings)} файл(ов) — они не были добавлены в сборку.")
        QMessageBox.information(self, "Импорт завершён", "\n".join(lines))
        self._imported = data; self.accept()

    def imported_build(self): return self._imported