import json
import hashlib
import shutil
from pathlib import Path

from core.instance_cfg import write_instance_cfg


class BuildManager:
    def __init__(self, base_dir: Path):
        self.base_dir = Path(base_dir)
        self.builds_dir = self.base_dir / "builds"
        self.builds_dir.mkdir(parents=True, exist_ok=True)

        # Генерируем instance.cfg для уже существующих сборок
        for d in self.builds_dir.iterdir():
            if d.is_dir():
                cfg = d / "config.json"
                if cfg.exists():
                    try:
                        with open(cfg, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        write_instance_cfg(d, data)
                    except Exception:
                        pass

    def list_builds(self):
        result = []
        for d in sorted(self.builds_dir.iterdir()):
            cfg = d / "config.json"
            if d.is_dir() and cfg.exists():
                try:
                    with open(cfg, "r", encoding="utf-8") as f:
                        result.append(json.load(f))
                except Exception:
                    pass
        return result

    def get_build(self, name):
        for b in self.list_builds():
            if b.get("name") == name:
                return b
        return None

    def get_build_dir(self, name) -> Path:
        return self._dir_of(name)

    def _name_in(self, bdir):
        try:
            with open(bdir / "config.json", "r", encoding="utf-8") as f:
                return json.load(f).get("name")
        except Exception:
            return None

    def _dir_of(self, name):
        """Каталог сборки с этим именем; пока такой сборки нет — путь, куда она будет записана."""
        bdir = self.builds_dir / self._safe_name(name)
        if self._name_in(bdir) == name:
            return bdir
        found = next((d for d in self.builds_dir.iterdir() if self._name_in(d) == name), None)
        return found or self._new_dir(name)

    def _new_dir(self, name):
        """Куда записать сборку с этим именем. Разные имена могут очищаться до одного каталога
        («Forge 1.8» и «Forge 18») — тогда вторая получает каталог с суффиксом из хеша имени."""
        bdir = self.builds_dir / self._safe_name(name)
        if not bdir.exists() or self._name_in(bdir) == name:
            return bdir
        return self.builds_dir / f"{self._safe_name(name)}_{hashlib.sha1(name.encode('utf-8')).hexdigest()[:6]}"

    def get_categories(self):
        cats = set()
        for b in self.list_builds():
            cats.add(b.get("category", "Мои сборки"))
        cats.add("Мои сборки")
        return sorted(cats)

    def create_build(self, name, version, loader="vanilla", category="Мои сборки", loader_version=""):
        bdir = self._new_dir(name)
        if bdir.exists():
            raise ValueError("Сборка с таким названием уже существует")
        bdir.mkdir(parents=True)

        mc_dir = bdir / "minecraft"
        mc_dir.mkdir(exist_ok=True)
        for folder in ["mods", "saves", "resourcepacks", "shaderpacks", "config", "logs", "screenshots"]:
            (mc_dir / folder).mkdir(exist_ok=True)

        data = {
            "name": name,
            "version": version,
            "loader": loader,
            "loader_version": loader_version,
            "category": category,
            "memory": 2048,
            "jvm_args": "",
            "java_path": "",
            "game_dir": str(mc_dir),
            "icon": "",
            "show_badge": True,
            "last_played": 0,
        }
        self._save(bdir, data)
        return data

    def update_build(self, name, **kwargs):
        bdir = self._dir_of(name)
        cfg = bdir / "config.json"
        if not cfg.exists():
            raise ValueError("Сборка не найдена")
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        data.update(kwargs)
        self._save(bdir, data)
        return data

    def rename_build(self, old_name, new_name):
        old_name = old_name.strip()
        new_name = new_name.strip()
        if not new_name:
            raise ValueError("Новое название не может быть пустым")
        if old_name == new_name:
            return self.get_build(old_name)

        old_dir = self._dir_of(old_name)
        new_dir = self._new_dir(new_name)
        if not old_dir.exists():
            raise ValueError("Сборка не найдена")
        if new_dir.exists():
            raise ValueError("Сборка с таким названием уже существует")

        old_dir.rename(new_dir)

        cfg = new_dir / "config.json"
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["name"] = new_name
        data["game_dir"] = str(new_dir / "minecraft")
        self._save(new_dir, data)
        return data

    def set_icon(self, name, icon_identifier):
        bdir = self._dir_of(name)
        if not bdir.exists():
            raise ValueError("Сборка не найдена")
            
        dest = bdir / "icon.png"
        
        if icon_identifier and (icon_identifier.startswith("builtin:") or icon_identifier.startswith("user:")):
            return self.update_build(name, icon=icon_identifier)
        elif icon_identifier and Path(icon_identifier).is_file():
            shutil.copyfile(icon_identifier, dest)
            return self.update_build(name, icon=str(dest))
        else:
            if dest.exists():
                dest.unlink()
            return self.update_build(name, icon="")

    def set_group(self, name, group):
        return self.update_build(name, category=group or "Мои сборки")

    def copy_build(self, name, new_name=None):
        src = self._dir_of(name)
        if not src.exists():
            raise ValueError("Сборка не найдена")

        if not new_name:
            base = f"{name} (копия)"
            candidate = base
            i = 2
            while (self.builds_dir / self._safe_name(candidate)).exists():
                candidate = f"{base} {i}"
                i += 1
            new_name = candidate

        dst = self._new_dir(new_name)
        if dst.exists():
            raise ValueError("Сборка с таким названием уже существует")

        shutil.copytree(src, dst)

        cfg = dst / "config.json"
        with open(cfg, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["name"] = new_name
        data["game_dir"] = str(dst / "minecraft")
        self._save(dst, data)
        return data

    def delete_build(self, name):
        bdir = self._dir_of(name)
        if bdir.exists():
            shutil.rmtree(bdir)

    def _save(self, bdir, data):
        with open(bdir / "config.json", "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        write_instance_cfg(bdir, data)

    def _safe_name(self, name):
        return "".join(c for c in name if c.isalnum() or c in " _-").strip() or "build"
        
    def _free_name(self, base):
        base = (base or "Сборка").strip() or "Сборка"
        candidate = base
        i = 2
        while (self.builds_dir / self._safe_name(candidate)).exists():
            candidate = f"{base} ({i})"
            i += 1
        return candidate