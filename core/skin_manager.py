"""Менеджер локальных скинов: валидация, безопасность, модель slim/classic."""
import json
import re
import time
from pathlib import Path

from PyQt5.QtGui import QImage, QPainter, QColor
from PyQt5.QtCore import Qt


_RESERVED_WIN = {
    "CON", "PRN", "AUX", "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}
_ILLEGAL_CHARS = re.compile(r'[\\/:*?"<>|\x00-\x1f]')


def _sanitize_name(name):
    if not name:
        raise ValueError("Имя скина не может быть пустым")
    name = name.strip()
    name = _ILLEGAL_CHARS.sub("_", name)
    if name.lower().endswith(".png"):
        name = name[:-4]
    name = name.strip(". ")
    if not name or name in (".", ".."):
        raise ValueError("Недопустимое имя скина")
    if name.upper() in _RESERVED_WIN:
        raise ValueError(f"Имя «{name}» зарезервировано системой")
    return name


def _detect_model(image: QImage) -> str:
    """
    Slim/classic по альфе колонки x=54, y=20..31 в 64×64.

    Стандарт: у slim-скина эта колонка (правая рука, 3px шириной)
    полностью прозрачна. Если есть хоть один непрозрачный пиксель —
    это classic (в т.ч. classic с «косметическим» элементом/декором,
    который залез в зону slim-руки).
    """
    if image.isNull():
        return "classic"
    if image.width() > 64 or image.height() > 64:
        image = image.scaled(64, 64, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if image.width() < 64 or image.height() < 64:
        return "classic"
    if image.format() != QImage.Format_ARGB32:
        image = image.convertToFormat(QImage.Format_ARGB32)
    for y in range(20, 32):
        if image.pixelColor(54, y).alpha() > 0:
            return "classic"
    return "slim"


class SkinManager:
    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir) / "skins"
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self._meta_file = self.base_dir / "meta.json"

    def _load_meta(self):
        if not self._meta_file.exists():
            return {}
        try:
            with open(self._meta_file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _save_meta(self, meta):
        try:
            with open(self._meta_file, "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def list_skins(self):
        meta = self._load_meta()
        out = []
        for p in sorted(self.base_dir.glob("*.png")):
            entry = meta.get(p.stem, {})
            out.append({
                "name": p.stem,
                "path": str(p),
                "model": entry.get("model", "classic"),
            })
        return out

    def import_skin(self, src_path, name=None, model=None):
        src = Path(src_path)
        if not src.exists():
            raise FileNotFoundError(src)
        img = QImage(str(src))
        if img.isNull():
            raise ValueError("Не удалось прочитать PNG. Файл повреждён или не является изображением.")
        if (img.width(), img.height()) not in ((64, 64), (128, 128)):
            raise ValueError(
                f"Неподдерживаемый размер: {img.width()}×{img.height()}. "
                "Загрузите PNG 64×64 или 128×128. "
                "(Legacy 64×32 конвертируйте в редакторе скинов.)"
            )
        if model not in ("classic", "slim"):
            model = _detect_model(img)
        if not name:
            name = src.stem
        name = _sanitize_name(name)
        dst = self.base_dir / f"{name}.png"
        i = 1
        while dst.exists():
            dst = self.base_dir / f"{name}_{i}.png"
            i += 1
        if not img.save(str(dst), "PNG"):
            raise ValueError("Не удалось сохранить PNG в библиотеку скинов")
        meta = self._load_meta()
        meta[dst.stem] = {"model": model, "imported_at": int(time.time())}
        self._save_meta(meta)
        return {"name": dst.stem, "path": str(dst), "model": model}

    def rename_skin(self, old_name, new_name):
        old_name = _sanitize_name(old_name)
        new_name = _sanitize_name(new_name)
        old = self.base_dir / f"{old_name}.png"
        if not old.exists():
            raise FileNotFoundError(old)
        new = self.base_dir / f"{new_name}.png"
        if new.exists():
            raise ValueError("Имя уже используется")
        old.rename(new)
        meta = self._load_meta()
        if old_name in meta:
            meta[new_name] = meta.pop(old_name)
            self._save_meta(meta)
        return {"name": new_name, "path": str(new)}

    def delete_skin(self, name):
        name = _sanitize_name(name)
        if name == "default":
            raise ValueError("Скин по умолчанию нельзя удалить")
        p = self.base_dir / f"{name}.png"
        if p.exists():
            p.unlink()
        meta = self._load_meta()
        if name in meta:
            del meta[name]
            self._save_meta(meta)

    def get_default_skin(self):
        p = self.base_dir / "default.png"
        if p.exists():
            meta = self._load_meta()
            return {"name": "default", "path": str(p), "model": meta.get("default", {}).get("model", "classic")}
        img = QImage(64, 64, QImage.Format_ARGB32)
        img.fill(QColor(0, 0, 0, 0))
        pnt = QPainter(img)
        pnt.fillRect(8, 8, 8, 8, QColor(198, 139, 89))
        pnt.fillRect(8, 8, 8, 2, QColor(60, 40, 20))
        pnt.fillRect(9, 11, 1, 1, QColor(40, 40, 40))
        pnt.fillRect(13, 11, 1, 1, QColor(40, 40, 40))
        pnt.fillRect(9, 12, 6, 1, QColor(120, 70, 50))
        pnt.fillRect(0, 8, 8, 8, QColor(170, 120, 80))
        pnt.fillRect(16, 8, 8, 8, QColor(170, 120, 80))
        pnt.fillRect(24, 8, 8, 8, QColor(170, 120, 80))
        pnt.fillRect(8, 0, 8, 8, QColor(90, 60, 30))
        pnt.fillRect(16, 0, 8, 8, QColor(90, 60, 30))
        pnt.end()
        img.save(str(p), "PNG")
        meta = self._load_meta()
        meta["default"] = {"model": "classic", "imported_at": int(time.time())}
        self._save_meta(meta)
        return {"name": "default", "path": str(p), "model": "classic"}