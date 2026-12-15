from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
                             QPushButton, QScrollArea, QFrame, QDialog, 
                             QLineEdit, QComboBox, QFormLayout, QMessageBox, 
                             QCheckBox, QMenu, QShortcut, QApplication)
from PyQt5.QtCore import Qt, pyqtSignal, QThread, QThreadPool, QRunnable, QObject, QUrl, QTimer
from PyQt5.QtGui import QKeySequence, QDesktopServices
from ui.widgets.build_tile import BuildTile
from ui.widgets.flow_layout import FlowLayout
from ui.dialogs import RenameDialog, IconPickerDialog, GroupPickerDialog, ExportDialog, ConfirmDialog, ImportDialog
from core.i18n import I18n


class _LoaderVersionsWorker(QThread):
    """Фоновый воркер: получает список версий загрузчика для (mc_version, loader)."""
    done = pyqtSignal(str, str, list)  # mc_version, loader_type, versions
    failed = pyqtSignal(str, str, str)  # mc_version, loader_type, error

    def __init__(self, mc_version, loader_type, parent=None):
        super().__init__(parent)
        self.mc_version = mc_version
        self.loader_type = loader_type

    def run(self):
        try:
            from core.mod_loader_manager import ModLoaderManager
            from core.java_manager import JavaManager
            from core.version_manager import VersionManager
            from core.config import Config
            vm = VersionManager(Config().game_dir, JavaManager())
            mlm = ModLoaderManager(vm, JavaManager())
            versions = mlm.get_available_loader_versions(self.mc_version, self.loader_type)
            self.done.emit(self.mc_version, self.loader_type, versions)
        except Exception as e:
            self.failed.emit(self.mc_version, self.loader_type, str(e))


