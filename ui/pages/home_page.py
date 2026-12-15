from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
                             QFrame, QScrollArea, QSizePolicy)
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPixmap, QPainter, QColor, QImage, QLinearGradient
from ui.assets_helper import get_asset
from ui.theme import load_theme
from core.config import Config
from core.i18n import I18n

def _make_background(w, h, theme="dark") -> QPixmap:
    if w <= 0 or h <= 0: w, h = max(w, 1), max(h, 1)
    img = QImage(w, h, QImage.Format_ARGB32)
    p = QPainter(img)
    grad = QLinearGradient(0, 0, 0, h)
    
    if theme == "light":
        grad.setColorAt(0, QColor("#e8f5e9"))
        grad.setColorAt(0.55, QColor("#ffffff"))
        grad.setColorAt(1, QColor("#f0f0f5"))
        p.fillRect(0, 0, w, h, grad)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(46, 158, 107, 50))
    else:
        grad.setColorAt(0, QColor("#0b2a14"))
        grad.setColorAt(0.55, QColor("#0d0d10"))
        grad.setColorAt(1, QColor("#050a06"))
        p.fillRect(0, 0, w, h, grad)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 180, 140))
        
    for x, y, r in [(120, 90, 1), (340, 60, 1), (600, 120, 1),
                    (900, 80, 1), (1100, 150, 1), (200, 180, 1)]:
        p.drawEllipse(x, y, r * 2, r * 2)
    p.end()
    return QPixmap.fromImage(img)

class _Card(QFrame):
    clicked = pyqtSignal(dict)
    def __init__(self, build: dict, parent=None):
        super().__init__(parent)
        self.build = build
        self.setObjectName("Card")
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(78)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFocusPolicy(Qt.NoFocus)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        icon = QLabel("▶")
        icon.setFixedSize(48, 48)
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("background: #4cd964; color: #0a0a0a; border-radius: 10px; font-size: 20px; font-weight: 700;")
        layout.addWidget(icon)
        col = QVBoxLayout()
        name = QLabel(build.get("name", "Сборка"))
        name.setStyleSheet("font-size: 14px; font-weight: 600;")
        col.addWidget(name)
        meta = QLabel(f"{build.get('version', '')} · {build.get('loader', 'vanilla').capitalize()}")
        meta.setStyleSheet("font-size: 11px; opacity: 0.7;")
        col.addWidget(meta)
        layout.addLayout(col, 1)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton: self.clicked.emit(self.build)
        super().mousePressEvent(e)

