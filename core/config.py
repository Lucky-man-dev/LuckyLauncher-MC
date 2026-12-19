import os
import json
from pathlib import Path

class Config:
    def __init__(self):
        if os.name == 'nt':
            appdata = os.getenv('APPDATA')
            if appdata:
                self.app_dir = Path(appdata) / ".luckylauncher"
            else:
                self.app_dir = Path.home() / ".luckylauncher"
        else:
            self.app_dir = Path.home() / ".luckylauncher"
            
        self.app_dir.mkdir(parents=True, exist_ok=True)
        self.config_file = self.app_dir / "config.json"
        
        # Создаем папки для пользовательских данных
        (self.app_dir / "custom_data").mkdir(exist_ok=True)
        (self.app_dir / "build_icons").mkdir(exist_ok=True)
        
        self.data = self._load()

    def _defaults(self):
        return {
            "username": "Player",
            "theme": "dark",
            "language": "ru_RU",
            "selected_build": None,
            "memory": 2048,
            "java_path": None,
            "show_badges": True,
            "client_token": None,
            "accounts": {},
            "active_account": None,
            "active_skin": None,
            "authlib_injector_path": None,
            "double_click_launch": True,
            "collapsed_groups": []
        }

    def _load(self):
        if self.config_file.exists():
            try:
                with open(self.config_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                d = self._defaults()
                d.update(data)
                return d
            except Exception:
                return self._defaults()
        return self._defaults()

    def save(self):
        with open(self.config_file, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value
        self.save()

    @property
    def game_dir(self) -> Path:
        p = self.app_dir / "game"
        p.mkdir(parents=True, exist_ok=True)
        return p
        
    @property
    def custom_data_dir(self) -> Path:
        p = self.app_dir / "custom_data"
        p.mkdir(parents=True, exist_ok=True)
        return p
        
    @property
    def build_icons_dir(self) -> Path:
        p = self.app_dir / "build_icons"
        p.mkdir(parents=True, exist_ok=True)
        return p