class _NewBuildDialog(QDialog):
    def __init__(self, all_versions, parent=None):
        super().__init__(parent)
        self.setWindowTitle(I18n.tr("builds_create_title", "Новая сборка"))
        self.setFixedSize(420, 480)
        self.all_versions = all_versions
        self.filtered_versions = []
        self._loader_worker = None
        self._req_mc = None
        self._req_loader = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        
        title = QLabel(I18n.tr("builds_create_title", "Создать сборку"))
        title.setStyleSheet("font-size: 16px; font-weight: 600;")
        layout.addWidget(title)
        
        form = QFormLayout()
        form.setSpacing(8)
        
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText(I18n.tr("builds_name", "Моя сборка"))
        form.addRow(I18n.tr("builds_name", "Название"), self.name_edit)
        
        filter_lbl = QLabel(I18n.tr("builds_version_types", "Типы версий:"))
        filter_lbl.setStyleSheet("font-size: 12px; opacity: 0.7; margin-top: 5px;")
        layout.addWidget(filter_lbl)
        
        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(10)
        
        self.cb_release = QCheckBox(I18n.tr("builds_release", "Релизы"))
        self.cb_release.setChecked(True)
        self.cb_snapshot = QCheckBox(I18n.tr("builds_snapshot", "Снапшоты"))
        self.cb_beta = QCheckBox(I18n.tr("builds_beta", "Беты"))
        self.cb_alpha = QCheckBox(I18n.tr("builds_alpha", "Альфы"))
        
        for cb in (self.cb_release, self.cb_snapshot, self.cb_beta, self.cb_alpha):
            cb.stateChanged.connect(self._update_version_list)
            filter_layout.addWidget(cb)
            
        layout.addLayout(filter_layout)
        
        self.version_cb = QComboBox()
        self.version_cb.currentIndexChanged.connect(self._on_mc_version_changed)
        form.addRow(I18n.tr("builds_version", "Версия MC"), self.version_cb)
        
        self.loader_cb = QComboBox()
        self.loader_cb.addItems(["vanilla", "forge", "fabric", "neoforge", "quilt", "liteloader"])
        self.loader_cb.currentTextChanged.connect(self._on_loader_changed)
        form.addRow(I18n.tr("builds_loader", "Загрузчик"), self.loader_cb)
        
        self.loader_ver_cb = QComboBox()
        self.loader_ver_cb.setVisible(False)
        form.addRow("Версия загрузчика", self.loader_ver_cb)
        
        self.cat_cb = QComboBox()
        self.cat_cb.setEditable(True)
        self.cat_cb.addItem("Мои сборки")
        # Позже заполним существующими категориями
        form.addRow(I18n.tr("builds_category", "Категория"), self.cat_cb)
        
        layout.addLayout(form)
        layout.addStretch()
        
        row = QHBoxLayout()
        row.addStretch()
        cancel = QPushButton(I18n.tr("btn_cancel", "Отмена"))
        cancel.clicked.connect(self.reject)
        ok = QPushButton(I18n.tr("btn_create", "Создать"))
        ok.setObjectName("PrimaryGreen")
        ok.clicked.connect(self.accept)
        row.addWidget(cancel)
        row.addWidget(ok)
        layout.addLayout(row)

        # Загружаем существующие категории
        try:
            from core.build_manager import BuildManager
            from core.config import Config
            bm = BuildManager(Config().app_dir)
            for cat in bm.get_categories():
                if cat and cat not in [self.cat_cb.itemText(i) for i in range(self.cat_cb.count())]:
                    self.cat_cb.addItem(cat)
        except Exception:
            pass

        self._update_version_list()

    def _update_version_list(self):
        self.version_cb.blockSignals(True)
        self.version_cb.clear()
        allowed = []
        if self.cb_release.isChecked(): allowed.append("release")
        if self.cb_snapshot.isChecked(): allowed.append("snapshot")
        if self.cb_beta.isChecked(): allowed.append("old_beta")
        if self.cb_alpha.isChecked(): allowed.append("old_alpha")
        
        self.filtered_versions = [v for v in self.all_versions if v["type"] in allowed]
        self.filtered_versions.sort(key=lambda x: x.get("releaseTime", ""), reverse=True)
        
        for v in self.filtered_versions: 
            self.version_cb.addItem(f"{v['id']} ({v['type']})", v["id"])
        self.version_cb.blockSignals(False)
        
        self._on_mc_version_changed()

    def _on_mc_version_changed(self):
        self._on_loader_changed(self.loader_cb.currentText())

    def _on_loader_changed(self, text):
        if text == "vanilla":
            self.loader_ver_cb.setVisible(False)
            self.loader_ver_cb.clear()
            self._req_mc = None
            self._req_loader = None
            return

        self.loader_ver_cb.setVisible(True)
        self.loader_ver_cb.clear()
        self.loader_ver_cb.addItem("Загрузка...")
        self.loader_ver_cb.setEnabled(False)

        mc_version = self.version_cb.currentData()
        if not mc_version:
            self.loader_ver_cb.clear()
            self.loader_ver_cb.addItem("Версии не найдены")
            self.loader_ver_cb.setEnabled(True)
            return

        self._req_mc = mc_version
        self._req_loader = text

        # Останавливаем предыдущий воркер (если ещё жив)
        if self._loader_worker is not None and self._loader_worker.isRunning():
            try:
                self._loader_worker.done.disconnect()
                self._loader_worker.failed.disconnect()
            except TypeError:
                pass

        self._loader_worker = _LoaderVersionsWorker(mc_version, text, self)
        self._loader_worker.done.connect(self._on_loader_versions)
        self._loader_worker.failed.connect(self._on_loader_versions_failed)
        self._loader_worker.start()

    def _on_loader_versions(self, mc_version, loader_type, versions):
        # Отбрасываем устаревший ответ (гонка)
        if mc_version != self._req_mc or loader_type != self._req_loader:
            return
        self.loader_ver_cb.clear()
        self.loader_ver_cb.setEnabled(True)
        if versions:
            self.loader_ver_cb.addItems(versions)
        else:
            self.loader_ver_cb.addItem("Версии не найдены")

    def _on_loader_versions_failed(self, mc_version, loader_type, error):
        if mc_version != self._req_mc or loader_type != self._req_loader:
            return
        print(f"Ошибка загрузки версий {loader_type} для {mc_version}: {error}")
        self.loader_ver_cb.clear()
        self.loader_ver_cb.setEnabled(True)
        self.loader_ver_cb.addItem("Версии не найдены")

    def closeEvent(self, event):
        if self._loader_worker is not None and self._loader_worker.isRunning():
            try:
                self._loader_worker.done.disconnect()
                self._loader_worker.failed.disconnect()
            except TypeError:
                pass
            self._loader_worker.wait(3000)
        super().closeEvent(event)

    def values(self):
        loader_ver = ""
        if self.loader_cb.currentText() != "vanilla" and self.loader_ver_cb.count() > 0:
            val = self.loader_ver_cb.currentText()
            if val != "Версии не найдены":
                loader_ver = val

        return {
            "name": self.name_edit.text().strip() or "New Build",
            "version": self.version_cb.currentData() or "",
            "loader": self.loader_cb.currentText(),
            "loader_version": loader_ver,
            "category": self.cat_cb.currentText().strip() or "Мои сборки"
        }


