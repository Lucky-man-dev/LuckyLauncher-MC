from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QLabel, QProgressBar,
                             QPushButton, QHBoxLayout)
from PyQt5.QtCore import Qt, pyqtSignal, QThread
from PyQt5.QtGui import QFont


class _InstallWorker(QThread):
    progress = pyqtSignal(str, int)
    finished_ok = pyqtSignal()
    failed = pyqtSignal(str)

    def __init__(self, vm, version_id):
        super().__init__()
        self.vm = vm
        self.version_id = version_id

    def run(self):
        try:
            self.vm.install(self.version_id,
                            progress_cb=lambda msg, pct: self.progress.emit(msg, pct))
            self.finished_ok.emit()
        except Exception as e:
            self.failed.emit(str(e))


class LaunchDialog(QDialog):
    def __init__(self, vm, version_id, parent=None):
        super().__init__(parent)
        self.vm = vm
        self.setWindowTitle(f"Загрузка {version_id}")
        self.setModal(True)
        self.setFixedSize(480, 180)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel(f"Установка версии {version_id}")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        layout.addWidget(title)

        self.status = QLabel("Подготовка...")
        self.status.setStyleSheet("color: #9a9aa4; font-size: 12px;")
        self.status.setWordWrap(True)
        layout.addWidget(self.status)

        self.bar = QProgressBar()
        self.bar.setRange(0, 100)
        self.bar.setValue(0)
        layout.addWidget(self.bar)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.cancel_btn = QPushButton("Отмена")
        self.cancel_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.cancel_btn)
        layout.addLayout(btn_row)

        self._worker = _InstallWorker(vm, version_id)
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self.accept)
        self._worker.failed.connect(self._on_failed)
        self._worker.start()

    def _on_progress(self, msg, pct):
        self.status.setText(msg)
        self.bar.setValue(pct)

    def reject(self):
        # Окно закрыли (кнопка, Esc, крестик), а установка ещё идёт: без отмены поток продолжит качать
        # уже после закрытия окна и помешает следующему запуску той же версии
        if self._worker is not None and self._worker.isRunning():
            self.vm.cancel()
        super().reject()

    def _on_failed(self, err):
        if "отменена" in err.lower():
            return  # отказ от установки — не ошибка
        self.status.setText(f"Ошибка: {err}")
        self.status.setStyleSheet("color: #ff4d4d; font-size: 12px;")
        self.bar.setValue(0)
        self.cancel_btn.setText("Закрыть")