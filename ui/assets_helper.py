import os
from pathlib import Path
from PyQt5.QtGui import QPixmap, QPainter, QColor
from PyQt5.QtCore import Qt

ROOT_DIR = Path(__file__).parent.parent
ASSETS_DIR = ROOT_DIR / "assets"

def get_asset(*path_parts):
    """Ищет файлы внутри assets/images/"""
    path = ASSETS_DIR.joinpath("images", *path_parts)
    if path.exists():
        return str(path).replace("\\", "/")
    
    # --- ОТЛАДКА ---
    print(f"[ПРЕДУПРЕЖДЕНИЕ] Файл не найден: {path}")
    # ----------------
    return None

def get_colored_icon(icon_path, color_hex="#ffffff"):
    """Перекрашивает непрозрачные пиксели иконки в указанный цвет."""
    if not icon_path or not os.path.exists(icon_path):
        return None
        
    pixmap = QPixmap(icon_path)
    if pixmap.isNull(): 
        return None
    
    colored_pixmap = QPixmap(pixmap.size())
    colored_pixmap.fill(Qt.transparent)
    
    painter = QPainter(colored_pixmap)
    painter.drawPixmap(0, 0, pixmap)
    painter.setCompositionMode(QPainter.CompositionMode_SourceIn)
    painter.fillRect(colored_pixmap.rect(), QColor(color_hex))
    painter.end()
    
    return colored_pixmap