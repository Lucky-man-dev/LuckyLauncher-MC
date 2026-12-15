import json
import queue
import hashlib
import configparser
import shutil
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote
import requests
from core.build_manager import BuildManager
from core.config import Config
from core.platform_api import curseforge_api_key
from core.source_tracker import SourceTracker

class ImportFormat:
    LUCKY = "lucky"
    PRISM = "prism"
    MODRINTH = "modrinth"
    CURSEFORGE = "curseforge"
    LABELS = {LUCKY: "Lucky Launcher", PRISM: "Prism Launcher", MODRINTH: "Modrinth (.mrpack)", CURSEFORGE: "CurseForge"}

class _CfCatalog:
    """Каталог CurseForge без ключа: описание проекта качается один раз, даже если оно сразу нужно нескольким потокам."""
    def __init__(self, fetch):
        self._fetch, self._projects, self._lock = fetch, {}, threading.Lock()

    def project(self, project_id):
        with self._lock:
            slot = self._projects.setdefault(project_id, {})
            pending = slot.setdefault("lock", threading.Lock())
        with pending:
            if slot.get("error"): raise RuntimeError(slot["error"])
            if "data" not in slot:
                try: slot["data"] = self._fetch(project_id)
                except Exception as e: slot["error"] = str(e); raise RuntimeError(slot["error"]) from None
            return slot["data"]

