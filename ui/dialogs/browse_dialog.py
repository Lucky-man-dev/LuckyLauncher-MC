"""Диалог поиска и скачивания контента с Modrinth / CurseForge."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import requests
from PyQt5.QtWidgets import (QDialog, QVBoxLayout, QHBoxLayout, QLineEdit, QComboBox, QPushButton, QListWidget, QListWidgetItem, QLabel, QMessageBox, QProgressDialog)
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QSize, QTimer
from PyQt5.QtGui import QIcon, QImage, QPixmap
from core.platform_api import PlatformAPI
from core.source_tracker import SourceTracker
from ui.worker_keeper import keep_until_finished

class _SearchWorker(QThread):
    done = pyqtSignal(list, str, list); error = pyqtSignal(str)
    def __init__(self, api, platform, query, project_type, game_version, loader):
        super().__init__(); self.api, self.platform, self.query, self.project_type, self.game_version, self.loader = api, platform, query, project_type, game_version, loader
    def run(self):
        try:
            hits = self.api.modrinth_search(self.query, self.project_type, self.game_version, self.loader) if self.platform == "modrinth" else self.api.curseforge_search(self.query, self.project_type, self.game_version, self.loader)
            # Иконки качаем здесь же и параллельно: последовательно через прокси это занимало десятки секунд
            with ThreadPoolExecutor(max_workers=8) as pool:
                icons = list(pool.map(self._fetch_icon, hits))
            self.done.emit(hits, self.platform, icons)
        except Exception as e: self.error.emit(str(e))
    def _fetch_icon(self, hit):
        try: return _image_from_url(self._icon_url(hit))
        except Exception: return QImage()
    def _icon_url(self, hit):
        return hit.get("icon_url") if self.platform == "modrinth" else (hit.get("logo") or {}).get("thumbnailUrl")

class _VersionsWorker(QThread):
    done = pyqtSignal(list, str, str); error = pyqtSignal(str)
    def __init__(self, api, platform, project_id, game_version, loader):
        super().__init__(); self.api, self.platform, self.game_version, self.loader = api, platform, game_version, loader
        # У CurseForge id проекта число, у Modrinth строка; сигнал объявлен со str, поэтому приводим к строке
        self.project_id = str(project_id)
    def run(self):
        try:
            v = self.api.modrinth_versions(self.project_id, self.game_version, self.loader) if self.platform == "modrinth" else self.api.curseforge_files(self.project_id, self.game_version, self.loader)
            self.done.emit(v, self.platform, self.project_id)
        except Exception as e: self.error.emit(str(e))

class _DownloadWorker(QThread):
    progress = pyqtSignal(int, int); done = pyqtSignal(str, str); error = pyqtSignal(str)
    def __init__(self, api, platform, payload, dest_dir):
        super().__init__(); self.api, self.platform, self.payload, self.dest_dir = api, platform, payload, dest_dir
    def run(self):
        try:
            dest = self.api.modrinth_download(self.payload, self.dest_dir, progress_cb=self.progress.emit) if self.platform == "modrinth" else self.api.curseforge_download(self.payload["mod_id"], self.payload["file_id"], self.dest_dir, progress_cb=self.progress.emit)
            self._remember_source(Path(dest))
            self.done.emit(str(dest), self.platform)
        except Exception as e: self.error.emit(str(e))
    def _remember_source(self, dest):
        # Источник отмечает сам поток: он знает свою платформу (в окне её уже могли переключить) и доживёт до конца загрузки
        try:
            game_dir = Path(self.dest_dir).parent
            rel = str(dest.resolve().relative_to(game_dir.resolve())).replace("\\", "/")
            SourceTracker(game_dir).set_source(rel, self.platform)
        except Exception as e: print(f"Ошибка при сохранении источника: {e}")

def _image_from_url(url) -> QImage:
    # QImage можно строить в любом потоке, QPixmap — только в главном, поэтому иконки возят QImage
    if not url: return QImage()
    try:
        r = requests.get(url, timeout=10)
        if r.ok:
            img = QImage(); img.loadFromData(r.content); return img
    except Exception: pass
    return QImage()

class BrowseDialog(QDialog):
    def __init__(self, build, project_type, target_folder, curseforge_key="", parent=None):
        super().__init__(parent)
        self.build, self.project_type, self.target_folder = build, project_type, target_folder
        self.api = PlatformAPI(curseforge_key)
        self.game_dir = Path(build["game_dir"])
        self.game_version = build.get("version", ""); self.loader = build.get("loader", "vanilla")
        self._platform = "modrinth"; self._project_cache = {}
        self._workers = []; self._search_worker = None; self._versions_worker = None; self._download_worker = None; self._progress = None
        self.setWindowTitle(f"Скачать {self._type_label()} — {build.get('name', '')}"); self.resize(900, 640)
        root = QVBoxLayout(self); root.setContentsMargins(16, 16, 16, 16); root.setSpacing(10)
        top = QHBoxLayout()
        self.search_edit = QLineEdit(); self.search_edit.setPlaceholderText("Поиск…"); self.search_edit.returnPressed.connect(self._search); top.addWidget(self.search_edit, 1)
        self.platform_cb = QComboBox(); self.platform_cb.addItems(["Modrinth", "CurseForge"]); self.platform_cb.currentIndexChanged.connect(self._platform_changed); top.addWidget(self.platform_cb)
        search_btn = QPushButton("Найти"); search_btn.setObjectName("PrimaryGreen"); search_btn.clicked.connect(self._search); top.addWidget(search_btn)
        root.addLayout(top)
        self.results = QListWidget(); self.results.setIconSize(QSize(48, 48)); self.results.setSpacing(2); self.results.currentItemChanged.connect(self._on_result_selected); root.addWidget(self.results, 2)
        root.addWidget(QLabel("Доступные версии:"))
        self.versions = QListWidget(); self.versions.setMaximumHeight(180); root.addWidget(self.versions, 1)
        bottom = QHBoxLayout(); bottom.addStretch()
        cancel = QPushButton("Закрыть"); cancel.clicked.connect(self.reject); bottom.addWidget(cancel)
        self.download_btn = QPushButton("Скачать"); self.download_btn.setObjectName("PrimaryGreen"); self.download_btn.setEnabled(False); self.download_btn.clicked.connect(self._download); bottom.addWidget(self.download_btn)
        root.addLayout(bottom)
        self._search()

    def _type_label(self):
        return {"mod": "мод", "resourcepack": "ресурспак", "shader": "шейдер"}.get(self.project_type, "файл")
    def _platform_changed(self):
        self._platform = "modrinth" if self.platform_cb.currentIndex() == 0 else "curseforge"
        self.results.clear(); self.versions.clear(); self.download_btn.setEnabled(False)
        self._versions_worker = None; self._search()
    def _start_worker(self, worker):
        self._workers.append(worker); worker.finished.connect(lambda: self._cleanup_worker(worker)); worker.start()
    def _cleanup_worker(self, worker):
        if worker in self._workers: self._workers.remove(worker)
        if self._search_worker is worker: self._search_worker = None
        if self._versions_worker is worker: self._versions_worker = None
        if self._download_worker is worker: self._download_worker = None
        worker.deleteLater()
    def closeEvent(self, event):
        self._detach_workers()
        if getattr(self, '_progress', None) is not None: self._progress.close(); self._progress = None
        super().closeEvent(event)
    def reject(self):
        self._detach_workers()
        super().reject()
    def _detach_workers(self):
        # Окно закрывается, а потоки ещё работают. Ждать их — значит заморозить интерфейс до конца запроса,
        # поэтому отключаем их от окна и даём спокойно завершиться
        for worker in list(self._workers):
            try:
                worker.done.disconnect(); worker.error.disconnect()
                if hasattr(worker, 'progress'): worker.progress.disconnect()
            except TypeError: pass
            keep_until_finished(worker)
        self._workers.clear(); self._search_worker = None; self._versions_worker = None; self._download_worker = None
    def _search(self):
        prev = self._search_worker
        if prev is not None and prev.isRunning():
            # Запрос ещё летит (сменили платформу, нажали «Найти»): его ответ устарел — отбрасываем и ищем заново
            try: prev.done.disconnect(); prev.error.disconnect()
            except TypeError: pass
            keep_until_finished(prev)
        self.results.clear(); self.versions.clear(); self.download_btn.setEnabled(False); self._project_cache.clear()
        self._versions_worker = None  # список результатов очищен: ответы по старому запросу версий не покажем
        # Пока ответа нет, список пуст и окно выглядит зависшим — показываем состояние прямо в списке
        waiting = QListWidgetItem("Поиск…"); waiting.setFlags(waiting.flags() & ~Qt.ItemIsSelectable)
        self.results.addItem(waiting)
        worker = _SearchWorker(self.api, self._platform, self.search_edit.text().strip(), self.project_type, self.game_version, self.loader if self.project_type == "mod" else None)
        worker.done.connect(self._on_search_done); worker.error.connect(self._on_error); self._search_worker = worker; self._start_worker(worker)
    def _on_search_done(self, hits, platform, icons):
        if self.sender() is not self._search_worker: return  # ответ устаревшего поиска
        self._project_cache.clear()
        self.results.clear()
        for h, img in zip(hits, icons):
            if platform == "modrinth": title, desc, pid = h.get("title", "?"), h.get("description", ""), h.get("project_id")
            else: title, desc, pid = h.get("name", "?"), h.get("summary", ""), h.get("id")
            item = QListWidgetItem(f"{title}\n{desc}"); item.setData(Qt.UserRole, {"id": pid, "platform": platform, "raw": h})
            if not img.isNull(): item.setIcon(QIcon(QPixmap.fromImage(img)))
            self.results.addItem(item); self._project_cache[pid] = h
        if not hits: self.results.addItem("Ничего не найдено")
    def _on_result_selected(self, current, _prev):
        if not current: return
        info = current.data(Qt.UserRole)
        if not info: return
        self.versions.clear(); self.download_btn.setEnabled(False)
        waiting = QListWidgetItem("Загрузка версий…"); waiting.setFlags(waiting.flags() & ~Qt.ItemIsSelectable)
        self.versions.addItem(waiting)
        worker = _VersionsWorker(self.api, info["platform"], info["id"], self.game_version, self.loader if self.project_type == "mod" else None)
        worker.done.connect(self._on_versions_done); worker.error.connect(self._on_error); self._versions_worker = worker; self._start_worker(worker)
    def _on_versions_done(self, versions, platform, project_id):
        # Запрос мог устареть: уже выбран другой мод или начат новый поиск — такой ответ не показываем
        if self.sender() is not self._versions_worker: return
        self.versions.clear()
        if not versions: self.versions.addItem("Нет подходящих версий"); return
        for v in versions:
            if platform == "modrinth":
                label = f"{v.get('name', v.get('version_number', '?'))}  ·  {', '.join(v.get('game_versions', []))}"; payload = v
            else:
                label = f"{v.get('displayName', v.get('fileName', '?'))}  ·  {', '.join(v.get('gameVersions', []))}"; payload = {"mod_id": project_id, "file_id": v.get("id")}
            item = QListWidgetItem(label); item.setData(Qt.UserRole, {"platform": platform, "payload": payload}); self.versions.addItem(item)
        if self.versions.count() > 0: self.versions.setCurrentRow(0); self.download_btn.setEnabled(True)
    def _download(self):
        cur = self.versions.currentItem()
        if not cur: return
        info = cur.data(Qt.UserRole); platform, payload = info["platform"], info["payload"]
        dest_dir = self.game_dir / self.target_folder; dest_dir.mkdir(parents=True, exist_ok=True)
        self._progress = QProgressDialog("Скачивание…", None, 0, 100, self)
        self._progress.setWindowTitle("Скачивание"); self._progress.setWindowModality(Qt.WindowModal); self._progress.setMinimumDuration(0); self._progress.setAutoClose(False); self._progress.setAutoReset(False); self._progress.setValue(0); self._progress.show()
        worker = _DownloadWorker(self.api, platform, payload, dest_dir)
        worker.progress.connect(self._on_download_progress); worker.done.connect(self._on_download_done); worker.error.connect(self._on_download_error); self._download_worker = worker; self._start_worker(worker)
    def _on_download_progress(self, done, total):
        if getattr(self, '_progress', None) is None: return
        if total > 0:
            self._progress.setValue(int(done * 100 / total)); self._progress.setLabelText(f"Скачано {done // 1024} КБ из {total // 1024} КБ")
    def _on_download_done(self, path, platform):
        # QProgressDialog.setValue сам обрабатывает события; модальное окно из этого обработчика
        # разрушает диалог прогресса у него под ногами (access violation) — откладываем на следующий цикл
        QTimer.singleShot(0, lambda: self._show_download_done(path))
    def _show_download_done(self, path):
        if getattr(self, '_download_worker', None) is not None:
            try: self._download_worker.progress.disconnect(self._on_download_progress)
            except TypeError: pass
        if getattr(self, '_progress', None) is not None: self._progress.close(); self._progress = None
        path_obj = Path(path)
        QMessageBox.information(self, "Готово", f"Файл скачан:\n{path_obj.name}\n\nИсточник в таблице будет указан автоматически."); self.accept()
    def _on_download_error(self, err):
        QTimer.singleShot(0, lambda: self._show_download_error(err))
    def _show_download_error(self, err):
        if getattr(self, '_download_worker', None) is not None:
            try: self._download_worker.progress.disconnect(self._on_download_progress)
            except TypeError: pass
        if getattr(self, '_progress', None) is not None: self._progress.close(); self._progress = None
        QMessageBox.critical(self, "Ошибка скачивания", err)
    def _on_error(self, err):
        # Сетевая ошибка показывается в том списке, который ждал ответ, а не модальным окном;
        # ответ уже заменённого запроса (выбрали другой мод, сменили платформу) пользователя не касается
        sender = self.sender()
        if sender is self._search_worker:
            self.results.clear(); self.results.addItem(f"Ошибка: {err}")
        elif sender is self._versions_worker:
            self.versions.clear(); self.versions.addItem(f"Ошибка: {err}")