class _CategorySection(QFrame):
    build_selected = pyqtSignal(dict)
    context_menu_requested = pyqtSignal(dict, object)
    
    def __init__(self, title, builds, show_badges, config, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.title = title
        self.builds = builds
        self.show_badges = show_badges
        self.config = config

        # Загружаем состояние свёрнутости из конфига
        collapsed = self.config.get("collapsed_groups", [])
        self._expanded = title not in collapsed

        outer = QVBoxLayout(self)
        outer.setContentsMargins(14, 10, 14, 12)
        outer.setSpacing(8)
        
        head = QHBoxLayout()
        self.arrow = QPushButton("▾" if self._expanded else "▸")
        self.arrow.setFixedSize(24, 24)
        self.arrow.setStyleSheet("background: transparent; border: none; color: #9a9aa4;")
        self.arrow.clicked.connect(self._toggle)
        head.addWidget(self.arrow)
        
        lbl = QLabel(title)
        lbl.setStyleSheet("font-size: 14px; font-weight: 600;")
        head.addWidget(lbl)
        head.addStretch()
        outer.addLayout(head)
        
        self.grid_wrap = QWidget()
        self.grid_layout = FlowLayout(self.grid_wrap, margin=0, h_spacing=10, v_spacing=10)
        outer.addWidget(self.grid_wrap)
        
        self._populate()
        self.grid_wrap.setVisible(self._expanded)  # Применяем сохранённое состояние

    def _populate(self):
        for b in self.builds:
            tile = BuildTile(b, show_badges_globally=self.show_badges)
            tile.clicked.connect(self.build_selected.emit)
            tile.context_menu_requested.connect(self.context_menu_requested.emit)
            self.grid_layout.addWidget(tile)
            
        if not self.builds:
            empty = QLabel(I18n.tr("builds_empty_cat", "Пусто"))
            empty.setStyleSheet("opacity: 0.6; font-size: 12px;")
            self.grid_layout.addWidget(empty)
            
    def _toggle(self):
        self._expanded = not self._expanded
        self.grid_wrap.setVisible(self._expanded)
        self.arrow.setText("▾" if self._expanded else "▸")

        # Сохраняем состояние в конфиг
        collapsed = set(self.config.get("collapsed_groups", []))
        if self._expanded:
            collapsed.discard(self.title)
        else:
            collapsed.add(self.title)
        self.config.set("collapsed_groups", list(collapsed))


class _ExportSignals(QObject):
    finished = pyqtSignal(bool, str)
    progress = pyqtSignal(str)


class _ExportWorker(QRunnable):
    def __init__(self, bm, name, fmt, path):
        super().__init__()
        self.bm, self.name, self.fmt, self.path = bm, name, fmt, path
        self.signals = _ExportSignals()
        
    def run(self):
        try:
            from core.export_manager import ExportManager
            ExportManager(self.bm).export(self.name, self.fmt, self.path, progress_cb=self.signals.progress.emit)
            self.signals.finished.emit(True, "")
        except Exception as e:
            self.signals.finished.emit(False, str(e))


class BuildsPage(QWidget):
    build_selected = pyqtSignal(dict)
    launch_requested = pyqtSignal(dict)
    stop_requested = pyqtSignal()
    
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config, self._versions, self._running_build = config, None, None
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(14)
        
        head = QHBoxLayout()
        title = QLabel(I18n.tr("builds_title", "Сборки"))
        title.setObjectName("BigTitle")
        head.addWidget(title)
        head.addStretch()
        
        import_btn = QPushButton(I18n.tr("builds_import", "Импортировать сборку"))
        import_btn.setFixedHeight(36)
        import_btn.clicked.connect(self._import_build)
        head.addWidget(import_btn)
        
        new_btn = QPushButton(I18n.tr("builds_new", "+ Новая сборка"))
        new_btn.setObjectName("PrimaryGreen")
        new_btn.setFixedHeight(36)
        new_btn.clicked.connect(self._new_build)
        head.addWidget(new_btn)
        layout.addLayout(head)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self.content_layout = QVBoxLayout(content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(10)
        self.content_layout.addStretch(1)
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        
        QShortcut(QKeySequence("Ctrl+V"), self, activated=self._paste_build)
        QShortcut(QKeySequence("Ctrl+C"), self, activated=self._copy_selected)
        self.refresh()

    def set_running_build(self, name):
        self._running_build = name

    def refresh(self):
        from core.build_manager import BuildManager
        builds = BuildManager(self.config.app_dir).list_builds()
        show_badges = self.config.get("show_badges", True)
        
        while self.content_layout.count():
            item = self.content_layout.takeAt(0)
            w = item.widget()
            if w: w.deleteLater()
            
        by_cat = {}
        for b in builds:
            by_cat.setdefault(b.get("category", "Мои сборки"), []).append(b)
            
        for cat in sorted(by_cat):
            by_cat[cat].sort(key=lambda x: x.get("last_played", 0), reverse=True)
            
            sec = _CategorySection(cat, by_cat[cat], show_badges=show_badges, config=self.config)
            sec.build_selected.connect(self._select)
            sec.context_menu_requested.connect(self._show_context_menu)
            self.content_layout.addWidget(sec)
            
        if not builds:
            empty = QLabel(I18n.tr("builds_no_builds", "Сборок пока нет. Нажмите «+ Новая сборка»."))
            empty.setStyleSheet("opacity: 0.6; padding: 20px;")
            self.content_layout.addWidget(empty)
            
        self.content_layout.addStretch(1)

    def _select(self, build):
        self.config.set("selected_build", build["name"])
        self.build_selected.emit(build)

    def _show_context_menu(self, build, global_pos):
        menu = QMenu(self)
        is_running = (self._running_build == build["name"])
        
        if is_running: 
            menu.addAction(I18n.tr("ctx_stop", "■ Остановить"), lambda: self.stop_requested.emit())
        else: 
            menu.addAction(I18n.tr("ctx_launch", "▶ Запустить"), lambda: self.launch_requested.emit(build))
            
        menu.addSeparator()
        menu.addAction(I18n.tr("ctx_rename", "Переименовать"), lambda: self._rename_build(build))
        menu.addAction(I18n.tr("ctx_icon", "Выбрать иконку"), lambda: self._pick_icon(build))
        menu.addAction(I18n.tr("ctx_group", "Выбрать группу"), lambda: self._pick_group(build))
        menu.addSeparator()
        menu.addAction(I18n.tr("ctx_folder", "Открыть папку"), lambda: self._open_folder(build))
        menu.addAction(I18n.tr("ctx_copy", "Скопировать"), lambda: self._copy_build(build))
        menu.addAction(I18n.tr("ctx_export", "Экспорт…"), lambda: self._export_build(build))
        menu.addSeparator()
        menu.addAction(I18n.tr("ctx_contents", "Содержимое"), lambda: self._open_contents(build))
        menu.addSeparator()
        menu.addAction(I18n.tr("ctx_delete", "Удалить"), lambda: self._delete_build(build))
        menu.exec_(global_pos)

    def _bm(self):
        from core.build_manager import BuildManager
        return BuildManager(self.config.app_dir)

    def _rename_build(self, build):
        if self._running_build == build["name"]:
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"), "Нельзя переименовать запущенную сборку")
            return
        bm = self._bm()
        names = [b["name"] for b in bm.list_builds()]
        dlg = RenameDialog(build["name"], names, self)
        if dlg.exec_() != QDialog.Accepted: return
        try: bm.rename_build(build["name"], dlg.value())
        except Exception as e: 
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        if self.config.get("selected_build") == build["name"]: 
            self.config.set("selected_build", dlg.value())
        self.refresh()

    def _pick_icon(self, build):
        dlg = IconPickerDialog(build.get("icon") or None, self)
        if dlg.exec_() != QDialog.Accepted: return
        
        icon_value = dlg.value()
        if icon_value:
            self._bm().set_icon(build["name"], icon_value)
        else:
            self._bm().set_icon(build["name"], None)
            
        self.refresh()

    def _pick_group(self, build):
        bm = self._bm()
        dlg = GroupPickerDialog(build.get("category", "Мои сборки"), bm.get_categories(), self)
        if dlg.exec_() != QDialog.Accepted: return
        try: bm.set_group(build["name"], dlg.value())
        except Exception as e: 
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self.refresh()

    def _open_folder(self, build):
        bdir = self._bm().get_build_dir(build["name"])
        if not bdir.exists(): 
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"), "Папка сборки не найдена")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(bdir)))

    def _copy_build(self, build):
        from core.clipboard_manager import InstanceClipboard
        InstanceClipboard.copy(build["name"])
        self.window().setWindowTitle(f"LuckyLauncher — {build['name']}")
        QTimer.singleShot(2000, lambda: self.window().setWindowTitle("LuckyLauncher"))

    def _copy_selected(self):
        name = self.config.get("selected_build")
        if not name: return
        from core.build_manager import BuildManager
        b = BuildManager(self.config.app_dir).get_build(name)
        if b: self._copy_build(b)

    def _paste_build(self):
        from core.clipboard_manager import InstanceClipboard
        src_name = InstanceClipboard.take()
        if not src_name: return
        bm = self._bm()
        if not bm.get_build(src_name): 
            InstanceClipboard.clear()
            return
        try: bm.copy_build(src_name)
        except Exception as e: 
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
            return
        self.refresh()

    def _export_build(self, build):
        dlg = ExportDialog(build["name"], self)
        if dlg.exec_() != QDialog.Accepted: return
        result = dlg.value()
        if not result: return
        fmt, path = result
        QApplication.setOverrideCursor(Qt.WaitCursor)
        worker = _ExportWorker(self._bm(), build["name"], fmt, path)
        worker.signals.finished.connect(self._on_export_finished)
        QThreadPool.globalInstance().start(worker)

    def _on_export_finished(self, ok, err):
        QApplication.restoreOverrideCursor()
        if ok: QMessageBox.information(self, I18n.tr("success", "Успех"), "Сборка успешно экспортирована!")
        else: QMessageBox.critical(self, I18n.tr("error", "Ошибка"), err)

    def _open_contents(self, build):
        from ui.windows.build_contents_window import BuildContentsWindow
        win = BuildContentsWindow(self.config, build, parent=self, on_changed=self.refresh)
        win.setAttribute(Qt.WA_DeleteOnClose)
        win.show()

    def _delete_build(self, build):
        if self._running_build == build["name"]:
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"), "Нельзя удалить запущенную сборку")
            return
        dlg = ConfirmDialog(I18n.tr("ctx_delete", "Удалить"), f"Удалить сборку «{build['name']}»?", danger=True, parent=self)
        if dlg.exec_() != QDialog.Accepted: return
        self._bm().delete_build(build["name"])
        if self.config.get("selected_build") == build["name"]: 
            self.config.set("selected_build", None)
        self.refresh()

    def _import_build(self):
        dlg = ImportDialog(self.config, self)
        if dlg.exec_() != QDialog.Accepted: return
        data = dlg.imported_build()
        if data: 
            self.config.set("selected_build", data["name"])
            self.build_selected.emit(data)
        self.refresh()

    def _new_build(self):
        if not self._versions:
            try:
                from core.version_manager import VersionManager
                from core.java_manager import JavaManager
                self._versions = VersionManager(self.config.game_dir, JavaManager()).list_versions(release_only=False)
            except Exception as e: 
                QMessageBox.critical(self, I18n.tr("error", "Ошибка"), f"Не удалось получить список версий: {e}")
                return
                
        dlg = _NewBuildDialog(self._versions, self)
        if dlg.exec_() == QDialog.Accepted:
            vals = dlg.values()
            if not vals["version"]: 
                QMessageBox.warning(self, I18n.tr("error", "Ошибка"), "Выберите версию из списка!")
                return
            try: 
                self._bm().create_build(**vals)
            except Exception as e: 
                QMessageBox.critical(self, I18n.tr("error", "Ошибка"), str(e))
                return
            
            self.refresh()
            
            if vals.get("loader") == "liteloader":
                QMessageBox.warning(
                    self, 
                    I18n.tr("warning", "Внимание"), 
                    I18n.tr("msg_liteloader_warning", "Сборка создана.\n\n⚠️ Внимание: LiteLoader — устаревший загрузчик. Его официальные сервера давно не работают, поэтому игра может не запуститься.")
                )
            else:
                QMessageBox.information(
                    self, 
                    I18n.tr("success", "Успех"), 
                    I18n.tr("msg_build_created_download_later", "Сборка создана.\nСкачивание начнётся при первом запуске.")
                )