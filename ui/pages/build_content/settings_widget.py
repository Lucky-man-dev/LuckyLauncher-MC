from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QFormLayout, QLineEdit,
                             QSpinBox, QPushButton, QHBoxLayout, QLabel,
                             QMessageBox, QCheckBox)
from core.i18n import I18n


class SettingsWidget(QWidget):
    def __init__(self, build, config, on_saved=None, parent=None):
        super().__init__(parent)
        self.build = build
        self.config = config
        self.on_saved = on_saved

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        title = QLabel(I18n.tr("build_settings_title", "Настройки сборки"))
        title.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(title)

        form = QFormLayout()
        form.setSpacing(8)

        self.name_edit = QLineEdit(build.get("name", ""))
        form.addRow(I18n.tr("build_settings_name", "Название"), self.name_edit)

        self.cat_edit = QLineEdit(build.get("category", "Мои сборки"))
        form.addRow(I18n.tr("build_settings_category", "Категория"), self.cat_edit)

        self.memory_spin = QSpinBox()
        self.memory_spin.setRange(512, 32768)
        self.memory_spin.setSingleStep(256)
        self.memory_spin.setValue(int(build.get("memory", 2048)))
        self.memory_spin.setSuffix(" MB")
        form.addRow(I18n.tr("build_settings_memory", "Память (Xmx)"), self.memory_spin)

        self.jvm_edit = QLineEdit(build.get("jvm_args", ""))
        self.jvm_edit.setPlaceholderText("-XX:+UseG1GC …")
        form.addRow(I18n.tr("build_settings_jvm", "JVM аргументы"), self.jvm_edit)

        self.java_edit = QLineEdit(build.get("java_path", ""))
        self.java_edit.setPlaceholderText(I18n.tr("build_settings_java_placeholder", "пусто — автоматически"))
        form.addRow(I18n.tr("build_settings_java", "Путь к Java"), self.java_edit)

        self.loader_ver_edit = QLineEdit(build.get("loader_version", ""))
        self.loader_ver_edit.setPlaceholderText("напр. 0.15.11 / 52.0.1")
        form.addRow(I18n.tr("build_settings_loader_ver", "Версия загрузчика"), self.loader_ver_edit)

        self.badge_cb = QCheckBox(I18n.tr("settings_show_badge", "Показывать бейдж загрузчика"))
        self.badge_cb.setChecked(build.get("show_badge", True))
        form.addRow("", self.badge_cb)

        layout.addLayout(form)
        layout.addStretch()

        row = QHBoxLayout()
        row.addStretch()
        save = QPushButton(I18n.tr("btn_save", "Сохранить"))
        save.setObjectName("PrimaryGreen")
        save.clicked.connect(self._save)
        row.addWidget(save)
        layout.addLayout(row)

    def _save(self):
        from core.build_manager import BuildManager
        bm = BuildManager(self.config.app_dir)

        old_name = self.build["name"]
        new_name = self.name_edit.text().strip()
        if not new_name:
            QMessageBox.warning(self, I18n.tr("error", "Ошибка"),
                                I18n.tr("build_settings_name_empty", "Название не может быть пустым"))
            return

        if new_name != old_name:
            try:
                bm.rename_build(old_name, new_name)
            except Exception as e:
                QMessageBox.critical(self, I18n.tr("error", "Ошибка"),
                                     I18n.tr("build_settings_rename_error", "Ошибка переименования: {err}").format(err=e))
                return
            if self.config.get("selected_build") == old_name:
                self.config.set("selected_build", new_name)
            self.build["name"] = new_name

        try:
            bm.update_build(
                new_name,
                category=self.cat_edit.text().strip() or "Мои сборки",
                memory=self.memory_spin.value(),
                jvm_args=self.jvm_edit.text().strip(),
                java_path=self.java_edit.text().strip(),
                loader_version=self.loader_ver_edit.text().strip(),
                show_badge=self.badge_cb.isChecked()
            )
        except Exception as e:
            QMessageBox.critical(self, I18n.tr("error", "Ошибка"),
                                 I18n.tr("build_settings_save_error", "Ошибка сохранения: {err}").format(err=e))
            return

        if self.on_saved:
            self.on_saved()
        QMessageBox.information(self, I18n.tr("build_settings_title", "Настройки сборки"),
                                I18n.tr("msg_saved", "Сохранено"))