import json
import sys
import shlex
import subprocess
import threading
import zipfile
import concurrent.futures
import hashlib
from pathlib import Path
import requests
from requests.adapters import HTTPAdapter

from core.log_paths import get_game_log

_tls = threading.local()

def _get_session():
    if not hasattr(_tls, "session"):
        s = requests.Session()
        adapter = HTTPAdapter(pool_connections=4, pool_maxsize=4, max_retries=2)
        s.mount("https://", adapter)
        s.mount("http://", adapter)
        _tls.session = s
    return _tls.session


class VersionManager:
    VERSION_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
    ASSETS_BASE = "https://resources.download.minecraft.net"
    LIBS_BASE = "https://libraries.minecraft.net"
    MAX_WORKERS = 32
    # Появляется в папке версии только у полностью установленного загрузчика
    INSTALL_MANIFEST = "install_manifest.json"

    _FORGE_MAINCLASS_MARKERS = (
        "bootstraplauncher",
        "forge",
        "neoforge",
        "launchwrapper",
    )

    def __init__(self, game_dir, java_manager, progress_cb=None):
        self.game_dir = Path(game_dir)
        self.game_dir.mkdir(parents=True, exist_ok=True)
        self.versions_dir = self.game_dir / "versions"
        self.versions_dir.mkdir(exist_ok=True)
        self.libraries_dir = self.game_dir / "libraries"
        self.libraries_dir.mkdir(exist_ok=True)
        self.assets_dir = self.game_dir / "assets"
        self.assets_dir.mkdir(exist_ok=True)
        self.java_manager = java_manager
        self.progress_cb = progress_cb or (lambda msg, pct: None)
        self._manifest = None
        self._cancel_requested = False

    def fetch_manifest(self):
        if self._manifest:
            return self._manifest
        r = _get_session().get(self.VERSION_MANIFEST, timeout=30)
        r.raise_for_status()
        self._manifest = r.json()
        return self._manifest

    def list_versions(self, release_only=False):
        m = self.fetch_manifest()
        vs = m["versions"]
        if release_only:
            vs = [v for v in vs if v["type"] == "release"]
        return vs

    def is_installed(self, version_id):
        vdir = self.versions_dir / version_id
        vjson_path = vdir / f"{version_id}.json"
        if not vjson_path.exists():
            return False

        with open(vjson_path, "r", encoding="utf-8") as f:
            vjson = json.load(f)
        asset_index = vjson.get("assetIndex")

        if asset_index:
            idx_path = self.assets_dir / "indexes" / f"{asset_index['id']}.json"
            if not idx_path.exists():
                return False

        return True

    def install_manifest_path(self, version_id):
        return self.versions_dir / version_id / self.INSTALL_MANIFEST

    def read_install_manifest(self, version_id):
        """Манифест установки загрузчика (установщик пишет его последним) или None, если его нет."""
        path = self.install_manifest_path(version_id)
        try:
            with open(path, "r", encoding="utf-8") as f:
                manifest = json.load(f)
        except Exception:
            return None
        return manifest if isinstance(manifest, dict) else None

    def write_install_manifest(self, version_id, manifest):
        path = self.install_manifest_path(version_id)
        tmp = path.with_suffix(".json.tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        tmp.replace(path)

    @staticmethod
    def file_sha1(path):
        digest = hashlib.sha1()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    def missing_install_files(self, version_id):
        """Каких файлов не хватает установленному загрузчику. None — загрузчик ставился без манифеста."""
        manifest = self.read_install_manifest(version_id)
        if manifest is None:
            return None

        missing = []
        for rel in manifest.get("loader_files", []):
            path = self.libraries_dir / rel
            if not path.is_file() or self.file_sha1(path) != manifest.get("sha1", {}).get(rel):
                missing.append(rel)
        for rel in manifest.get("libraries", []):
            if not (self.libraries_dir / rel).is_file():
                missing.append(rel)
        return missing

    def checked_install_files(self, version_id):
        """Файлы, собранные установщиком загрузчика (srg.jar, universal.jar, client.jar), если все на месте."""
        missing = self.missing_install_files(version_id)
        if missing is None:
            return []
        if missing:
            raise RuntimeError(
                "Загрузчик установлен не полностью, не хватает файлов:\n"
                + "\n".join(missing[:5])
                + "\nЗапустите сборку ещё раз — установка будет повторена автоматически."
            )
        return list(self.read_install_manifest(version_id).get("loader_files", []))

    def install(self, version_id, progress_cb=None):
        if self._cancel_requested:
            raise RuntimeError("Загрузка отменена пользователем")

        cb = progress_cb or self.progress_cb
        m = self.fetch_manifest()
        info = next((v for v in m["versions"] if v["id"] == version_id), None)
        if not info:
            raise ValueError(f"Версия {version_id} не найдена")

        cb(f"Загрузка описания {version_id}...", 1)
        vjson = _get_session().get(info["url"], timeout=30).json()

        vdir = self.versions_dir / version_id
        vdir.mkdir(exist_ok=True)
        with open(vdir / f"{version_id}.json", "w", encoding="utf-8") as f:
            json.dump(vjson, f, indent=2)

        client = vjson.get("downloads", {}).get("client")
        if client:
            cb("Загрузка клиента...", 3)
            jar_path = vdir / f"{version_id}.jar"
            self._download_one(client["url"], jar_path, client.get("size"))

        libs = self._collect_libraries(vjson)
        if libs:
            cb(f"Загрузка библиотек (0/{len(libs)})...", 40)
            self._download_batch(libs, cb, base_pct=40, span_pct=20, label="библиотек")

        asset_index = vjson.get("assetIndex")
        if asset_index:
            cb("Загрузка индекса ресурсов...", 62)
            idx_path = self.assets_dir / "indexes" / f"{asset_index['id']}.json"
            idx_path.parent.mkdir(parents=True, exist_ok=True)
            self._download_one(asset_index["url"], idx_path, asset_index.get("size"))

            with open(idx_path, "r", encoding="utf-8") as f:
                idx = json.load(f)

            objects = idx.get("objects", {})
            total_objs = len(objects)
            cb(f"Загрузка ресурсов (0/{total_objs})...", 65)

            items = []
            for k, v in objects.items():
                h = v["hash"]
                sub = h[:2]
                items.append({
                    "url": f"{self.ASSETS_BASE}/{sub}/{h}",
                    "path": self.assets_dir / "objects" / sub / h,
                    "size": v.get("size"),
                })

            self._download_batch(items, cb, base_pct=65, span_pct=34, label="ресурсов")

        if self._cancel_requested:
            raise RuntimeError("Загрузка отменена пользователем")

        cb("Установка завершена", 100)

    def _download_batch(self, items, cb, base_pct, span_pct, label):
        total = len(items)
        if total == 0:
            return
        done = 0
        lock = threading.Lock()
        failed = 0

        def worker(item):
            nonlocal done, failed
            if self._cancel_requested:
                return False

            ok = self._download_one(item["url"], item["path"], item.get("size"))
            with lock:
                done += 1
                n = done
                if not ok:
                    failed += 1
            if n % 10 == 0 or n == total:
                pct = base_pct + int(span_pct * n / total)
                cb(f"Загрузка {label} ({n}/{total})...", pct)
            return ok

        with concurrent.futures.ThreadPoolExecutor(max_workers=self.MAX_WORKERS) as ex:
            list(ex.map(worker, items))

        if self._cancel_requested:
            raise RuntimeError("Загрузка отменена пользователем")

        if failed:
            raise RuntimeError(f"Не удалось скачать {failed} файлов {label}...")

    def _download_one(self, url, path, expected_size=None, retries=3):
        path = Path(path)
        if path.exists():
            if expected_size is None or path.stat().st_size == expected_size:
                return True
            try:
                path.unlink()
            except Exception:
                return False

        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".part")
        for attempt in range(retries):
            try:
                # Качаем потоком во временный файл: файл целиком не сидит в памяти,
                # а оборвавшаяся загрузка не оставит недокачанный jar на месте настоящего
                with _get_session().get(url, timeout=60, stream=True) as r:
                    r.raise_for_status()
                    with open(tmp, "wb") as f:
                        for chunk in r.iter_content(65536):
                            f.write(chunk)
                if expected_size is not None and tmp.stat().st_size != expected_size:
                    return False
                tmp.replace(path)
                return True
            except Exception:
                if attempt == retries - 1:
                    return False
            finally:
                tmp.unlink(missing_ok=True)
        return False

    def launch_fabric(self, version_id, fabric_loader_version, username, uuid,
                      memory=2048, java_path=None, progress_cb=None, game_dir_override=None, custom_jvm_args=None,
                      auth_token="0", user_type="legacy", authlib_injector=None, api_url=None):
        cb = progress_cb or self.progress_cb
        cb("Подготовка Fabric...", 0)

        fabric_meta_url = f"https://meta.fabricmc.net/v2/versions/loader/{version_id}/{fabric_loader_version}/profile/json"
        try:
            r = _get_session().get(fabric_meta_url, timeout=30)
            r.raise_for_status()
            fabric_json = r.json()
        except Exception as e:
            raise RuntimeError(f"Не удалось получить данные Fabric. Ошибка: {e}")

        vdir = self.versions_dir / version_id
        vjson_path = vdir / f"{version_id}.json"
        if not vjson_path.exists(): raise ValueError(f"Ванильная версия {version_id} не установлена")
        with open(vjson_path, "r", encoding="utf-8") as f: vanilla_json = json.load(f)

        fabric_libs = fabric_json.get("libraries", [])
        libs_to_download = []
        for lib in fabric_libs:
            name = lib["name"]; parts = name.split(":")
            if len(parts) < 3: continue
            group, artifact, ver = parts[0], parts[1], parts[2]
            classifier = parts[3] if len(parts) > 3 else None
            path_str = group.replace(".", "/") + "/" + artifact + "/" + ver + "/"
            filename = f"{artifact}-{ver}" + (f"-{classifier}" if classifier else "") + ".jar"
            lib_path = self.libraries_dir / path_str / filename
            base_url = lib.get("url", "https://maven.fabricmc.net/")
            if not base_url.endswith("/"): base_url += "/"
            libs_to_download.append({"url": f"{base_url}{path_str}{filename}", "path": lib_path})

        if libs_to_download:
            cb("Загрузка библиотек Fabric...", 10)
            self._download_batch(libs_to_download, cb, base_pct=10, span_pct=20, label="Fabric библиотек")
        if self._cancel_requested: raise RuntimeError("Загрузка отменена")

        java = java_path if (java_path and Path(java_path).exists()) else self.java_manager.get_java_for_minecraft(version_id, progress_cb=cb)
        if not java: raise RuntimeError("Java не найдена.")

        target_game_dir = Path(game_dir_override) if game_dir_override else self.game_dir
        target_game_dir.mkdir(parents=True, exist_ok=True)

        cb("Сборка Classpath...", 35)
        classpath_entries = [str(vdir / f"{version_id}.jar")]
        for lib in vanilla_json.get("libraries", []):
            if not self._lib_allowed(lib): continue
            dl = lib.get("downloads", {}).get("artifact")
            if dl: classpath_entries.append(str(self.libraries_dir / dl["path"]))
        for item in libs_to_download: classpath_entries.append(str(item["path"]))
        sep = ";" if sys.platform.startswith("win") else ":"
        classpath = sep.join(classpath_entries)

        main_class = fabric_json.get("mainClass") or "net.fabricmc.loader.impl.launch.knot.KnotClient"
        args = [java, f"-Xmx{memory}M", f"-Xms{min(1024, memory)}M"]

        if custom_jvm_args:
            args.extend(shlex.split(custom_jvm_args, posix=True))

        if authlib_injector and api_url:
            args.append(f"-javaagent:{authlib_injector}={api_url}")

        natives_dir = vdir / "natives"; natives_dir.mkdir(exist_ok=True)
        args.extend([
            f"-Djava.library.path={natives_dir}",
            f"-Dorg.lwjgl.librarypath={natives_dir}",
            "-cp", classpath,
            main_class,
        ])

        game_args = self._build_game_args(vanilla_json)
        asset_index = vanilla_json.get("assetIndex", {}).get("id", "legacy")
        replacements = {
            "${auth_player_name}": username,
            "${version_name}": f"{version_id}-fabric",
            "${game_directory}": str(target_game_dir),
            "${assets_root}": str(self.assets_dir),
            "${assets_index_name}": asset_index,
            "${auth_uuid}": uuid.replace("-", ""),
            "${auth_access_token}": auth_token,
            "${user_type}": user_type,
            "${version_type}": "release",
            "${game_assets}": str(self.assets_dir),
            "${clientid}": "0",
            "${auth_xuid}": "0",
        }

        final_game_args = []
        for arg in game_args:
            for k, v in replacements.items(): arg = arg.replace(k, v)
            final_game_args.append(arg)
        args.extend(final_game_args)

        cb("Запуск Fabric...", 100)
        log_path = get_game_log(f"{version_id}_fabric")
        with open(log_path, "w", encoding="utf-8") as f:
            proc = subprocess.Popen(args, cwd=str(target_game_dir), stdout=f, stderr=subprocess.STDOUT)
        return proc, log_path

    @staticmethod
    def _library_key(name):
        """group:artifact[:классификатор] — без версии и расширения"""
        parts = name.split(":")
        if len(parts) < 3:
            return name
        classifier = parts[3].split("@", 1)[0] if len(parts) > 3 else ""
        return f"{parts[0]}:{parts[1]}:{classifier}" if classifier else f"{parts[0]}:{parts[1]}"

    def resolve_inheritance(self, version_id):
        v_dir = self.versions_dir / version_id
        json_path = v_dir / f"{version_id}.json"

        if not json_path.exists():
            raise ValueError(f"JSON не найден: {json_path}")

        with open(json_path, "r", encoding="utf-8") as f:
            child_json = json.load(f)

        parent_id = child_json.get("inheritsFrom")
        if not parent_id:
            return child_json

        parent_json = self.resolve_inheritance(parent_id)

        merged = dict(parent_json)

        for key, value in child_json.items():
            if key != "libraries" and key != "arguments":
                merged[key] = value

        child_libs = child_json.get("libraries", [])
        parent_libs = parent_json.get("libraries", [])

        # Одну и ту же библиотеку (group:artifact без версии) оставляем в одной версии — той, что
        # указана в дочернем JSON. Иначе в classpath попадают обе: например, ванильная asm 9.6
        # рядом с asm 9.8 загрузчика, и BootstrapLauncher падает с
        # «Module named … was already on the JVMs module path»
        merged_libs_dict = {}
        for lib in parent_libs + child_libs:
            name = lib.get("name")
            if name:
                merged_libs_dict[self._library_key(name)] = lib

        merged["libraries"] = list(merged_libs_dict.values())

        if "arguments" in child_json or "arguments" in parent_json:
            merged_args = {}
            for arg_type in ["game", "jvm"]:
                child_args = child_json.get("arguments", {}).get(arg_type, [])
                parent_args = parent_json.get("arguments", {}).get(arg_type, [])
                merged_args[arg_type] = child_args + parent_args
            merged["arguments"] = merged_args

        return merged

    def _is_forge_like(self, vjson, version_id):
        main_class = (vjson.get("mainClass") or "").lower()
        for marker in self._FORGE_MAINCLASS_MARKERS:
            if marker in main_class:
                return True
        name = (version_id or "").lower()
        return ("forge" in name) or ("neoforge" in name)

    def launch(self, version_id, username, uuid, memory=2048, java_path=None, progress_cb=None, game_dir_override=None, custom_jvm_args=None,
               auth_token="0", user_type="legacy", authlib_injector=None, api_url=None):
        cb = progress_cb or self.progress_cb
        cb("Подготовка к запуску...", 0)

        vdir = self.versions_dir / version_id
        vjson_path = vdir / f"{version_id}.json"
        if not vjson_path.exists():
            raise ValueError(f"Версия {version_id} не установлена")

        try:
            vjson = self.resolve_inheritance(version_id)
        except Exception as e:
            raise RuntimeError(f"Ошибка чтения JSON версии {version_id}: {e}")

        cb("Поиск подходящей Java...", 5)

        raw_json_path = vdir / f"{version_id}.json"
        base_mc_version = version_id
        if raw_json_path.exists():
            with open(raw_json_path, "r", encoding="utf-8") as f:
                raw_data = json.load(f)
                base_mc_version = raw_data.get("inheritsFrom", version_id)

        required = self.java_manager._required_major(base_mc_version)

        if java_path and Path(java_path).exists():
            info = self.java_manager._probe(java_path)
            if info and required and info.get("major", 0) < required:
                java = self.java_manager.get_java_for_minecraft(base_mc_version, progress_cb=cb)
            else:
                java = java_path
        else:
            java = self.java_manager.get_java_for_minecraft(base_mc_version, progress_cb=cb)

        if not java:
            raise RuntimeError("Java не найдена. Установите Java на вкладке «Java»")

        target_game_dir = Path(game_dir_override) if game_dir_override else self.game_dir
        target_game_dir.mkdir(parents=True, exist_ok=True)

        cb("Сборка Classpath...", 10)

        is_forge_like = self._is_forge_like(vjson, version_id)

        # Установщик загрузчика собирает файлы (у NeoForge это srg.jar, universal.jar и client.jar), которые
        # загрузчик находит сам через libraryDirectory. Проверяем, что все они на месте: без них игра падает
        # с NoClassDefFoundError. В classpath их не добавляем — второй модуль с теми же пакетами роняет запуск
        self.checked_install_files(version_id)

        classpath_entries = []

        if is_forge_like:
            # Все библиотеки из JSON
            for lib in vjson.get("libraries", []):
                dl = lib.get("downloads", {}).get("artifact")
                if dl:
                    lib_path = self.libraries_dir / dl["path"]
                    if lib_path.exists() and str(lib_path) not in classpath_entries:
                        classpath_entries.append(str(lib_path))

        else:
            client_jar = vjson.get("jar", base_mc_version)
            jar_path = self.versions_dir / client_jar / f"{client_jar}.jar"
            if not jar_path.exists():
                jar_path = self.versions_dir / version_id / f"{version_id}.jar"
            if jar_path.exists():
                classpath_entries.append(str(jar_path))

        for lib in vjson.get("libraries", []):
            if not self._lib_allowed(lib):
                continue
            dl = lib.get("downloads", {}).get("artifact")
            if dl:
                lib_path = self.libraries_dir / dl["path"]
                if lib_path.exists() and str(lib_path) not in classpath_entries:
                    classpath_entries.append(str(lib_path))
            elif "name" in lib:
                parts = lib["name"].split(":")
                if len(parts) >= 3:
                    group, artifact, ver = parts[0], parts[1], parts[2]
                    path_str = group.replace(".", "/") + "/" + artifact + "/" + ver + "/" + f"{artifact}-{ver}.jar"
                    lib_path = self.libraries_dir / path_str
                    if lib_path.exists() and str(lib_path) not in classpath_entries:
                        classpath_entries.append(str(lib_path))

        sep = ";" if sys.platform.startswith("win") else ":"
        classpath = sep.join(classpath_entries)

        cb("Распаковка нативных библиотек...", 20)
        natives_dir = vdir / "natives"
        natives_dir.mkdir(exist_ok=True)
        for lib in vjson.get("libraries", []):
            if not self._lib_allowed(lib):
                continue
            natives = lib.get("downloads", {}).get("classifiers", {})

            keys = []
            if sys.platform.startswith("win"):
                keys = ["natives-windows", "natives-windows-64"]
                if "natives" in lib and "windows" in lib["natives"]:
                    keys.append(lib["natives"]["windows"].replace("${arch}", "64"))
            elif sys.platform == "darwin":
                keys = ["natives-macos"]
                if "natives" in lib and "osx" in lib["natives"]:
                    keys.append(lib["natives"]["osx"].replace("${arch}", "64"))
            else:
                keys = ["natives-linux"]
                if "natives" in lib and "linux" in lib["natives"]:
                    keys.append(lib["natives"]["linux"].replace("${arch}", "64"))

            for key in keys:
                if key in natives:
                    jar = self.libraries_dir / natives[key]["path"]
                    if jar.exists():
                        try:
                            with zipfile.ZipFile(jar) as z:
                                z.extractall(natives_dir)
                        except Exception:
                            pass

        main_class = vjson.get("mainClass")
        if not main_class:
            if "minecraftArguments" in vjson:
                main_class = "net.minecraft.client.Minecraft"
            else:
                main_class = "net.minecraft.client.main.Main"

        args = [java, f"-Xmx{memory}M", f"-Xms{min(1024, memory)}M"]

        if custom_jvm_args:
            args.extend(shlex.split(custom_jvm_args, posix=True))

        if authlib_injector and api_url:
            args.append(f"-javaagent:{authlib_injector}={api_url}")

        is_old = "minecraftArguments" in vjson
        if is_old:
            args.extend([
                f"-Dorg.lwjgl.librarypath={natives_dir}",
                f"-Djava.library.path={natives_dir}",
                "-Djava.util.Arrays.useLegacyMergeSort=true"
            ])

        jvm_args = self._build_jvm_args(vjson, natives_dir, classpath, sep, version_id)
        args.extend(jvm_args)

        has_cp_in_jvm = any(a == "-cp" or a.startswith("-cp") or a.startswith("-classpath") for a in jvm_args)
        if is_old or not jvm_args or not has_cp_in_jvm:
            args.extend(["-cp", classpath])

        args.append(main_class)

        game_args = self._build_game_args(vjson)
        asset_index = vjson.get("assetIndex", {}).get("id", "legacy")

        if "minecraftArguments" in vjson and "--userProperties" not in " ".join(game_args):
            game_args.extend(["--userProperties", "{}"])

        if "liteloader" in version_id.lower():
            if "--tweakClass" not in game_args:
                game_args.extend(["--tweakClass", "com.mumfrey.liteloader.launch.LiteLoaderTweaker"])

        replacements = {
            "${auth_player_name}": username,
            "${version_name}": version_id,
            "${game_directory}": str(target_game_dir),
            "${assets_root}": str(self.assets_dir),
            "${assets_index_name}": asset_index,
            "${auth_uuid}": uuid.replace("-", ""),
            "${auth_access_token}": auth_token,
            "${user_type}": user_type,
            "${version_type}": "release",
            "${game_assets}": str(self.assets_dir),
        }

        final_game_args = []
        for arg in game_args:
            for k, v in replacements.items():
                arg = arg.replace(k, v)
            final_game_args.append(arg)

        args.extend(final_game_args)

        cb("Запуск процесса Java (ожидание окна игры)...", 30)
        log_path = get_game_log(version_id)
        with open(log_path, "w", encoding="utf-8") as f:
            proc = subprocess.Popen(args, cwd=str(target_game_dir),
                                    stdout=f, stderr=subprocess.STDOUT)

        return proc, log_path

    def cancel(self):
        self._cancel_requested = True

    def _collect_libraries(self, vjson):
        libs = []
        for lib in vjson.get("libraries", []):
            if not self._lib_allowed(lib):
                continue

            dl = lib.get("downloads", {}).get("artifact")
            if dl:
                libs.append({
                    "url": dl["url"],
                    "path": self.libraries_dir / dl["path"],
                    "size": dl.get("size"),
                })

            natives = lib.get("downloads", {}).get("classifiers", {})
            keys = []
            if sys.platform.startswith("win"):
                keys = ["natives-windows", "natives-windows-64"]
                if "natives" in lib and "windows" in lib["natives"]:
                    keys.append(lib["natives"]["windows"].replace("${arch}", "64"))
            elif sys.platform == "darwin":
                keys = ["natives-macos"]
                if "natives" in lib and "osx" in lib["natives"]:
                    keys.append(lib["natives"]["osx"].replace("${arch}", "64"))
            else:
                keys = ["natives-linux"]
                if "natives" in lib and "linux" in lib["natives"]:
                    keys.append(lib["natives"]["linux"].replace("${arch}", "64"))

            for key in keys:
                if key in natives:
                    ndl = natives[key]
                    libs.append({
                        "url": ndl["url"],
                        "path": self.libraries_dir / ndl["path"],
                        "size": ndl.get("size"),
                    })
        return libs

    def _lib_allowed(self, lib):
        if "rules" not in lib:
            return True
        allowed = False
        for rule in lib["rules"]:
            if self._rule_matches(rule):
                allowed = rule.get("action") == "allow"
        return allowed

    def _rule_matches(self, rule):
        os_name = rule.get("os", {}).get("name")
        if os_name:
            if sys.platform.startswith("win"):
                current = "windows"
            elif sys.platform == "darwin":
                current = "osx"
            else:
                current = "linux"
            if os_name != current:
                return False

        if "features" in rule:
            return False

        return True

    def _build_jvm_args(self, vjson, natives_dir, classpath, sep, version_id=""):
        jvm = vjson.get("arguments", {}).get("jvm")
        if not jvm:
            return []
        out = []
        for a in jvm:
            if isinstance(a, str):
                out.append(a)
            elif isinstance(a, dict):
                if "rules" in a:
                    allowed = False
                    for rule in a["rules"]:
                        if self._rule_matches(rule):
                            allowed = rule.get("action") == "allow"
                    if not allowed:
                        continue
                val = a.get("value", [])
                if isinstance(val, str):
                    out.append(val)
                else:
                    out.extend(val)

        for i, a in enumerate(out):
            a = a.replace("${natives_directory}", str(natives_dir))
            a = a.replace("${classpath}", classpath)
            a = a.replace("${classpath_separator}", sep)
            a = a.replace("${launcher_name}", "LuckyLauncher")
            a = a.replace("${launcher_version}", "0.1.0")
            a = a.replace("${library_directory}", str(self.libraries_dir))
            a = a.replace("${version_name}", version_id)
            out[i] = a
        return out

    def _build_game_args(self, vjson):
        out = []

        game = vjson.get("arguments", {}).get("game")
        if game:
            for a in game:
                if isinstance(a, str):
                    out.append(a)
                elif isinstance(a, dict):
                    if "rules" in a:
                        allowed = False
                        for rule in a["rules"]:
                            if self._rule_matches(rule):
                                allowed = rule.get("action") == "allow"
                        if not allowed:
                            continue
                    val = a.get("value", [])
                    if isinstance(val, str):
                        out.append(val)
                    else:
                        out.extend(val)

        mc_args = vjson.get("minecraftArguments", "")
        if mc_args:
            out.extend(shlex.split(mc_args, posix=True))

        return out