class ImportManager:
    # В архиве CurseForge лежат только config/overrides, а моды в manifest.json заданы парами projectID/fileID
    CF_OFFICIAL_API = "https://api.curseforge.com/v1"              # нужен ключ из настроек
    CF_CATALOG_API = "https://api.cfwidget.com/minecraft/mc-mods"  # каталог без ключа: имя файла по projectID/fileID
    CF_CDN = "https://edge.forgecdn.net"
    CF_THREADS = 6
    USER_AGENT = "LuckyLauncher/1.0"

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
            # Таблицы содержимого спрашивают источник у верхнего уровня (файл мода, zip или папка ресурспака),
            # поэтому помечаем именно её — у вложенных файлов папкового ресурспака источник никто не читает
            for f in d.iterdir():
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

    @staticmethod
    def _prism_instance_name(inst_cfg):
        """Название сборки — name из секции [General] файла instance.cfg. В других секциях тоже бывает name=, но это не название."""
        try:
            parser = configparser.ConfigParser(interpolation=None, strict=False, comment_prefixes=("#", ";"))
            parser.read_string(inst_cfg)
            for section in parser.sections():
                if section.lower() == "general":
                    return (parser.get(section, "name", fallback="") or "").strip() or None
            return None
        except Exception:
            # Файл не разбирается как INI — берём первую строку name=
            for line in inst_cfg.splitlines():
                if line.startswith("name="): return line.split("=", 1)[1].strip()
            return None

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
            base_name = target_name or self._prism_instance_name(inst_cfg) or path.stem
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

    def _cf_manifest_files(self, manifest):
        """projectID/fileID из manifest.json и записи, где этих полей нет — они считаются нескачанными."""
        files, failed = [], []
        for entry in manifest.get("files", []) or []:
            try: files.append((int(entry["projectID"]), int(entry["fileID"])))
            except (KeyError, TypeError, ValueError): failed.append(f"запись в manifest.json без projectID/fileID: {entry}")
        return files, failed

    def _cf_catalog_project(self, project_id):
        """Описание проекта из каталога CurseForge — список всех его файлов."""
        error = None
        for attempt in range(3):
            try:
                r = requests.get(f"{self.CF_CATALOG_API}/{project_id}", timeout=(10, 60), headers={"User-Agent": self.USER_AGENT})
                r.raise_for_status()
                data = r.json()
                if isinstance(data, dict) and isinstance(data.get("files"), list): return data
                # Незнакомый проект каталог сначала ставит в очередь — через несколько секунд ответ появится
                error = (data.get("error") or data.get("message")) if isinstance(data, dict) else "неожиданный ответ каталога"
            except Exception as e:
                if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code == 404:
                    raise RuntimeError(f"проект {project_id} не найден в каталоге CurseForge") from None
                error = e
            time.sleep(2 + 3 * attempt)
        raise RuntimeError(f"не удалось получить данные проекта {project_id}: {error}")

    def _cf_cdn_url(self, file_id, name):
        return f"{self.CF_CDN}/files/{file_id // 1000}/{file_id % 1000}/{quote(name)}"

    def _cf_class_to_subdir(self, class_id):
        """Куда кладёт файл официальный клиент CurseForge по классу проекта: 6 — моды, 12 — ресурспаки, 6552 — шейдеры."""
        return {6: "mods", 12: "resourcepacks", 6552: "shaderpacks"}.get(class_id, "mods")

    def _cf_type_to_subdir(self, project_type):
        pt = str(project_type or "").lower()
        if "resource" in pt or "texture" in pt: return "resourcepacks"
        if "shader" in pt: return "shaderpacks"
        return "mods"

    def _cf_project_class_id(self, project_id, api_key):
        """classId проекта (в объекте файла его нет). Кэшируется: запрос один на проект."""
        if not hasattr(self, "_cf_class_ids"): self._cf_class_ids = {}
        if project_id in self._cf_class_ids: return self._cf_class_ids[project_id]
        class_id = None
        try:
            r = requests.get(f"{self.CF_OFFICIAL_API}/mods/{project_id}", timeout=(10, 30),
                             headers={"Accept": "application/json", "x-api-key": api_key, "User-Agent": self.USER_AGENT})
            r.raise_for_status()
            class_id = (r.json().get("data") or {}).get("classId")
        except Exception:
            pass
        self._cf_class_ids[project_id] = class_id
        return class_id

    def _cf_file_info_official(self, project_id, file_id, api_key):
        """Официальный API: имя файла, ссылка, sha1 и класс проекта. При любой ошибке (нет ключа, неверный ключ, сеть) — None."""
        try:
            r = requests.get(f"{self.CF_OFFICIAL_API}/mods/{project_id}/files/{file_id}", timeout=(10, 30),
                             headers={"Accept": "application/json", "x-api-key": api_key, "User-Agent": self.USER_AGENT})
            r.raise_for_status()
            data = r.json().get("data") or {}
            name = data.get("fileName")
            if not name: return None
            sha1 = next((h.get("value") for h in data.get("hashes", []) if str(h.get("algo", "")).lower() in ("1", "sha1")), None)
            return name, [u for u in (data.get("downloadUrl"),) if u], sha1.lower() if isinstance(sha1, str) else None, self._cf_class_to_subdir(self._cf_project_class_id(project_id, api_key))
        except Exception:
            return None

    def _cf_file_info(self, project_id, file_id, catalog, api_key):
        """(имя файла, ссылки на скачивание, sha1 или None, подкаталог установки) для файла из манифеста."""
        info = self._cf_file_info_official(project_id, file_id, api_key) if api_key else None
        if info is None:
            project = catalog.project(project_id)
            name = next((f.get("name") for f in project["files"] if f.get("id") == file_id), None)
            if not name: raise RuntimeError(f"в каталоге CurseForge нет файла {file_id} проекта {project_id}")
            info = (name, [], None, self._cf_type_to_subdir(project.get("type")))
        name, urls, sha1, subdir = info
        return name, urls + [self._cf_cdn_url(file_id, name)], sha1, subdir

    def _cf_download_file(self, file, mc_dir, catalog, api_key):
        """Качает один файл манифеста по назначению (mods/, resourcepacks/, shaderpacks/); не вышло — RuntimeError."""
        project_id, file_id = file
        name, urls, sha1, subdir = self._cf_file_info(project_id, file_id, catalog, api_key)
        name = Path(name).name
        target_dir = mc_dir / subdir
        rel = f"{subdir}/{name}"
        target_dir.mkdir(parents=True, exist_ok=True)
        tmp = target_dir / f"{name}.{file_id}.part"
        error = None
        for url in urls:
            try:
                with requests.get(url, stream=True, timeout=(10, 120), headers={"User-Agent": self.USER_AGENT}) as r:
                    r.raise_for_status()
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_content(65536): f.write(chunk)
                # Мод — это всегда jar/zip: так отсекаем страницу ошибки, отданную вместо файла
                with open(tmp, "rb") as f:
                    if f.read(2) != b"PK": raise RuntimeError("скачан не jar/zip")
                if sha1 and hashlib.sha1(tmp.read_bytes()).hexdigest() != sha1: raise RuntimeError("контрольная сумма sha1 не совпала")
                tmp.replace(target_dir / name)
                return rel
            except Exception as e:
                error = e
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{rel}: {error}")

    def _download_curseforge_files(self, files, mc_dir, done, total, progress_cb):
        """Качает файлы манифеста параллельно, а progress_cb вызывает в потоке вызвавшего. Возвращает список неудач."""
        if not files: return []
        catalog, results, failed = _CfCatalog(self._cf_catalog_project), queue.Queue(), []
        api_key = curseforge_api_key()
        def task(file):
            try: results.put((self._cf_download_file(file, mc_dir, catalog, api_key), None))
            except Exception as e: results.put((None, str(e)))
        with ThreadPoolExecutor(max_workers=self.CF_THREADS) as pool:
            for file in files: pool.submit(task, file)
            for _ in files:
                rel, error = results.get()
                done += 1
                if error: failed.append(error); print(f"[Import] не скачан {error}")
                if progress_cb: progress_cb(done, total, f"{'Ошибка' if error else 'Скачано'}: {rel or error}")
        return failed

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
            files, failed = self._cf_manifest_files(manifest)
            done = len(entries) + len(failed)
            total = (done + len(files)) or 1
            self._extract(zf, entries, "overrides/", mc_dir, progress_cb, 0, total)
        failed += self._download_curseforge_files(files, mc_dir, done, total, progress_cb)
        self._mark_imported(mc_dir, "CurseForge")
        data = self._base_data(name, mc_version, loader, loader_ver, mc_dir)
        data["import_summary"] = self._summarize(mc_dir)
        self._finalize_icon(data, bdir)
        if failed: data["import_warnings"] = failed
        self.bm._save(bdir, data)
        return data