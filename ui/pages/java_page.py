from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QPushButton, QScrollArea, QMessageBox,
                             QFileDialog, QProgressDialog, QSizePolicy)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from core.i18n import I18n


class _StatusRow(QFrame):
    def __init__(self, info, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.setFixedHeight(52)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 8, 14, 8)
        
        name = QLabel(f"Java {info['version']}")
        name.setStyleSheet("font-size: 13px; font-weight: 600;")
        layout.addWidget(name)
        
        path = QLabel(info["path"])
        path.setStyleSheet("font-size: 11px; opacity: 0.7;")
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(path, 1)
        
        major = info.get("major", 0)
        if major >= 17: mc = "1.18+"
        elif major >= 8: mc = "1.8 – 1.17"
        else: mc = I18n.tr("java_mc_ver", "старые")
        
        mc_lbl = QLabel(mc)
        mc_lbl.setStyleSheet("color: #2e9e6b; font-size: 11px; font-weight: 600;")
        layout.addWidget(mc_lbl)


class _InstallCard(QFrame):
    def __init__(self, title, subtitle, major, callback, parent=None):
        super().__init__(parent)
        self.major = major
        self.callback = callback
        self.setObjectName("Card")
        
        self.setFixedSize(220, 140) 
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 14)
        layout.setSpacing(6)
        
        t = QLabel(title)
        t.setStyleSheet("font-size: 14px; font-weight: 600;")
        layout.addWidget(t)
        
        s = QLabel(subtitle)
        s.setStyleSheet("font-size: 11px; opacity: 0.7;")
        s.setWordWrap(True)
        layout.addWidget(s)
        
        # Пружина прижимает кнопку вниз
        layout.addStretch()
        
        btn = QPushButton(I18n.tr("java_download", "Установить"))
        btn.setObjectName("PrimaryGreen")
        btn.setFixedSize(192, 36)
        
        btn.setStyleSheet("""
            QPushButton {
                background-color: #2e9e6b; 
                color: white; 
                border-radius: 6px;
                font-size: 13px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #38b87d;
            }
            QPushButton:pressed {
                background-color: #237a52;
            }
        """)
        
        btn.clicked.connect(lambda: self.callback(self.major))
        layout.addWidget(btn)
        
        layout.addSpacing(1)

