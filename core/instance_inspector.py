import json
import base64
import zipfile
import re
from pathlib import Path
from datetime import datetime

from PyQt5.QtGui import QPixmap
from core.source_tracker import SourceTracker

try:
    import nbtlib
    HAS_NBT = True
except ImportError:
    HAS_NBT = False

GAME_TYPES = {0: "Выживание", 1: "Креатив", 2: "Приключение", 3: "Наблюдатель"}


class InstanceInspector:
    def __init__(self, game_dir):
        self.game_dir = Path(game_dir)
        self.tracker = SourceTracker(self.game_dir)

    def _rel(self, path: Path) -> str:
        try:
            return str(path.resolve().relative_to(self.game_dir.resolve())).replace("\\", "/")
        except Exception:
            return path.name

    # ========== МОДЫ ==========
    def get_mods(self):
        mods_dir = self.game_dir / "mods"
        if not mods_dir.is_dir():
            return []
        result = []
        for f in sorted(mods_dir.iterdir()):
            if f.is_file() and f.suffix.lower() == ".jar":
                info = self._parse_mod(f)
                info["source"] = self.tracker.get_source_label(self._rel(f))
                result.append(info)
        return result

    def _parse_mod(self, jar_path: Path):
        info = {"name": jar_path.stem, "version": "", "loader": "", "source": "", "icon": None, "path": str(jar_path)}
        try:
            with zipfile.ZipFile(jar_path) as zf:
                names = set(zf.namelist())
                if "fabric.mod.json" in names:
                    self._parse_fabric(zf, info)
                elif "quilt.mod.json" in names:
                    self._parse_quilt(zf, info)
                elif "META-INF/neoforge.mods.toml" in names:
                    self._parse_toml(zf.read("META-INF/neoforge.mods.toml"), info, "NeoForge")
                elif "META-INF/mods.toml" in names:
                    self._parse_toml(zf.read("META-INF/mods.toml"), info, "Forge")
                elif "mcmod.info" in names:
                    self._parse_mcmod(zf, info)
        except Exception:
            pass
        return info

    def _extract_icon(self, zf, path):
        try:
            data = zf.read(path)
            pix = QPixmap()
            if pix.loadFromData(data):
                return pix
        except Exception:
            pass
        return None

    def _parse_fabric(self, zf, info):
        try:
            meta = json.loads(zf.read("fabric.mod.json").decode("utf-8", errors="replace"))
        except Exception:
            return
        info["name"] = meta.get("name") or meta.get("id") or info["name"]
        info["version"] = str(meta.get("version", ""))
        info["loader"] = "Fabric"
        icon = meta.get("icon")
        if isinstance(icon, str):
            info["icon"] = self._extract_icon(zf, icon)
        elif isinstance(icon, dict):
            for key in sorted(icon.keys(), key=lambda x: int(x) if str(x).isdigit() else 0, reverse=True):
                p = icon[key]
                if isinstance(p, str):
                    pix = self._extract_icon(zf, p)
                    if pix:
                        info["icon"] = pix
                        break

    def _parse_quilt(self, zf, info):
        try:
            meta = json.loads(zf.read("quilt.mod.json").decode("utf-8", errors="replace"))
        except Exception:
            return
        ql = meta.get("quilt_loader", {})
        md = ql.get("metadata", {})
        info["name"] = md.get("name") or ql.get("id") or info["name"]
        info["version"] = str(ql.get("version", ""))
        info["loader"] = "Quilt"
        icon = md.get("icon")
        if isinstance(icon, str):
            info["icon"] = self._extract_icon(zf, icon)

    def _parse_toml(self, raw, info, loader_name):
        text = raw.decode("utf-8", errors="replace")
        info["loader"] = loader_name
        name = self._toml_get(text, "displayName")
        if name:
            info["name"] = name
        version = self._toml_get(text, "version")
        if version:
            info["version"] = version

    def _parse_mcmod(self, zf, info):
        try:
            meta = json.loads(zf.read("mcmod.info").decode("utf-8", errors="replace"))
        except Exception:
            return
        if isinstance(meta, dict):
            meta = meta.get("modList", [])
        if meta:
            info["name"] = meta[0].get("name") or info["name"]
            info["version"] = str(meta[0].get("version", ""))
        info["loader"] = "Forge"

    @staticmethod
    def _toml_get(text, key):
        m = re.search(rf'^\s*{re.escape(key)}\s*=\s*"([^"]*)"', text, re.MULTILINE)
        return m.group(1) if m else None

    # ========== РЕСУРСПАКИ ==========
    def get_resourcepacks(self):
        rp_dir = self.game_dir / "resourcepacks"
        if not rp_dir.is_dir():
            return []
        result = []
        for f in sorted(rp_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in (".zip", ".jar"):
                info = {"name": f.stem, "format": "?", "source": "", "icon": None, "path": str(f)}
                try:
                    with zipfile.ZipFile(f) as zf:
                        names = set(zf.namelist())
                        if "pack.mcmeta" in names:
                            meta = json.loads(zf.read("pack.mcmeta").decode("utf-8", errors="replace"))
                            fmt = meta.get("pack", {}).get("pack_format")
                            if fmt is not None:
                                info["format"] = str(fmt)
                        if "pack.png" in names:
                            info["icon"] = self._extract_icon(zf, "pack.png")
                except Exception:
                    pass
                info["source"] = self.tracker.get_source_label(self._rel(f))
                result.append(info)
            elif f.is_dir():
                info = {"name": f.name, "format": "?", "source": "", "icon": None, "path": str(f)}
                mcmeta = f / "pack.mcmeta"
                if mcmeta.is_file():
                    try:
                        meta = json.loads(mcmeta.read_text(encoding="utf-8"))
                        fmt = meta.get("pack", {}).get("pack_format")
                        if fmt is not None:
                            info["format"] = str(fmt)
                    except Exception:
                        pass
                png = f / "pack.png"
                if png.is_file():
                    pix = QPixmap(str(png))
                    if not pix.isNull():
                        info["icon"] = pix
                info["source"] = self.tracker.get_source_label(self._rel(f))
                result.append(info)
        return result

    # ========== ШЕЙДЕРЫ ==========
    def get_shaders(self):
        sp_dir = self.game_dir / "shaderpacks"
        if not sp_dir.is_dir():
            return []
        result = []
        for f in sorted(sp_dir.iterdir()):
            if f.is_file() and f.suffix.lower() in (".zip", ".jar"):
                result.append({"name": f.stem, "source": self.tracker.get_source_label(self._rel(f)), "path": str(f)})
            elif f.is_dir():
                result.append({"name": f.name, "source": self.tracker.get_source_label(self._rel(f)), "path": str(f)})
        return result

    # ========== МИРЫ ==========
    def get_worlds(self):
        if not HAS_NBT:
            return []
        saves = self.game_dir / "saves"
        if not saves.is_dir():
            return []
        result = []
        for w in sorted(saves.iterdir()):
            if not w.is_dir():
                continue
            level_dat = w / "level.dat"
            if not level_dat.is_file():
                continue
            entry = {"name": w.name, "game_type": "?", "last_played": "—", "icon": None, "path": str(w)}
            try:
                nbt = nbtlib.load(str(level_dat))
                data = nbt.get("Data", nbt)
                entry["name"] = str(data.get("LevelName", w.name))
                hc = bool(int(data.get("Hardcore", 0)))
                gt = int(data.get("GameType", 0))
                entry["game_type"] = "Хардкор" if hc else GAME_TYPES.get(gt, "?")
                lp = int(data.get("LastPlayed", 0))
                if lp > 0:
                    entry["last_played"] = datetime.fromtimestamp(lp / 1000).strftime("%Y-%m-%d %H:%M")
            except Exception:
                pass
            icon_path = w / "icon.png"
            if icon_path.is_file():
                pix = QPixmap(str(icon_path))
                if not pix.isNull():
                    entry["icon"] = pix
            result.append(entry)
        return result

    # ========== СЕРВЕРА ==========
    def get_servers(self):
        if not HAS_NBT:
            return []
        path = self.game_dir / "servers.dat"
        if not path.is_file():
            return []
        result = []
        try:
            nbt = nbtlib.load(str(path))
            servers = nbt.get("servers", [])
            for s in servers:
                entry = {"name": str(s.get("name", "")), "ip": str(s.get("ip", "")), "icon": None}
                icon_b64 = str(s.get("icon", "") or "")
                if icon_b64.startswith("data:"):
                    icon_b64 = icon_b64.split(",", 1)[-1]
                if icon_b64:
                    try:
                        pix = QPixmap()
                        if pix.loadFromData(base64.b64decode(icon_b64)):
                            entry["icon"] = pix
                    except Exception:
                        pass
                result.append(entry)
        except Exception:
            pass
        return result