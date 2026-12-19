from PyQt5.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QStackedWidget, QMessageBox, QShortcut,
                             QProgressDialog)
from PyQt5.QtGui import QKeySequence
from PyQt5.QtCore import Qt, QThread, pyqtSignal, QEventLoop
from ui.theme import get_stylesheet
from ui.header import Header
from ui.sidebar import Sidebar
from ui.pages.home_page import HomePage
from ui.pages.builds_page import BuildsPage
from ui.pages.java_page import JavaPage
from ui.pages.skin_page import SkinPage
from ui.pages.settings_page import SettingsPage
from ui.pages.about_page import AboutPage
from ui.pages.news_page import NewsPage
from core.build_manager import BuildManager
from core.java_manager import JavaManager
from core.version_manager import VersionManager
from core.auth import get_profile
from core.i18n import I18n
from core.yggdrasil_manager import YggdrasilManager

import sys
import os


class LaunchWorker(QThread):
    progress = pyqtSignal(str, int)
    game_started = pyqtSignal(object)
    game_closed = pyqtSignal(int, str)
    error = pyqtSignal(str)

    def __init__(self, vm, version, loader, loader_version, profile, memory, java_path,
                 game_dir_override=None, jvm_args=None,
                 auth_token="0", user_type="legacy", injector_path=None, api_url=None):
        super().__init__()
        self.vm = vm
        self.version = version
        self.loader = loader
        self.loader_version = loader_version
        self.profile = profile
        self.memory = memory
        self.java_path = java_path
        self.game_dir_override = game_dir_override
        self.jvm_args = jvm_args
        self.auth_token = auth_token
        self.user_type = user_type
        self.injector_path = injector_path
        self.api_url = api_url
        self.process = None

    def run(self):
        try:
            self.progress.emit("Проверка установки...", 0)
            self.vm._cancel_requested = False
            if not self.vm.is_installed(self.version):
                self.vm.install(self.version, progress_cb=self.progress.emit)

            if self.vm._cancel_requested:
                self.error.emit("Загрузка отменена пользователем")
                return

            self.progress.emit("Запуск Java...", 90)
            if self.loader == "fabric" and self.loader_version:
                proc, log_path = self.vm.launch_fabric(
                    self.version, self.loader_version, self.profile["name"],
                    self.profile["uuid"], self.memory, self.java_path,
                    self.progress.emit, self.game_dir_override,
                    custom_jvm_args=self.jvm_args,
                    auth_token=self.auth_token,
                    user_type=self.user_type,
                    authlib_injector=self.injector_path,
                    api_url=self.api_url,
                )
            else:
                proc, log_path = self.vm.launch(
                    self.version, self.profile["name"], self.profile["uuid"],
                    self.memory, self.java_path, self.progress.emit,
                    self.game_dir_override,
                    custom_jvm_args=self.jvm_args,
                    auth_token=self.auth_token,
                    user_type=self.user_type,
                    authlib_injector=self.injector_path,
                    api_url=self.api_url,
                )

            self.process = proc
            self.game_started.emit(proc)
            return_code = proc.wait()
            self.game_closed.emit(return_code, str(log_path))
        except Exception as e:
            import traceback
            traceback.print_exc()
            self.error.emit(str(e))


class LoaderInstallWorker(QThread):
    progress = pyqtSignal(str, int)
    finished_ok = pyqtSignal(str)
    error = pyqtSignal(str)

    def __init__(self, mlm, mc_version, loader_type, loader_version, game_dir_override=None):
        super().__init__()
        self.mlm = mlm
        self.mc_version = mc_version
        self.loader_type = loader_type
        self.loader_version = loader_version
        self.game_dir_override = game_dir_override
        self.installed_id = None

    def run(self):
        try:
            self.installed_id = self.mlm.install_loader(
                self.mc_version,
                self.loader_type,
                self.loader_version,
                progress_cb=self.progress.emit,
                game_dir_override=self.game_dir_override
            )
            self.finished_ok.emit(self.installed_id)
        except Exception as e:
            self.error.emit(str(e))


