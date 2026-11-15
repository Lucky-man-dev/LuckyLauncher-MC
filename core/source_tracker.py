import json
from pathlib import Path

SOURCE_FILENAME = ".luckylauncher_sources.json"

_DIRECT_LABELS = {
    "modrinth": "Modrinth",
    "curseforge": "CurseForge",
    "manual": "Неизвестно",
}
DEFAULT_LABEL = "Неизвестно"


class SourceTracker:
    def __init__(self, game_dir):
        self.game_dir = Path(game_dir)
        self.file = self.game_dir / SOURCE_FILENAME
        self._data = None

    def _load(self):
        if self._data is not None:
            return self._data
        if self.file.is_file():
            try:
                with open(self.file, "r", encoding="utf-8") as f:
                    self._data = json.load(f)
                if not isinstance(self._data, dict):
                    self._data = {}
            except Exception:
                self._data = {}
        else:
            self._data = {}
        return self._data

    def _save(self):
        try:
            self.game_dir.mkdir(parents=True, exist_ok=True)
            with open(self.file, "w", encoding="utf-8") as f:
                json.dump(self._data or {}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def set_source(self, rel_path: str, tag: str):
        self._load()
        self._data[rel_path.replace("\\", "/")] = tag
        self._save()

    def clear_source(self, rel_path: str):
        self._load()
        key = rel_path.replace("\\", "/")
        if key in self._data:
            del self._data[key]
            self._save()

    def get_source(self, rel_path: str) -> str | None:
        data = self._load()
        return data.get(rel_path.replace("\\", "/"))

    def get_source_label(self, rel_path: str) -> str:
        tag = self.get_source(rel_path)
        if not tag:
            return DEFAULT_LABEL
        if tag.startswith("import:"):
            launcher = tag[len("import:"):].strip() or "?"
            return f"Импорт из лаунчера '{launcher}'"
        return _DIRECT_LABELS.get(tag, DEFAULT_LABEL)