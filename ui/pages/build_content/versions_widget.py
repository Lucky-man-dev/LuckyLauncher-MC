import re
from pathlib import Path
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QLabel, QTableWidget,
                             QTableWidgetItem, QHeaderView, QAbstractItemView)
from PyQt5.QtCore import Qt
from core.i18n import I18n


class VersionsWidget(QWidget):
    def __init__(self, build, config, parent=None):
        super().__init__(parent)
        self.build = build
        self.config = config

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)

        lbl = QLabel(I18n.tr("versions_title", "Версии"))
        lbl.setStyleSheet("font-size: 15px; font-weight: 600;")
        layout.addWidget(lbl)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels([
            I18n.tr("versions_col_name", "Название"),
            I18n.tr("versions_col_version", "Версия"),
        ])
        self.table.verticalHeader().setVisible(False)
        self.table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        layout.addWidget(self.table, 1)

        self._populate()

    def _populate(self):
        rows = []
        mc_ver = self.build.get("version", "?")
        rows.append((I18n.tr("versions_minecraft", "Minecraft"), mc_ver))

        loader = self.build.get("loader", "vanilla")
        loader_ver = self.build.get("loader_version") or self._detect_loader_ver()

        if loader != "vanilla":
            labels = {
                "fabric": I18n.tr("versions_fabric", "Fabric Loader"),
                "forge": I18n.tr("versions_forge", "Forge"),
                "neoforge": I18n.tr("versions_neoforge", "NeoForge"),
                "quilt": I18n.tr("versions_quilt", "Quilt Loader"),
            }
            rows.append((labels.get(loader, loader.capitalize()),
                         loader_ver or I18n.tr("versions_unknown", "неизвестно")))

        self.table.setRowCount(len(rows))
        for i, (name, ver) in enumerate(rows):
            self.table.setItem(i, 0, QTableWidgetItem(name))
            self.table.setItem(i, 1, QTableWidgetItem(str(ver)))

    def _detect_loader_ver(self):
        game_dir = Path(self.build.get("game_dir") or "")
        log = game_dir / "logs" / "latest.log"
        if not log.is_file():
            return ""
        try:
            text = log.read_text(encoding="utf-8", errors="replace")
        except Exception:
            return ""
        loader = self.build.get("loader", "vanilla")
        patterns = {
            "fabric": r"Fabric Loader\s+([\d.]+)",
            "forge": r"Forge mod loading, version ([\d.]+)",
            "neoforge": r"NeoForge version ([\d.]+)",
        }
        if loader in patterns:
            m = re.search(patterns[loader], text)
            if m:
                return m.group(1)
        return ""