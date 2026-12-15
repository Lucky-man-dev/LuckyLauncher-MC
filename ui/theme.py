import json
from ui.assets_helper import ASSETS_DIR
from core.config import Config

def load_theme(theme_name="dark"):
    c = {
        "name": "Тёмная",
        "bg": "#0d0d10", "panel": "#151519", "hover": "#1e1e24",
        "border": "#2a2a32", "text": "#ffffff", "text_sec": "#9a9aa4",
        "mint": "#7ee8b0", "green": "#4cd964", "card": "#1a1a20",
        "background": ""
    }
    
    # Если тема кастомная, ищем в пользовательской папке
    if theme_name == "custom":
        theme_file = Config().custom_data_dir / "custom_theme.json"
    else:
        theme_file = ASSETS_DIR / "themes" / f"{theme_name}.json"
    
    if theme_file.exists():
        try:
            with open(theme_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict): raise ValueError("файл темы должен содержать JSON-объект")
            # null, пустая строка или не-строка не заменяют цвет по умолчанию — иначе в QSS попадёт «None»
            c.update({k: v for k, v in data.items() if isinstance(v, str) and v.strip()})
        except Exception as e:
            print(f"Ошибка загрузки темы {theme_name}: {e}")
            
    return c

def get_available_themes():
    themes = []
    
    # 1. Стандартные темы из assets/themes/
    themes_dir = ASSETS_DIR / "themes"
    if themes_dir.exists():
        for f in themes_dir.glob("*.json"):
            try:
                with open(f, "r", encoding="utf-8") as file:
                    data = json.load(file)
                    theme_name = data.get("name") or f.stem.capitalize()
                    themes.append((f.stem, theme_name))
            except Exception:
                pass
                
    # 2. Кастомная тема, если она существует
    custom_file = Config().custom_data_dir / "custom_theme.json"
    if custom_file.exists():
        try:
            with open(custom_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                themes.append(("custom", data.get("name") or "Кастомная"))
        except Exception:
            pass
    else:
        # Если файла нет, все равно добавляем пункт, чтобы можно было создать
        themes.append(("custom", "Кастомная"))
        
    return sorted(themes)

def get_stylesheet(theme="dark"):
    c = load_theme(theme)
    
    return f"""
    * {{ font-family: 'Segoe UI', 'Arial', sans-serif; }}
    QWidget {{ background-color: {c['bg']}; color: {c['text']}; font-size: 13px; }}
    QLabel {{ background: transparent; selection-background-color: transparent; }}
    
    QFrame#Header, QFrame#Sidebar {{ background-color: {c['panel']}; }}
    QFrame#Sidebar {{ border-right: 1px solid {c['border']}; }}
    QFrame#Header {{ border-bottom: 1px solid {c['border']}; }}
    
    QLabel#TitleLucky {{ color: {c['text']}; font-size: 16px; font-weight: 600; }}
    QLabel#NavLabel {{ color: {c['text_sec']}; font-size: 11px; letter-spacing: 2px; }}
    QLabel#SectionTitle {{ color: {c['text_sec']}; font-size: 11px; letter-spacing: 1.5px; font-weight: 600; }}
    QLabel#BigTitle {{ color: {c['text']}; font-size: 28px; font-weight: 700; }}
    QLabel#Tagline {{ color: {c['mint']}; font-size: 14px; font-style: italic; }}

    /* --- Стили для вкладки Скины --- */
    QLabel#SkinName {{ color: {c['mint']}; font-size: 15px; font-weight: 600; }}
    QLabel#SkinHint {{ color: {c['text_sec']}; font-size: 11px; }}
    QLabel#AccountStatus {{ color: {c['text']}; font-size: 13px; }}

    QPushButton {{ background-color: {c['hover']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 8px 16px; color: {c['text']}; }}
    QPushButton:hover {{ background-color: {c['panel']}; border-color: {c['text_sec']}; }}
    
    QPushButton#PrimaryGreen {{ background-color: {c['green']}; color: #0a0a0a; border: none; font-weight: 600; font-size: 14px; }}
    QPushButton#PrimaryGreen:hover {{ background-color: {c['mint']}; }}
    QPushButton#PrimaryGreen:disabled {{ background-color: {c['border']}; color: {c['text_sec']}; }}
    
    QPushButton#WindowBtn {{ background-color: transparent; border: none; color: {c['text_sec']}; }}
    QPushButton#WindowBtn:hover {{ background-color: {c['hover']}; color: {c['text']}; }}
    
    QPushButton#SidebarBtn {{ background-color: transparent; border: none; border-radius: 10px; padding: 8px; }}
    QPushButton#SidebarBtn:hover {{ background-color: {c['hover']}; }}
    QPushButton#SidebarBtn[active="true"] {{ background-color: {c['hover']}; }}
    
    QPushButton#ProfileBtn {{ background-color: {c['hover']}; border: 1px solid {c['border']}; border-radius: 20px; padding: 4px 12px 4px 4px; text-align: left; color: {c['text']}; }}
    
    QFrame#ActionBar {{ background-color: {c['panel']}; border: 1px solid {c['border']}; border-radius: 14px; }}
    QFrame#Card, QFrame#BuildTile {{ background-color: {c['card']}; border: 1px solid {c['border']}; border-radius: 12px; }}
    QFrame#Card:hover, QFrame#BuildTile:hover {{ border-color: {c['mint']}; }}
    
    QLineEdit, QComboBox, QSpinBox {{ background-color: {c['hover']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 6px 12px; color: {c['text']}; }}
    QLineEdit:focus {{ border-color: {c['mint']}; }}
    
    QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 10px; background-color: {c['panel']}; }}
    QTabBar::tab {{ background-color: transparent; color: {c['text_sec']}; padding: 8px 16px; border-bottom: 2px solid transparent; }}
    QTabBar::tab:selected {{ color: {c['text']}; border-bottom: 2px solid {c['mint']}; }}
    
    QMenu {{ background-color: {c['panel']}; border: 1px solid {c['border']}; }}
    QMenu::item {{ padding: 6px 24px; color: {c['text']}; }}
    QMenu::item:selected {{ background-color: {c['hover']}; color: {c['mint']}; }}
    
    QDialog {{ background-color: {c['panel']}; }}
    
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 4px 0; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 30px; }}
    QScrollBar::handle:vertical:hover {{ background: {c['text_sec']}; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    """