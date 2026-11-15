import json
from pathlib import Path
from ui.assets_helper import ASSETS_DIR

class I18n:
    _data = {}
    _current_lang = "ru_RU"

    @classmethod
    def load(cls, lang_id="ru_RU"):
        cls._current_lang = lang_id
        lang_file = ASSETS_DIR / "languages" / f"{lang_id}.json"
        if lang_file.exists():
            try:
                with open(lang_file, "r", encoding="utf-8") as f:
                    cls._data = json.load(f).get("strings", {})
            except Exception as e:
                print(f"Ошибка загрузки языка {lang_id}: {e}")
                cls._data = {}
        else:
            print(f"Файл языка {lang_id} не найден!")
            cls._data = {}

    @classmethod
    def tr(cls, key, default=None):
        return cls._data.get(key, default or key)

    @classmethod
    def get_available_languages(cls):
        langs = []
        lang_dir = ASSETS_DIR / "languages"
        if lang_dir.exists():
            for f in lang_dir.glob("*.json"):
                try:
                    with open(f, "r", encoding="utf-8") as file:
                        name = json.load(file).get("language_name", f.stem)
                        langs.append((f.stem, name))
                except:
                    pass
        return sorted(langs)