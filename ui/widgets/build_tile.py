from pathlib import Path
from PyQt5.QtWidgets import QFrame, QVBoxLayout, QLabel
from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtGui import QPixmap, QPainter, QColor, QImage, QPen, QBrush, QFontMetrics
from ui.assets_helper import get_asset, ASSETS_DIR
from core.config import Config


def _make_block_icon(color1, color2, size=72) -> QPixmap:
    img = QImage(size, size, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    cell = size // 4
    for y in range(4):
        for x in range(4):
            c = color1 if (x + y) % 2 == 0 else color2
            p.fillRect(x * cell, y * cell, cell, cell, QColor(c))
    p.end()
    return QPixmap.fromImage(img)


def _get_cropped_pixmap(pix: QPixmap, w: int, h: int) -> QPixmap:
    if pix.isNull():
        return pix
    scaled = pix.scaled(w, h, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    x = (scaled.width() - w) // 2
    y = (scaled.height() - h) // 2
    return scaled.copy(x, y, w, h)


def _resolve_builtin_icon(filename: str) -> Path | None:
    """Ищет builtin-иконку в build_icons/, затем в loaders/. Возвращает Path или None."""
    for sub in ("build_icons", "loaders"):
        p = ASSETS_DIR / "images" / sub / filename
        if p.exists():
            return p
    return None


def draw_badge_on_pixmap(base_pixmap: QPixmap, loader_name: str) -> QPixmap:
    canvas = QPixmap(72, 84)
    canvas.fill(Qt.transparent)
    painter = QPainter(canvas)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)

    scaled_base = _get_cropped_pixmap(base_pixmap, 72, 72)
    painter.drawPixmap(0, 0, scaled_base)

    loader_img_path = get_asset("loaders", f"{loader_name}.png")
    if not loader_img_path:
        loader_img_path = get_asset("loaders", "vanilla.png")

    if loader_img_path:
        loader_pix = QPixmap(loader_img_path)
        if not loader_pix.isNull():
            bx, by = 48, 60
            badge_size = 24

            painter.setPen(QPen(QColor("#000000"), 1))
            painter.setBrush(QBrush(QColor("#ffffff")))
            painter.drawRoundedRect(bx, by, badge_size, badge_size, 4, 4)

            icon_scaled = loader_pix.scaled(20, 20, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            painter.drawPixmap(bx + 2, by + 2, icon_scaled)

    painter.end()
    return canvas


def get_build_icon_pixmap(build: dict, show_badges_globally=True) -> QPixmap:
    pix = None
    icon_data = build.get("icon", "")

    if icon_data:
        if icon_data.startswith("builtin:"):
            filename = icon_data.split(":", 1)[1]
            path = _resolve_builtin_icon(filename)
            if path:
                pix = QPixmap(str(path))
        elif icon_data.startswith("user:"):
            filename = icon_data.split(":", 1)[1]
            path = Config().build_icons_dir / filename
            if path.exists():
                pix = QPixmap(str(path))
        else:
            path = Path(icon_data)
            if path.is_file():
                pix = QPixmap(str(path))

    if not pix or pix.isNull():
        pix = _make_block_icon("#4cd964", "#2a8a44", 72)

    show_badge = show_badges_globally and build.get("show_badge", True)
    loader_name = build.get("loader", "vanilla").lower()

    # Если выбранная иконка — логотип загрузчика (build_icons/<loader>.png
    # или loaders/<loader>.png через builtin), бейдж не рисуем.
    if show_badge and icon_data:
        if icon_data.startswith("builtin:"):
            filename = icon_data.split(":", 1)[1].lower()
            if filename == f"{loader_name}.png":
                show_badge = False

    if show_badge:
        return draw_badge_on_pixmap(pix, loader_name)
    else:
        canvas = QPixmap(72, 84)
        canvas.fill(Qt.transparent)
        p = QPainter(canvas)
        p.drawPixmap(0, 0, _get_cropped_pixmap(pix, 72, 72))
        p.end()
        return canvas


def _wrap_text(text: str, max_width: int, fm: QFontMetrics) -> str:
    """Вручную разбивает текст на строки с символами \\n, если он не влезает."""
    words = text.split()
    lines = []
    current_line = ""

    for word in words:
        if fm.horizontalAdvance(word) > max_width:
            if current_line:
                lines.append(current_line)
                current_line = ""

            chunk = ""
            for char in word:
                if fm.horizontalAdvance(chunk + char) <= max_width:
                    chunk += char
                else:
                    if chunk:
                        lines.append(chunk)
                    chunk = char
            if chunk:
                current_line = chunk
        else:
            test_line = current_line + (" " if current_line else "") + word
            if fm.horizontalAdvance(test_line) <= max_width:
                current_line = test_line
            else:
                if current_line:
                    lines.append(current_line)
                current_line = word

    if current_line:
        lines.append(current_line)

    return "\n".join(lines)


class BuildTile(QFrame):
    TILE_WIDTH = 90  # ширина плитки: отсюда же считается ширина текста названия

    clicked = pyqtSignal(dict)
    double_clicked = pyqtSignal(dict)
    context_menu_requested = pyqtSignal(dict, object)

    def __init__(self, build: dict, show_badges_globally=True, parent=None):
        super().__init__(parent)
        self.build = build
        self.setObjectName("BuildTile")
        self.setCursor(Qt.PointingHandCursor)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 8)
        layout.setSpacing(6)

        icon_lbl = QLabel()
        icon_lbl.setAlignment(Qt.AlignCenter)
        icon_lbl.setFixedSize(72, 84)

        final_pix = get_build_icon_pixmap(build, show_badges_globally)
        icon_lbl.setPixmap(final_pix)
        layout.addWidget(icon_lbl)

        raw_name = build.get("name", "Сборка")
        name_lbl = QLabel()
        name_lbl.setAlignment(Qt.AlignCenter)
        name_lbl.setWordWrap(True)
        name_lbl.setStyleSheet("font-size: 11px;")

        fm = QFontMetrics(name_lbl.font())
        available_width = self.TILE_WIDTH - 9 - 9 - 4

        processed_name = _wrap_text(raw_name, available_width, fm)
        name_lbl.setText(processed_name)

        lines = processed_name.count('\n') + 1
        base_height = 84 + 9 + 6 + 8
        text_height = lines * fm.lineSpacing()
        extra = (lines - 2) * (fm.lineSpacing() // 2) if lines > 2 else 0

        total_height = base_height + text_height + extra
        self.setFixedSize(self.TILE_WIDTH, total_height)

        layout.addWidget(name_lbl)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.build)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit(self.build)
        super().mouseDoubleClickEvent(event)

    def contextMenuEvent(self, event):
        self.context_menu_requested.emit(self.build, event.globalPos())
        event.accept()