class MainWindow(QMainWindow):
    def __init__(self, config):
        super().__init__()
        self.config = config
        self.setWindowTitle("LuckyLauncher")
        self.setWindowFlags(Qt.FramelessWindowHint)

        self._setup_native_window()
        self.resize(1280, 800)
        self._center_on_screen()

        theme = config.get("theme", "dark")
        self.setStyleSheet(get_stylesheet(theme))

        self._launch_worker = None
        self._current_proc = None
        self._current_build_name = None

        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.header = Header(theme=theme)

        self.header.set_username(self.config.get("username", "Player"))
        self.header.close_clicked.connect(self.close)
        self.header.minimize_clicked.connect(self.showMinimized)
        self.header.maximize_clicked.connect(self._toggle_max)
        self.header.logout_clicked.connect(self._logout)
        outer.addWidget(self.header)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)

        self.sidebar = Sidebar()
        body.addWidget(self.sidebar)

        self.stack = QStackedWidget()
        body.addWidget(self.stack, 1)
        outer.addLayout(body, 1)

        self.home_page = HomePage(config, theme=theme)

        self.builds_page = BuildsPage(config)
        self.java_page = JavaPage(config)
        self.skin_page = SkinPage(config)
        self.settings_page = SettingsPage(config)
        self.news_page = NewsPage(config)
        self.about_page = AboutPage(config)

        for p in (self.home_page, self.builds_page, self.java_page,
                  self.skin_page, self.news_page, self.settings_page, self.about_page):
            self.stack.addWidget(p)

        self.settings_page.appearance_changed.connect(self._on_appearance_changed)

        self.sidebar.page_changed.connect(self._on_page)
        self.sidebar.about_clicked.connect(self._on_about)
        self.home_page.build_selected.connect(self._on_build_selected)
        self.builds_page.build_selected.connect(self._on_build_selected)
        self.home_page.play_requested.connect(self._play)
        self.home_page.stop_requested.connect(self._stop_launch)

        self.builds_page.launch_requested.connect(self._play)
        self.builds_page.build_double_clicked.connect(self._on_build_double_clicked)
        self.builds_page.stop_requested.connect(self._stop_launch)

        self._on_page(0)

        self.f11_shortcut = QShortcut(QKeySequence(Qt.Key_F11), self)
        self.f11_shortcut.activated.connect(self._toggle_fullscreen)

    def _on_appearance_changed(self):
        self.builds_page.refresh()
        self.home_page.refresh()

    def _toggle_fullscreen(self):
        if self.isFullScreen(): self.showNormal()
        else: self.showFullScreen()

    def _setup_native_window(self):
        if sys.platform == "win32":
            import ctypes
            hwnd = int(self.winId())
            GWL_STYLE = -16
            WS_THICKFRAME = 0x00040000
            WS_MAXIMIZEBOX = 0x00010000
            WS_MINIMIZEBOX = 0x00020000
            WS_CAPTION = 0x00C00000
            WS_SYSMENU = 0x00080000

            style = ctypes.windll.user32.GetWindowLongW(hwnd, GWL_STYLE)
            style = style | WS_THICKFRAME | WS_MAXIMIZEBOX | WS_MINIMIZEBOX | WS_CAPTION | WS_SYSMENU
            ctypes.windll.user32.SetWindowLongW(hwnd, GWL_STYLE, style)

            ctypes.windll.user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                0x0020 | 0x0002 | 0x0001 | 0x0004
            )

    def _center_on_screen(self):
        from PyQt5.QtWidgets import QApplication
        screen_geo = QApplication.primaryScreen().availableGeometry()
        w, h = self.width(), self.height()
        x = screen_geo.x() + (screen_geo.width() - w) // 2
        y = screen_geo.y() + (screen_geo.height() - h) // 2
        self.move(x, y)

    def nativeEvent(self, eventType, message):
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes
            from PyQt5.QtWidgets import QPushButton, QApplication

            msg = wintypes.MSG.from_address(int(message))

            if msg.message == 0x0083:
                if msg.wParam: return True, 0

            if msg.message == 0x0024:
                if self.isFullScreen(): screen = QApplication.primaryScreen().geometry()
                else: screen = QApplication.primaryScreen().availableGeometry()

                class MINMAXINFO(ctypes.Structure):
                    _fields_ = [("ptReserved", wintypes.POINT), ("ptMaxSize", wintypes.POINT), ("ptMaxPosition", wintypes.POINT), ("ptMinTrackSize", wintypes.POINT), ("ptMaxTrackSize", wintypes.POINT)]

                mmi = MINMAXINFO.from_address(msg.lParam)
                mmi.ptMaxPosition.x = screen.x(); mmi.ptMaxPosition.y = screen.y()
                mmi.ptMaxSize.x = screen.width(); mmi.ptMaxSize.y = screen.height()
                mmi.ptMaxTrackSize.x = screen.width(); mmi.ptMaxTrackSize.y = screen.height()
                return True, 0

            if msg.message == 0x0084:
                x = ctypes.c_short(msg.lParam & 0xFFFF).value
                y = ctypes.c_short((msg.lParam >> 16) & 0xFFFF).value
                pt = wintypes.POINT(x, y)
                ctypes.windll.user32.ScreenToClient(int(self.winId()), ctypes.byref(pt))

                if not self.isMaximized() and not self.isFullScreen():
                    border = 8; w, h = self.width(), self.height()
                    left = pt.x < border; right = pt.x > w - border; top = pt.y < border; bottom = pt.y > h - border
                    if top and left: return True, 13
                    if top and right: return True, 14
                    if bottom and left: return True, 16
                    if bottom and right: return True, 17
                    if left: return True, 10
                    if right: return True, 11
                    if top: return True, 12
                    if bottom: return True, 15

                if 0 <= pt.y < self.header.height():
                    child = self.childAt(pt.x, pt.y)
                    widget = child
                    while widget is not None:
                        if isinstance(widget, QPushButton): return False, 0
                        if widget is self: break
                        widget = widget.parentWidget()
                    return True, 2

        return super().nativeEvent(eventType, message)

    def _toggle_max(self):
        if self.isMaximized() or self.isFullScreen(): self.showNormal()
        else: self.showMaximized()

    def _logout(self):
        QMessageBox.information(self, "Выход", "Offline-режим: смена ника — во вкладке «Настройки».")

    def _on_about(self):
        self.stack.setCurrentWidget(self.about_page)
        self.header.set_page_name(I18n.tr("about_title", "О лаунчере"))

    def _on_page(self, idx):
        self.stack.setCurrentIndex(idx)

        page_names = [
            I18n.tr("nav_home", "Главная"),
            I18n.tr("nav_builds", "Сборки"),
            I18n.tr("nav_java", "Java"),
            I18n.tr("nav_skin", "Скин"),
            I18n.tr("nav_news", "Новости"),            
            I18n.tr("nav_settings", "Настройки"),
        ]
        if 0 <= idx < len(page_names):
            self.header.set_page_name(page_names[idx])

        if idx == 0: self.home_page.refresh()
        elif idx == 1: self.builds_page.refresh()
        elif idx == 2: self.java_page.refresh()
        elif idx == 3: self.skin_page._reload()

    def _on_build_selected(self, build):
        self.home_page.refresh()

    def _on_build_double_clicked(self, build):
        # Выбор уже сделан в BuildsPage._on_double_clicked.
        # Переход на главную и запуск — только если включено в настройках.
        if not self.config.get("double_click_launch", True):
            return
        self.sidebar.select(0)
        self._on_page(0)
        self._play(build)

    def _play(self, build=None):
        if self._launch_worker and self._launch_worker.isRunning(): return

        bm = BuildManager(self.config.app_dir)

        if build is None:
            name = self.config.get("selected_build")
            if not name:
                QMessageBox.warning(self, "Сборка не выбрана", "Откройте вкладку «Сборки», чтобы выбрать версию")
                return
            build = bm.get_build(name)
            if not build:
                QMessageBox.warning(self, "Ошибка", "Сборка не найдена")
                return

        jm = JavaManager()
        vm = VersionManager(self.config.game_dir, jm)

        vanilla_version = build["version"]
        loader_type = build.get("loader", "vanilla")
        loader_version = build.get("loader_version", "")

        # --- Yggdrasil: подготовка профиля и токена ---
        auth_token = "0"
        user_type = "legacy"
        injector_path = None
        injector_api_url = None
        profile = get_profile(self.config.get("username", "Player"))

        active_account_key = self.config.get("active_account")
        if active_account_key:
            try:
                ym = YggdrasilManager(self.config)
                session = ym.ensure_valid_session()
                if session:
                    try:
                        injector_path = str(ym.download_injector())
                        auth_token = session["access_token"]
                        user_type = "mojang"
                        injector_api_url = session["injector_url"]
                        profile = {
                            "name": session["profile"]["name"],
                            "uuid": session["profile"]["uuid"],
                            "id": session["profile"]["uuid"].replace("-", ""),
                        }
                    except Exception as e:
                        print(f"authlib-injector недоступен: {e}")
                        QMessageBox.warning(
                            self, "authlib-injector недоступен",
                            f"Не удалось скачать authlib-injector: {e}\n"
                            f"Игра запустится без скина."
                        )
                        injector_path = None
                        injector_api_url = None
                        auth_token = "0"
                        user_type = "legacy"
                else:
                    QMessageBox.warning(
                        self, "Сессия недействительна",
                        "Не удалось проверить сессию аккаунта.\n"
                        "Игра запустится без скина. Войдите заново через «Скин → Аккаунт»."
                    )
            except Exception as e:
                print(f"Yggdrasil: {e}")

        # 1. Проверяем, скачана ли ваниль
        if not vm.is_installed(vanilla_version):
            from ui.launch_dialog import LaunchDialog
            dlg = LaunchDialog(vm, vanilla_version, self)
            if dlg.exec_() != dlg.Accepted:
                return

        # 2. Проверяем загрузчик (единый поиск)
        final_version = vanilla_version
        needs_install = False

        if loader_type != "vanilla":
            from core.mod_loader_manager import ModLoaderManager
            mlm = ModLoaderManager(vm, jm)

            found_id, _ = mlm.find_installed_loader(vanilla_version, loader_type, loader_version)
            if found_id:
                final_version = found_id
            else:
                needs_install = True

            if needs_install:
                from PyQt5.QtWidgets import QProgressDialog
                from PyQt5.QtCore import QEventLoop, Qt

                dlg = QProgressDialog(f"Установка {loader_type.capitalize()}...\nЭто может занять несколько минут.", "Пропустить", 0, 100, self)
                dlg.setWindowTitle("Установка загрузчика")
                dlg.setWindowModality(Qt.WindowModal)
                dlg.setMinimumDuration(0)
                dlg.setValue(0)
                dlg.show()

                # game_dir нужен установщику NeoForge: он кладёт universal.jar в mods сборки
                game_dir = build.get("game_dir") or str(bm.get_build_dir(build["name"]) / "minecraft")
                worker = LoaderInstallWorker(mlm, vanilla_version, loader_type, loader_version,
                                             game_dir_override=game_dir)
                worker.progress.connect(lambda msg, pct: (dlg.setLabelText(msg), dlg.setValue(pct)))

                loop = QEventLoop()
                dlg.canceled.connect(loop.quit)
                worker.finished_ok.connect(lambda id: (loop.quit(), dlg.close()))
                worker.error.connect(lambda err: (loop.quit(), dlg.close(), QMessageBox.critical(self, "Ошибка установки", err)))

                worker.start()
                loop.exec_()

                if dlg.wasCanceled() or not worker.installed_id:
                    worker.wait(5000)
                    return

                worker.wait(5000)
                final_version = worker.installed_id

        # 3. Запускаем игру
        self._launch_game(build, final_version, loader_type, loader_version, profile,
                          auth_token=auth_token, user_type=user_type,
                          injector_path=injector_path, injector_api_url=injector_api_url)

    def _launch_game(self, build, final_version, loader_type, loader_version, profile,
                     auth_token="0", user_type="legacy",
                     injector_path=None, injector_api_url=None):
        self.home_page.action_bar.set_busy(True)
        self._current_build_name = build["name"]

        bm = BuildManager(self.config.app_dir)
        game_dir = build.get("game_dir")
        if not game_dir:
            bdir = bm.get_build_dir(build["name"])
            game_dir = str(bdir / "minecraft")
            (bdir / "minecraft").mkdir(parents=True, exist_ok=True)
            bm.update_build(build["name"], game_dir=game_dir)

        jm = JavaManager()
        vm = VersionManager(self.config.game_dir, jm)

        self._launch_worker = LaunchWorker(
            vm=vm,
            version=final_version,
            loader=loader_type,
            loader_version=loader_version,
            profile=profile,
            memory=int(build.get("memory", self.config.get("memory", 2048))),
            java_path=build.get("java_path") or self.config.get("java_path"),
            game_dir_override=game_dir,
            jvm_args=build.get("jvm_args"),
            auth_token=auth_token,
            user_type=user_type,
            injector_path=injector_path,
            api_url=injector_api_url,
        )

        self._launch_worker.progress.connect(self._on_launch_progress)
        self._launch_worker.game_started.connect(self._on_game_started)
        self._launch_worker.game_closed.connect(self._on_game_closed)
        self._launch_worker.error.connect(self._on_launch_error)
        self._launch_worker.start()

    def _stop_launch(self):
        if self._current_proc and self._current_proc.poll() is None:
            self._current_proc.terminate()
            self.home_page.action_bar.set_progress("Закрытие игры...", 0)
        elif self._launch_worker:
            self._launch_worker.vm.cancel()
            self.home_page.action_bar.set_progress("Отмена загрузки...", 0)

    def _on_launch_progress(self, text, percent):
        self.home_page.action_bar.set_progress(text, percent)

    def _on_game_started(self, proc):
        self._current_proc = proc
        # Время игры отмечаем, когда игра действительно запустилась: отменённая установка не поднимает сборку в списке
        try:
            import time
            BuildManager(self.config.app_dir).update_build(self._current_build_name, last_played=int(time.time()))
        except Exception as e:
            print(f"Не удалось обновить время игры: {e}")
        self.builds_page.refresh()
        self.home_page.action_bar.set_game_running()
        self.builds_page.set_running_build(self._current_build_name)

    def _on_game_closed(self, return_code, log_path):
        self._current_proc = None
        self._current_build_name = None
        self.home_page.action_bar.set_busy(False)
        self.builds_page.set_running_build(None)

        if return_code != 0:
            try:
                with open(log_path, "r", encoding="utf-8", errors="replace") as f:
                    err_text = f.read()
            except Exception:
                err_text = "Не удалось прочитать лог."

            # Создаём кастомное окно с кнопкой "Открыть лог"
            msg = QMessageBox(self)
            msg.setIcon(QMessageBox.Critical)
            msg.setWindowTitle("Игра вылетела с ошибкой")
            msg.setText(f"Minecraft завершился с кодом {return_code}.\n\nПоследние строки лога:\n{err_text[-1500:]}")
            
            btn_open = msg.addButton("Открыть полный лог", QMessageBox.ActionRole)
            msg.addButton("Закрыть", QMessageBox.RejectRole)
            msg.exec_()

            if msg.clickedButton() == btn_open:
                if sys.platform == "win32":
                    try:
                        os.startfile(str(log_path))
                    except Exception:
                        pass

    def _on_launch_error(self, error_msg):
        self._current_proc = None
        self._current_build_name = None
        self.home_page.action_bar.set_busy(False)
        self.builds_page.set_running_build(None)
        if "отменена" in error_msg.lower(): return
        QMessageBox.critical(self, "Ошибка запуска", error_msg)