import json
import shutil
import zipfile
from pathlib import Path
import requests
from core.build_manager import BuildManager
from core.source_tracker import SourceTracker

class ImportFormat:
    LUCKY = "lucky"
    PRISM = "prism"
    MODRINTH = "modrinth"
    CURSEFORGE = "curseforge"
    LABELS = {LUCKY: "Lucky Launcher", PRISM: "Prism Launcher", MODRINTH: "Modrinth (.mrpack)", CURSEFORGE: "CurseForge"}

class ImportManager:
    def __init__(self, build_manager: BuildManager):
        self.bm = build_manager
        self._session = None

    def detect_format(self, path) -> str | None:
        path = Path(path)
        if not path.is_file(): return None
        suffix = path.suffix.lower()
        if suffix == ".mrpack": return ImportFormat.MODRINTH
        if suffix != ".zip": return None
        try:
            with zipfile.ZipFile(path) as zf:
                names = set(zf.namelist())
        except Exception: return None
        if any(n.startswith("luckylauncher/") for n in names): return ImportFormat.LUCKY
        if "mmc-pack.json" in names and "instance.cfg" in names: return ImportFormat.PRISM
        if "manifest.json" in names:
            try:
                with zipfile.ZipFile(path) as zf:
                    manifest = json.loads(zf.read("manifest.json").decode("utf-8", errors="replace"))
                if manifest.get("manifestType") == "minecraftModpack": return ImportFormat.CURSEFORGE
            except Exception: pass
        return None

    def import_build(self, path, fmt=None, target_name=None, progress_cb=None):
        path = Path(path)
        if not path.is_file(): raise ValueError("Файл не найден")
        if fmt is None: fmt = self.detect_format(path)
        if fmt is None: raise ValueError("Не удалось определить формат файла")
        if fmt == ImportFormat.LUCKY: return self._import_lucky(path, target_name, progress_cb)
        if fmt == ImportFormat.PRISM: return self._import_prism(path, target_name, progress_cb)
        if fmt == ImportFormat.MODRINTH: return self._import_modrinth(path, target_name, progress_cb)
        if fmt == ImportFormat.CURSEFORGE: return self._import_curseforge(path, target_name, progress_cb)
        raise ValueError(f"Неизвестный формат: {fmt}")

    def _sess(self):
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update({"User-Agent": "LuckyLauncher/1.0"})
        return self._session

    def _extract_pairs(self, zf, pairs, dest_root, progress_cb, done_offset=0, total=1):
        for i, (member, rel) in enumerate(pairs):
            dest = dest_root / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member) as src, open(dest, "wb") as dst:
                shutil.copyfileobj(src, dst)
            if progress_cb: progress_cb(done_offset + i + 1, total, f"Распаковка: {rel}")

    def _extract(self, zf, entries, base_prefix, dest_root, progress_cb, done_offset=0, total=1):
        pairs = [(m, m[len(base_prefix):]) for m in entries]
        self._extract_pairs(zf, pairs, dest_root, progress_cb, done_offset, total)

    def _mark_imported(self, mc_dir: Path, launcher_name: str):
        tracker = SourceTracker(mc_dir)
        tag = f"import:{launcher_name}"
        for sub in ("mods", "resourcepacks", "shaderpacks"):
            d = mc_dir / sub
            if not d.is_dir(): continue
            for f in d.rglob("*"):
                if not f.is_file(): continue
                rel = str(f.relative_to(mc_dir)).replace("\\", "/")
                if tracker.get_source(rel) is None: tracker.set_source(rel, tag)

    def _summarize(self, mc_dir: Path):
        summary = {}
        mods = mc_dir / "mods"
        if mods.is_dir(): summary["mods"] = sum(1 for f in mods.iterdir() if f.is_file() and f.suffix.lower() == ".jar")
        rp = mc_dir / "resourcepacks"
        if rp.is_dir(): summary["resourcepacks"] = sum(1 for f in rp.iterdir() if f.is_file() or f.is_dir())
        sp = mc_dir / "shaderpacks"
        if sp.is_dir(): summary["shaderpacks"] = sum(1 for f in sp.iterdir() if f.is_file() or f.is_dir())
        saves = mc_dir / "saves"
        if saves.is_dir(): summary["saves"] = sum(1 for d in saves.iterdir() if d.is_dir() and (d / "level.dat").is_file())
        if (mc_dir / "servers.dat").is_file(): summary["servers_dat"] = True
        cfg = mc_dir / "config"
        if cfg.is_dir(): summary["config_files"] = sum(1 for _ in cfg.rglob("*") if _.is_file())
        return summary

    def _base_data(self, name, mc_version, loader, loader_ver, mc_dir):
        return {"name": name, "version": mc_version or "", "loader": loader or "vanilla", "loader_version": loader_ver or "", "category": "Импортированные", "memory": 2048, "jvm_args": "", "java_path": "", "game_dir": str(mc_dir), "icon": ""}

    def _finalize_icon(self, data, bdir):
        icon = bdir / "icon.png"
        data["icon"] = str(icon) if icon.is_file() else ""
        return data

    def _import_lucky(self, path, target_name, progress_cb):
        with zipfile.ZipFile(path) as zf:
            try:
                data = json.loads(zf.read("luckylauncher/config.json").decode("utf-8", errors="replace"))
            except KeyError: raise ValueError("В архиве нет luckylauncher/config.json")
            base_name = target_name or data.get("name") or path.stem
            name = self.bm._free_name(base_name)
            bdir = self.bm.builds_dir / self.bm._safe_name(name)
            bdir.mkdir(parents=True, exist_ok=True)
            entries = [n for n in zf.namelist() if n.startswith("luckylauncher/")]
            total = len(entries) or 1
            self._extract(zf, entries, "luckylauncher/", bdir, progress_cb, 0, total)
        data["name"] = name
        mc_dir = bdir / "minecraft"
        mc_dir.mkdir(parents=True, exist_ok=True)
        self._mark_imported(mc_dir, "Lucky Launcher")
        data["game_dir"] = str(mc_dir)
        self._finalize_icon(data, bdir)
        self.bm._save(bdir, data)
        return data

    def _import_prism(self, path, target_name, progress_cb):
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            try:
                mmc_pack = json.loads(zf.read("mmc-pack.json").decode("utf-8", errors="replace"))
            except KeyError: raise ValueError("В архиве нет mmc-pack.json")
            inst_cfg = zf.read("instance.cfg").decode("utf-8", errors="replace") if "instance.cfg" in names else ""
            mc_version, loader, loader_ver = "", "vanilla", ""
            for comp in mmc_pack.get("components", []):
                uid, ver = comp.get("uid", ""), comp.get("version", "")
                if uid == "net.minecraft": mc_version = ver
                elif uid == "net.fabricmc.fabric-loader": loader, loader_ver = "fabric", ver
                elif uid == "net.minecraftforge": loader, loader_ver = "forge", ver
                elif uid == "net.neoforged": loader, loader_ver = "neoforge", ver
                elif uid == "org.quiltmc.quilt-loader": loader, loader_ver = "quilt", ver
            base_name = target_name
            if not base_name:
                for line in inst_cfg.splitlines():
                    if line.startswith("name="): base_name = line.split("=", 1)[1].strip(); break
            base_name = base_name or path.stem
            name = self.bm._free_name(base_name)
            bdir = self.bm.builds_dir / self.bm._safe_name(name)
            mc_dir = bdir / "minecraft"
            mc_dir.mkdir(parents=True, exist_ok=True)
            prefix = ""
            for cand in (".minecraft/", "minecraft/"):
                if any(n.startswith(cand) for n in names): prefix = cand; break
            if progress_cb: progress_cb(0, 1, f"Префикс файлов игры: {prefix or '(корень архива)'}")
            pairs = []
            for n in names:
                if n.endswith("/"): continue
                if prefix:
                    if not n.startswith(prefix): continue
                    rel = n[len(prefix):]
                else:
                    if n in ("instance.cfg", "mmc-pack.json"): continue
                    rel = n
                if rel: pairs.append((n, rel))
            if not pairs: raise ValueError("В архиве Prism не найдено файлов игры.")
            self._extract_pairs(zf, pairs, mc_dir, progress_cb, 0, len(pairs))
        self._mark_imported(mc_dir, "Prism Launcher")
        data = self._base_data(name, mc_version, loader, loader_ver, mc_dir)
        data["import_summary"] = self._summarize(mc_dir)
        self._finalize_icon(data, bdir)
        self.bm._save(bdir, data)
        return data

    def _import_modrinth(self, path, target_name, progress_cb):
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            try: index = json.loads(zf.read("modrinth.index.json").decode("utf-8", errors="replace"))
            except KeyError: raise ValueError("В архиве нет modrinth.index.json")
            deps = index.get("dependencies", {})
            mc_version = deps.get("minecraft", "")
            loader, loader_ver = "vanilla", ""
            if "fabric-loader" in deps: loader, loader_ver = "fabric", deps["fabric-loader"]
            elif "forge" in deps: loader, loader_ver = "forge", deps["forge"]
            elif "neoforge" in deps: loader, loader_ver = "neoforge", deps["neoforge"]
            elif "quilt-loader" in deps: loader, loader_ver = "quilt", deps["quilt-loader"]
            base_name = target_name or index.get("name") or path.stem
            name = self.bm._free_name(base_name)
            bdir = self.bm.builds_dir / self.bm._safe_name(name)
            mc_dir = bdir / "minecraft"
            mc_dir.mkdir(parents=True, exist_ok=True)
            entries = [n for n in names if n.startswith("overrides/") and not n.endswith("/")]
            files = index.get("files", [])
            total = (len(entries) + len(files)) or 1
            self._extract(zf, entries, "overrides/", mc_dir, progress_cb, 0, total)
            done = len(entries)
        sess, failed = self._sess(), []
        for f in files:
            urls = [u for u in f.get("downloads", []) if u]
            rel = f.get("path", "")
            if not rel: done += 1; continue
            dest = mc_dir / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            ok = False
            for url in urls:
                try:
                    r = sess.get(url, timeout=30, stream=True); r.raise_for_status()
                    with open(dest, "wb") as out:
                        for chunk in r.iter_content(65536): out.write(chunk)
                    ok = True; break
                except Exception: continue
            done += 1
            if progress_cb: progress_cb(done, total, f"{'Скачано' if ok else 'Ошибка'}: {rel}")
            if not ok: failed.append(rel)
        self._mark_imported(mc_dir, "Modrinth")
        data = self._base_data(name, mc_version, loader, loader_ver, mc_dir)
        data["import_summary"] = self._summarize(mc_dir)
        self._finalize_icon(data, bdir)
        if failed: data["import_warnings"] = failed
        self.bm._save(bdir, data)
        return data

    def _import_curseforge(self, path, target_name, progress_cb):
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            try: manifest = json.loads(zf.read("manifest.json").decode("utf-8", errors="replace"))
            except KeyError: raise ValueError("В архиве нет manifest.json")
            mc = manifest.get("minecraft", {})
            mc_version = mc.get("version", "")
            loader, loader_ver = "vanilla", ""
            for ml in mc.get("modLoaders", []):
                if not ml.get("primary"): continue
                lid = ml.get("id", "")
                if lid.startswith("forge-"): loader, loader_ver = "forge", lid.split("-", 1)[1]
                elif lid.startswith("neoforge-"): loader, loader_ver = "neoforge", lid.split("-", 1)[1]
                elif lid.startswith("fabric-"): loader, loader_ver = "fabric", lid.split("-", 1)[1]
                break
            base_name = target_name or manifest.get("name") or path.stem
            name = self.bm._free_name(base_name)
            bdir = self.bm.builds_dir / self.bm._safe_name(name)
            mc_dir = bdir / "minecraft"
            mc_dir.mkdir(parents=True, exist_ok=True)
            entries = [n for n in names if n.startswith("overrides/") and not n.endswith("/")]
            total = len(entries) or 1
            self._extract(zf, entries, "overrides/", mc_dir, progress_cb, 0, total)
        self._mark_imported(mc_dir, "CurseForge")
        data = self._base_data(name, mc_version, loader, loader_ver, mc_dir)
        self._finalize_icon(data, bdir)
        self.bm._save(bdir, data)
        return data