class JavaPage(QWidget):
    def __init__(self, config, parent=None):
        super().__init__(parent)
        self.config = config
        self._java_worker = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(24, 20, 24, 20)
        outer.setSpacing(14)
        
        title = QLabel(I18n.tr("java_title", "Java"))
        title.setObjectName("BigTitle")
        outer.addWidget(title)
        
        # --- ОБЩИЙ СКРОЛЛ СТРАНИЦЫ (для маленьких экранов) ---
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        lay = QVBoxLayout(content)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(10)
        
        sec1 = QLabel(I18n.tr("java_found", "НАЙДЕННЫЕ НА КОМПЬЮТЕРЕ"))
        sec1.setObjectName("SectionTitle")
        lay.addWidget(sec1)
        
        # --- БЛОК С НАЙДЕННЫМИ JAVA ---
        self.status_box = QFrame()
        self.status_box.setObjectName("Card")
        box_layout = QVBoxLayout(self.status_box)
        box_layout.setContentsMargins(14, 14, 14, 14)
        box_layout.setSpacing(0)
        
        # Внутренний скролл для списка Java
        self.status_scroll = QScrollArea()
        self.status_scroll.setWidgetResizable(True)
        self.status_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.status_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.status_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        
        self.status_content = QWidget()
        self.status_content.setStyleSheet("background: transparent;")
        self.status_layout = QVBoxLayout(self.status_content)
        self.status_layout.setContentsMargins(0, 0, 0, 0)
        self.status_layout.setSpacing(6)
        
        self.status_scroll.setWidget(self.status_content)
        box_layout.addWidget(self.status_scroll)
        
        lay.addWidget(self.status_box)
        
        manual = QHBoxLayout()
        manual.addStretch()
        self.pick_btn = QPushButton(I18n.tr("java_manual", "Указать путь к java вручную…"))
        self.pick_btn.clicked.connect(self._pick_java)
        manual.addWidget(self.pick_btn)
        lay.addLayout(manual)
        
        lay.addSpacing(8)
        sec2 = QLabel(I18n.tr("java_install_title", "УСТАНОВИТЬ JAVA"))
        sec2.setObjectName("SectionTitle")
        lay.addWidget(sec2)
        
        cards = QHBoxLayout()
        cards.setSpacing(10)
        cards.addWidget(_InstallCard("Java 8 (Temurin)", "pre-Classic — 1.16.5", 8, self._install_java))
        cards.addWidget(_InstallCard("Java 16 (Temurin)", "Minecraft 1.17 — 1.17.1", 16, self._install_java))
        cards.addWidget(_InstallCard("Java 17 (Temurin)", "Minecraft 1.18 — 1.20.4", 17, self._install_java))
        cards.addWidget(_InstallCard("Java 21 (Temurin)", "Minecraft 1.20.5 — 1.21.11", 21, self._install_java))
        cards.addWidget(_InstallCard("Java 25 (Temurin)", "Minecraft 26.1 и новее", 25, self._install_java))
        cards.addStretch(1)
        lay.addLayout(cards)
        
        lay.addStretch(1)
        scroll.setWidget(content)
        outer.addWidget(scroll, 1)
        self.refresh()

    def refresh(self):
        # Очищаем список
        while self.status_layout.count():
            item = self.status_layout.takeAt(0)
            w = item.widget()
            if w: w.deleteLater()

        from core.java_manager import JavaManager
        jm = JavaManager()
        jm.refresh()
        insts = jm.find_java_installations()
        
        if not insts:
            icon = QLabel("☕")
            icon.setAlignment(Qt.AlignCenter)
            icon.setStyleSheet("font-size: 48px;")
            self.status_layout.addWidget(icon)
            
            msg = QLabel(I18n.tr("java_not_found", "Java на этом компьютере не найдена.\nУстановите её ниже."))
            msg.setAlignment(Qt.AlignCenter)
            msg.setStyleSheet("opacity: 0.7; padding: 10px;")
            self.status_layout.addWidget(msg)
            
            self.status_scroll.setFixedHeight(160)
        else:
            for info in insts:
                self.status_layout.addWidget(_StatusRow(info))
                
            # --- ДИНАМИЧЕСКИЙ РАСЧЕТ ВЫСОТЫ ---
            count = len(insts)
            content_height = count * 52 + max(0, count - 1) * 6
            self.status_scroll.setFixedHeight(min(300, content_height))

    def _install_java(self, major):
        class Worker(QThread):
            progress = pyqtSignal(str, int)
            finished = pyqtSignal(bool, str)

            def __init__(self, major):
                super().__init__()
                self.major = major

            def run(self):
                try:
                    from core.java_installer import install_java
                    path = install_java(self.major, lambda msg, pct: self.progress.emit(msg, pct))
                    self.finished.emit(True, path)
                except Exception as e:
                    self.finished.emit(False, str(e))

        dlg = QProgressDialog(f"Установка Java {major}...", "Отмена", 0, 100, self)
        dlg.setWindowTitle("Java")
        dlg.setWindowModality(Qt.WindowModal)
        dlg.setMinimumDuration(0)
        dlg.setValue(0)

        worker = Worker(major)
        self._java_worker = worker
        worker.progress.connect(lambda msg, pct: (dlg.setLabelText(msg), dlg.setValue(pct)))

        def on_finished(ok, msg):
            dlg.close()
            if ok:
                QMessageBox.information(self, I18n.tr("success", "Успех"), f"Java {major} установлена (или её ближайший доступный аналог).")
                self.refresh()
            else:
                QMessageBox.warning(self, I18n.tr("error", "Ошибка"), f"Не удалось установить Java {major}:\n{msg}")

        worker.finished.connect(on_finished)
        worker.start()
        dlg.exec_()
        worker.wait()

    def _pick_java(self):
        path, _ = QFileDialog.getOpenFileName(self, I18n.tr("java_choose_title", "Выберите java"), "", "Executable (*.exe java *)")
        if path:
            self.config.set("java_path", path)
            from core.java_manager import JavaManager
            info = JavaManager()._probe(path)
            if info:
                QMessageBox.information(self, I18n.tr("success", "Успех"), I18n.tr("java_success", "Java {} выбрана.").format(info['version']))
            else:
                QMessageBox.warning(self, I18n.tr("error", "Ошибка"), I18n.tr("java_error", "Не удалось запустить этот файл как java"))