class HomePage(QWidget):
    build_selected = pyqtSignal(dict)
    play_requested = pyqtSignal()
    stop_requested = pyqtSignal()
    _legacy_bg_cleaned = False

    def __init__(self, config, theme="dark", parent=None):
        super().__init__(parent)
        self.config = config
        self.theme = theme
        self._bg = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        
        self.bg_widget = QWidget()
        self.bg_widget.setObjectName("BgWidget")
        self.bg_widget.setAttribute(Qt.WA_StyledBackground, True)
        outer.addWidget(self.bg_widget, 1)
        
        main_layout = QHBoxLayout(self.bg_widget)
        main_layout.setContentsMargins(30, 30, 30, 30)
        main_layout.setSpacing(30)
        
        left = QVBoxLayout()
        header_row = QHBoxLayout()
        
        small = QLabel(I18n.tr("title_home_mc", "MINECRAFT JAVA EDITION"))
        small.setStyleSheet("font-size: 11px; letter-spacing: 4px; opacity: 0.7;")
        small.setFocusPolicy(Qt.NoFocus)
        small.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        header_row.addWidget(small)
        header_row.addStretch()
        left.addLayout(header_row)
        
        tag = QLabel(I18n.tr("title_tagline", "Твои правила"))
        tag.setObjectName("Tagline")
        tag.setFocusPolicy(Qt.NoFocus)
        tag.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        left.addWidget(tag)
        
        self.skin_preview = QLabel()
        self.skin_preview.setFixedSize(160, 160)
        self.skin_preview.setAlignment(Qt.AlignCenter)
        if self.theme == "light":
            self.skin_preview.setStyleSheet("background: rgba(0,0,0,0.05); border: 1px solid rgba(0,0,0,0.1); border-radius: 16px;")
        else:
            self.skin_preview.setStyleSheet("background: rgba(0,0,0,0.3); border: 1px solid rgba(255,255,255,0.1); border-radius: 16px;")
            
        left.addWidget(self.skin_preview)
        left.addStretch(1)
        main_layout.addLayout(left, 0)

        right = QVBoxLayout()
        
        rec_lbl = QLabel(I18n.tr("title_recommend", "РЕКОМЕНДАЦИИ"))
        rec_lbl.setObjectName("SectionTitle")
        rec_lbl.setFocusPolicy(Qt.NoFocus)
        rec_lbl.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        right.addWidget(rec_lbl)
        
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll_content = QWidget()
        scroll_content.setStyleSheet("background: transparent;")
        self.cards_layout = QVBoxLayout(scroll_content)
        self.cards_layout.setContentsMargins(0, 0, 0, 0)
        self.cards_layout.setSpacing(10)
        self.cards_layout.addStretch(1)
        scroll.setWidget(scroll_content)
        right.addWidget(scroll, 1)
        main_layout.addLayout(right, 1)

        from ui.widgets.action_bar import ActionBar
        self.action_bar = ActionBar()
        self.action_bar.play_clicked.connect(self.play_requested.emit)
        self.action_bar.stop_clicked.connect(self.stop_requested.emit)
        outer.addWidget(self.action_bar)
        self.refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._regenerate_bg()

    def _regenerate_bg(self):
        if self.width() <= 0 or self.height() <= 0: return
        
        theme_data = load_theme(self.theme)
        bg_filename = theme_data.get("background", "")
        
        bg_path = None
        if bg_filename:
            if self.theme == "custom":
                # Ищем кастомный фон в пользовательской папке
                custom_bg = Config().custom_data_dir / bg_filename
                if custom_bg.exists():
                    bg_path = str(custom_bg)
            else:
                bg_path = get_asset("backgrounds", bg_filename)
                
        # Фоллбэк
        if not bg_path:
            bg_path = get_asset("backgrounds", f"home_bg_{self.theme}.png")
            
        if not bg_path:
            bg_path = get_asset("backgrounds", "home_bg.png")
            
        if bg_path:
            original = QPixmap(bg_path)
            if not original.isNull():
                scaled = original.scaled(
                    self.size(), 
                    Qt.IgnoreAspectRatio, 
                    Qt.SmoothTransformation
                )
                tmp = self._bg_cache_file()
                scaled.save(str(tmp))
                self.bg_widget.setStyleSheet(
                    f"QWidget#BgWidget {{ "
                    f"background-image: url('{tmp.as_posix()}'); "
                    f"background-color: #000; "
                    f"}}"
                )
                return
            
        self._bg = _make_background(self.width(), self.height(), self.theme)
        try:
            tmp = self._bg_cache_file()
            self._bg.save(str(tmp))
            self.bg_widget.setStyleSheet(
                f"QWidget#BgWidget {{ "
                f"background-image: url('{tmp.as_posix()}'); "
                f"background-color: rgba(0,0,0,0); "
                f"}}"
            )
        except Exception:
            pass

    def _bg_cache_file(self):
        """Кэш фона — в app_dir/cache. Файлы _bg_cache*.png, которые старые версии оставляли в корне .luckylauncher, убираем."""
        cache_dir = self.config.app_dir / "cache"
        try: cache_dir.mkdir(exist_ok=True)
        except OSError:
            return self.config.app_dir / f"bg_{self.theme}.png"  # каталог создать не вышло — как раньше, рядом
        if not HomePage._legacy_bg_cleaned:   # по одному разу за запуск
            HomePage._legacy_bg_cleaned = True
            for old in self.config.app_dir.glob("_bg_cache*.png"):
                try: old.unlink()
                except OSError: pass
        return cache_dir / f"bg_{self.theme}.png"

    def refresh(self):
        from core.build_manager import BuildManager
        builds = BuildManager(self.config.app_dir).list_builds()
        while self.cards_layout.count():
            item = self.cards_layout.takeAt(0)
            if item.widget(): item.widget().deleteLater()
        for b in builds[:4]:
            c = _Card(b)
            c.clicked.connect(self._on_card)
            self.cards_layout.addWidget(c)
        if not builds:
            empty = QLabel(I18n.tr("msg_empty_builds", "Пока нет сборок. Создайте первую на вкладке «Сборки»."))
            empty.setStyleSheet("font-size: 12px; opacity: 0.7;")
            self.cards_layout.addWidget(empty)
        self.cards_layout.addStretch(1)
        self._load_skin_preview()
        selected = self.config.get("selected_build")
        match = next((b for b in builds if b["name"] == selected), None)
        self.action_bar.set_build(match)

    def _on_card(self, build):
        self.config.set("selected_build", build["name"])
        self.action_bar.set_build(build)
        self.build_selected.emit(build)

    def _load_skin_preview(self):
        from core.skin_manager import SkinManager
        sm = SkinManager(self.config.app_dir)
        skins = sm.list_skins() or []
        if not skins:
            # Других скинов нет — показываем стандартный; не вышел и он — рамка останется пустой
            default = sm.get_default_skin()
            if default: skins = [default]
        if not skins:
            self.skin_preview.clear(); return
        # Показываем активный скин, а не первый попавшийся; если активного нет — первый
        active = self.config.get("active_skin")
        skin = next((s for s in skins if s["name"] == active), skins[0])
        img = QImage(skin["path"])
        if img.isNull():
            self.skin_preview.clear(); return
        scale = max(1, img.width() // 64)
        head = img.copy(8 * scale, 8 * scale, 8 * scale, 8 * scale).scaled(140, 140, Qt.KeepAspectRatio, Qt.FastTransformation)
        self.skin_preview.setPixmap(QPixmap.fromImage(head))