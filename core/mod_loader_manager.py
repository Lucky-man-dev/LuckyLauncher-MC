import os
import json
import re
import subprocess
import shutil
import sys
import zipfile
import requests
import time
from pathlib import Path
from urllib.parse import urlparse
from core.i18n import I18n
from core.log_paths import get_launcher_log


class ModLoaderManager:
    # Для NeoForge — только официальный CDN: maven.neoforged.net раздаётся на нём теми же путями
    NEOFORGE_CDN = "https://neoforged.forgecdn.net"
    NEOFORGE_MAVEN_HOST = "maven.neoforged.net"
    MOJANG_LIBRARIES_HOST = "libraries.minecraft.net"

    # Записи в install_profile.json: [группа:артефакт:версия[:классификатор][@расширение]] и {ТОКЕН}
    _ARTIFACT_RE = re.compile(r"^\[(?P<group>[^:\]]+):(?P<artifact>[^:\]]+):(?P<version>[^:\]@]+)(?::(?P<classifier>[^:\]@]+))?(?:@(?P<ext>[^\]]+))?\]$")
    _DATA_RE = re.compile(r"\{(?P<name>[A-Za-z0-9_.-]+)\}")

    def __init__(self, version_manager, java_manager):
        self.vm = version_manager
        self.jm = java_manager
        self.game_dir = self.vm.game_dir
        self.versions_dir = self.vm.versions_dir
        
        self.FABRIC_API = "https://meta.fabricmc.net/v2/versions/loader"
        self.QUILT_API = "https://meta.quiltmc.org/v3/versions/loader"
        self.FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
        self.LITELOADER_URL = "https://dl.liteloader.com/versions/versions.json"

    def find_installed_loader(self, mc_version, loader_type, loader_version=None):
        if not self.versions_dir.exists():
            return None, None
        loader_type = (loader_type or "").lower()
        if loader_type in ("vanilla", ""):
            return None, None

        candidates = []
        for d in self.versions_dir.iterdir():
            if not d.is_dir():
                continue
            name = d.name.lower()
            if loader_type not in name:
                continue
            json_file = d / f"{d.name}.json"
            if not json_file.exists():
                continue
            try:
                with open(json_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
            except Exception:
                continue
            
            parent = data.get("inheritsFrom")
            if parent != mc_version and not (parent and parent.startswith(mc_version)):
                continue

            # Недоустановленный NeoForge установленным не считается — его нужно переустановить
            if loader_type == "neoforge" and self.vm.missing_install_files(d.name) != []:
                continue
                
            if loader_version:
                if loader_version not in d.name:
                    continue
            candidates.append((d.name, json_file))

        if not candidates:
            return None, None

        if loader_version:
            for name, jp in candidates:
                if name.endswith(loader_version) or name.endswith(f"-{loader_version}"):
                    return name, jp
        return candidates[0]

    def get_available_loader_versions(self, mc_version, loader_type):
        
        session = requests.Session()
        session.trust_env = False
        headers = {"User-Agent": "LuckyLauncher/1.0"}
        
        try:
            if loader_type == "fabric":
                url = f"https://meta.fabricmc.net/v2/versions/loader/{mc_version}"
                r = session.get(url, headers=headers, timeout=10)
                if r.status_code == 200:
                    return [v["loader"]["version"] for v in r.json()]
                    
            elif loader_type == "quilt":
                url = f"https://meta.quiltmc.org/v3/versions/loader/{mc_version}"
                r = session.get(url, headers=headers, timeout=10)
                if r.status_code == 200:
                    return [v["loader"]["version"] for v in r.json()]
                    
            elif loader_type == "liteloader":
                try:
                    url = "https://bmclapi2.bangbang93.com/liteloader/versions.json"
                    r = session.get(url, headers=headers, timeout=10)
                    if r.status_code == 200:
                        manifest = r.json()
                        mc_data = manifest.get("versions", {}).get(mc_version, {})
                        artefacts = mc_data.get("com.mumfrey.liteloader", {}).get("artefacts", {})
                        if artefacts:
                            return list(artefacts.keys())
                except Exception:
                    pass
                
                fallback = {
                    "1.12.2": ["1.12.2-SNAPSHOT"], "1.12.1": ["1.12.1-SNAPSHOT"], "1.12": ["1.12-SNAPSHOT"],
                    "1.11.2": ["1.11.2-SNAPSHOT"], "1.10.2": ["1.10.2"], "1.9.4": ["1.9.4"],
                    "1.8.9": ["1.8.9"], "1.8": ["1.8"],
                    "1.7.10": ["1.7.10_04", "1.7.10_03", "1.7.10_02", "1.7.10_01"],
                    "1.7.2": ["1.7.2_05", "1.7.2_04", "1.7.2_03"],
                    "1.6.4": ["1.6.4_01", "1.6.4_00"],
                }
                return fallback.get(mc_version, [])
                    
            elif loader_type == "forge":
                url = "https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml"
                r = session.get(url, headers=headers, timeout=10)
                if r.status_code == 200:
                    versions = re.findall(rf"<version>{re.escape(mc_version)}-([^<]+)</version>", r.text)
                    return sorted(versions, reverse=True)
                    
            elif loader_type == "neoforge":
                text = ""
                try:
                    r = session.get("https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml", headers=headers, timeout=5)
                    if r.status_code == 200: text = r.text
                except Exception: pass
                
                if not text:
                    try:
                        r = session.get("https://bmclapi2.bangbang93.com/maven/net/neoforged/neoforge/maven-metadata.xml", headers=headers, timeout=10)
                        if r.status_code == 200: text = r.text
                    except Exception: pass

                if text:
                    versions = re.findall(r"<version>([^<]+)</version>", text)
                    parts = mc_version.split(".")
                    if len(parts) >= 2:
                        prefix = f"{parts[1]}.{parts[2] if len(parts) > 2 else '0'}."
                        matching = [v for v in versions if v.startswith(prefix)]
                        if matching:
                            return sorted(matching, reverse=True)
                
                print("[WARN] Не удалось скачать список версий NeoForge. Используем фоллбэк.")
                if mc_version == "1.21.1":
                    return ["21.1.265", "21.1.264", "21.1.263", "21.1.262", "21.1.248", "21.1.209"]
                elif mc_version == "1.20.6":
                    return ["20.6.119", "20.6.118", "20.6.99"]
                elif mc_version == "1.20.4":
                    return ["20.4.237", "20.4.236", "20.4.167"]
                elif mc_version == "1.21":
                    return ["21.0.167", "21.0.166", "21.0.143"]
                return []
                        
        except Exception as e:
            print(f"[ERROR] Не удалось получить версии {loader_type}: {e}")
            
        return []

    def install_loader(self, mc_version, loader_type, loader_version=None, progress_cb=None, game_dir_override=None):
        cb = progress_cb or (lambda msg, pct: None)
        
        if loader_type == "fabric":
            return self._install_fabric_like(mc_version, loader_version, "fabric", cb)
        elif loader_type == "quilt":
            return self._install_fabric_like(mc_version, loader_version, "quilt", cb)
        elif loader_type == "forge":
            return self._install_installer_based(mc_version, loader_version, "forge", cb)
        elif loader_type == "neoforge":
            return self._install_neoforge(mc_version, loader_version, cb, game_dir_override)
        elif loader_type == "liteloader":
            return self._install_liteloader(mc_version, loader_version, cb)
        else:
            raise ValueError(f"Неизвестный загрузчик: {loader_type}")

    def _download_file(self, url, dest, cb=None):
        try:
            r = requests.get(url, stream=True, timeout=30, headers={"User-Agent": "LuckyLauncher/1.0"})
            r.raise_for_status()
            dest.parent.mkdir(parents=True, exist_ok=True)
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
            return True
        except Exception as e:
            print(f"Ошибка скачивания {url}: {e}")
            return False

    def _install_neoforge(self, mc_version, loader_version, cb, game_dir_override=None):
        cb("Подготовка NeoForge...", 5)
        if not loader_version:
            raise ValueError("Не указана версия NeoForge")

        version_id = f"neoforge-{loader_version}"
        if self.vm.missing_install_files(version_id) == []:
            cb(f"NeoForge {loader_version} уже установлен", 100)
            self._apply_neoforge_instance_files(version_id, game_dir_override)
            return version_id

        # Патченный клиент собирается из ванильного, поэтому ваниль должна быть на месте
        vanilla_jar = self.versions_dir / mc_version / f"{mc_version}.jar"
        if not vanilla_jar.is_file():
            cb(f"Загрузка клиента {mc_version}...", 6)
            self.vm.install(mc_version, progress_cb=cb)
        if not vanilla_jar.is_file():
            raise RuntimeError(f"Ванильный клиент не найден: {vanilla_jar}")

        cb("Скачивание инсталлятора NeoForge...", 10)
        installer_url = f"{self.NEOFORGE_CDN}/releases/net/neoforged/neoforge/{loader_version}/neoforge-{loader_version}-installer.jar"
        installer_path = self.game_dir / f"temp-{version_id}-installer.jar"
        self._download_verified(installer_url, installer_path, sha1=self._fetch_sha1(installer_url + ".sha1"))

        try:
            with zipfile.ZipFile(installer_path) as zf:
                try:
                    vjson = json.loads(zf.read("version.json"))
                    profile = json.loads(zf.read("install_profile.json"))
                except KeyError as e:
                    raise RuntimeError(f"В инсталляторе NeoForge нет файла {e}")

                target_mc = profile.get("minecraft") or vjson.get("inheritsFrom")
                if target_mc and target_mc != mc_version:
                    raise RuntimeError(
                        f"NeoForge {loader_version} создан для Minecraft {target_mc}, "
                        f"а в сборке указана версия {mc_version}"
                    )

                # Файлы внутри инсталлятора (/data/client.lzma) выкладываются туда же,
                # куда их кладёт официальный инсталлятор
                embedded = {}
                embedded_dir = self.vm.libraries_dir / "net" / "neoforged" / "neoforge" / loader_version
                for entry in (profile.get("data") or {}).values():
                    value = entry.get("client") if isinstance(entry, dict) else entry
                    if not isinstance(value, str) or not value.startswith("/") or value in embedded:
                        continue
                    target = embedded_dir / Path(value).name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with open(target, "wb") as f:
                        f.write(zf.read(value.lstrip("/")))
                    embedded[value] = str(target)

            # 1. Все библиотеки из version.json и install_profile.json.
            #    Не скачалась хотя бы одна — установка завершается ошибкой
            artifacts = {}
            for lib in vjson.get("libraries", []) + profile.get("libraries", []):
                art = (lib.get("downloads") or {}).get("artifact")
                if lib.get("name") and art and art.get("path"):
                    artifacts[self._coords(lib["name"])] = art
            cb(f"Скачивание {len(artifacts)} библиотек...", 15)
            self._download_artifacts(artifacts, cb, pct_from=15, pct_to=60)

            # 2. Генерация клиента процессорами из install_profile.json
            #    (jarsplitter, AutoRenamingTool, binarypatcher — как в официальном инсталляторе)
            cb("Генерация клиента NeoForge...", 65)
            java = self.jm.get_java_for_minecraft(mc_version)
            if not java:
                raise RuntimeError("Java не найдена. Установите Java на вкладке «Java»")
            outputs = self._run_neoforge_processors(
                profile, artifacts, embedded, installer_path, java, mc_version, vanilla_jar, cb
            )
        finally:
            installer_path.unlink(missing_ok=True)

        # 3. Проверяем результат. NeoForge кладёт в client.jar только пропатченные классы,
        #    остальной Minecraft берётся из srg.jar — вместе они должны покрывать ванильный
        #    клиент, иначе игра упадёт с NoClassDefFoundError
        patched = outputs.get("PATCHED")
        srg = outputs.get("MC_SRG")
        if self._class_count(patched) + self._class_count(srg) < self._class_count(vanilla_jar) * 0.9:
            raise RuntimeError(
                f"Клиент NeoForge собрался не полностью: {patched}\n"
                f"Подробности в файле: {get_launcher_log('neoforge_installer_output.log').name}"
            )

        # 4. Файлы, которые нужны самой игре, но которых нет в version.json:
        #    srg.jar, universal.jar, client.jar. NeoForge находит их сам через libraryDirectory
        libs_dir = self.vm.libraries_dir
        loader_files = []

        def add_loader_file(path):
            if path and Path(path).is_file():
                rel = Path(path).relative_to(libs_dir).as_posix()
                if rel not in loader_files:
                    loader_files.append(rel)

        add_loader_file(outputs.get("MC_SRG"))
        for name, art in artifacts.items():
            if name.startswith(f"net.neoforged:neoforge:{loader_version}"):
                add_loader_file(libs_dir / art["path"])
        add_loader_file(patched)
        add_loader_file(outputs.get("MC_EXTRA"))

        # 5. version.json и манифест пишутся последними:
        #    они есть только у полностью установленной версии
        v_dir = self.versions_dir / version_id
        v_dir.mkdir(parents=True, exist_ok=True)
        vjson.setdefault("inheritsFrom", mc_version)
        with open(v_dir / f"{version_id}.json", "w", encoding="utf-8") as f:
            json.dump(vjson, f, indent=2)

        self.vm.write_install_manifest(version_id, {
            "loader": "neoforge",
            "minecraft": mc_version,
            "loader_version": loader_version,
            "loader_files": loader_files,
            "sha1": {rel: self.vm.file_sha1(libs_dir / rel) for rel in loader_files},
            "libraries": [lib["downloads"]["artifact"]["path"] for lib in vjson.get("libraries", [])
                          if (lib.get("downloads") or {}).get("artifact")],
        })

        self._apply_neoforge_instance_files(version_id, game_dir_override)
        cb("NeoForge установлен!", 100)
        return version_id

    def _apply_neoforge_instance_files(self, version_id, game_dir_override):
        """В каталог сборки кладутся universal.jar в mods и config/fml.toml без раннего окна."""
        if not game_dir_override:
            return
        instance_dir = Path(game_dir_override)

        for rel in self.vm.checked_install_files(version_id):
            if rel.endswith("-universal.jar"):
                mods_dir = instance_dir / "mods"
                mods_dir.mkdir(parents=True, exist_ok=True)
                dest = mods_dir / Path(rel).name
                if not dest.exists():
                    shutil.copyfile(self.vm.libraries_dir / rel, dest)

        config_dir = instance_dir / "config"
        config_dir.mkdir(parents=True, exist_ok=True)
        fml_toml = config_dir / "fml.toml"
        if not fml_toml.exists():
            with open(fml_toml, "w", encoding="utf-8") as f:
                f.write("earlyWindowControl = false\n")

    def _download_artifacts(self, artifacts, cb, pct_from, pct_to):
        """Скачивает библиотеки и сверяет каждую по sha1 и размеру. Испорченный файл перескачивается."""
        session = requests.Session()
        failed = []
        total = len(artifacts)
        for i, (name, art) in enumerate(artifacts.items()):
            dest = self.vm.libraries_dir / art["path"]
            if self._file_matches(dest, art.get("sha1"), art.get("size")):
                continue
            cb(f"Скачивание библиотек ({i + 1}/{total})...", pct_from + (pct_to - pct_from) * i // max(total, 1))
            try:
                self._download_verified(
                    self._neoforge_download_url(art["url"]), dest, art.get("sha1"), art.get("size"), session
                )
            except Exception as e:
                failed.append(f"{name}: {e}")
        if failed:
            raise RuntimeError(
                "Не удалось скачать библиотеки NeoForge:\n" + "\n".join(failed[:5])
                + (f"\n… и ещё {len(failed) - 5}" if len(failed) > 5 else "")
            )

    def _neoforge_download_url(self, url):
        """Два допустимых источника: libraries.minecraft.net и forgecdn,
        который отдаёт maven.neoforged.net теми же путями."""
        host = urlparse(url).netloc
        if host == self.NEOFORGE_MAVEN_HOST:
            return self.NEOFORGE_CDN + urlparse(url).path
        if host == self.MOJANG_LIBRARIES_HOST:
            return url
        raise RuntimeError(f"файл размещён на неожиданном источнике «{host}»")

    def _file_matches(self, path, sha1=None, size=None):
        if not path.is_file():
            return False
        if size is not None and path.stat().st_size != size:
            return False
        return not sha1 or self.vm.file_sha1(path) == sha1.lower()

    def _download_verified(self, url, dest, sha1=None, size=None, session=None):
        """Скачивает во временную копию и ставит файл на место только после сверки sha1 и размера."""
        get = session.get if session else requests.get
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(dest.suffix + ".part")
        error = None
        for attempt in range(3):
            try:
                r = get(url, stream=True, timeout=(10, 60), headers={"User-Agent": "LuckyLauncher/1.0"})
                r.raise_for_status()
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(65536):
                        f.write(chunk)
                if size is not None and tmp.stat().st_size != size:
                    raise RuntimeError(f"получено {tmp.stat().st_size} байт вместо {size}")
                if sha1 and self.vm.file_sha1(tmp) != sha1.lower():
                    raise RuntimeError("контрольная сумма sha1 не совпала")
                tmp.replace(dest)
                return
            except Exception as e:
                error = e
                time.sleep(attempt + 1)
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f"{url} — {error}")

    def _fetch_sha1(self, url):
        """Контрольная сумма рядом с файлом на CDN (файл .sha1). Нет такого файла — None."""
        try:
            r = requests.get(url, timeout=(10, 30), headers={"User-Agent": "LuckyLauncher/1.0"})
            r.raise_for_status()
            match = re.search(r"\b[0-9a-fA-F]{40}\b", r.text)
            return match.group(0).lower() if match else None
        except Exception:
            return None

    def _run_neoforge_processors(self, profile, artifacts, embedded, installer_path, java, mc_version, vanilla_jar, cb):
        """Выполняет клиентские процессоры из install_profile.json — то же, что официальный инсталлятор."""
        libs_dir = self.vm.libraries_dir
        ctx = {
            "profile": profile,
            "artifacts": artifacts,
            "embedded": embedded,
            "builtin": {
                "ROOT": str(self.game_dir),
                "INSTALLER": str(installer_path),
                "LIBRARY_DIR": str(libs_dir),
                "MINECRAFT_JAR": str(vanilla_jar),
                "MINECRAFT_VERSION": mc_version,
                "SIDE": "client",
            },
        }
        data = profile.get("data") or {}

        # Результаты прошлой попытки пересобираем заново: сгенерированные файлы удаляем
        outputs = {}
        for name in ("PATCHED", "MC_SRG", "MC_SLIM", "MC_EXTRA", "MAPPINGS", "MOJMAPS", "MERGED_MAPPINGS"):
            value = data.get(name)
            value = value.get("client") if isinstance(value, dict) else value
            if value:
                outputs[name] = self._resolve_neoforge_value(value, ctx)
        declared = {art["path"].replace("\\", "/") for art in artifacts.values()}
        for path in outputs.values():
            if Path(path).relative_to(libs_dir).as_posix() not in declared:
                Path(path).unlink(missing_ok=True)

        sep = ";" if sys.platform.startswith("win") else ":"
        processors = [p for p in profile.get("processors", []) if not p.get("sides") or "client" in p["sides"]]
        log_path = get_launcher_log("neoforge_installer_output.log")
        for i, proc in enumerate(processors):
            art = artifacts.get(self._coords(proc.get("jar")))
            if not art:
                raise RuntimeError(f"В install_profile.json нет инструмента {proc.get('jar')}")
            jar = libs_dir / art["path"]
            main_class = self._jar_main_class(jar)
            if not main_class:
                raise RuntimeError(f"У файла {jar.name} нет Main-Class в манифесте")

            classpath = [jar]
            for coords in proc.get("classpath", []):
                dep = artifacts.get(self._coords(coords))
                if not dep:
                    raise RuntimeError(f"В install_profile.json нет библиотеки {coords}")
                classpath.append(libs_dir / dep["path"])

            args = [self._resolve_neoforge_value(str(arg), ctx) for arg in proc.get("args", [])]
            step = args[1] if len(args) > 1 and args[0] == "--task" else jar.name
            cb(f"Установка NeoForge, шаг {i + 1} из {len(processors)} ({step})...",
               65 + int(25 * i / max(len(processors), 1)))

            cmd = [java, "-Xmx2G", "-cp", sep.join(str(p) for p in classpath), main_class] + args
            with open(log_path, "a", encoding="utf-8") as log:
                log.write(f"\n===== {profile.get('version', 'neoforge')}, шаг {i + 1}/{len(processors)}: {step} =====\n")
                log.flush()
                try:
                    res = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, text=True,
                                         cwd=str(self.game_dir), timeout=1800)
                except subprocess.TimeoutExpired:
                    raise RuntimeError(f"Шаг «{step}» установки NeoForge не завершился за 30 минут")
            if res.returncode != 0:
                raise RuntimeError(
                    f"Шаг «{step}» установки NeoForge завершился с ошибкой (код {res.returncode}).\n"
                    f"Подробности в файле: {log_path.name}"
                )

        return {name: path for name, path in outputs.items() if name in ("PATCHED", "MC_SRG", "MC_EXTRA")}

    def _resolve_neoforge_value(self, value, ctx):
        """Разворачивает значение из install_profile.json: [артефакт] — вся строка, {ТОКЕН} — в любом месте."""
        match = self._ARTIFACT_RE.match(value)
        if match:
            return str(self._artifact_path(match, ctx["artifacts"]))
        return self._DATA_RE.sub(lambda m: self._resolve_neoforge_data(m.group("name"), ctx), value)

    def _resolve_neoforge_data(self, name, ctx):
        if name in ctx["builtin"]:
            return ctx["builtin"][name]

        entry = (ctx["profile"].get("data") or {}).get(name)
        value = entry.get("client") if isinstance(entry, dict) else entry
        if not isinstance(value, str):
            raise RuntimeError(f"В install_profile.json нет значения «{name}»")
        if value.startswith("'"):
            return value[1:-1]
        if value in ctx["embedded"]:
            return ctx["embedded"][value]
        return self._resolve_neoforge_value(value, ctx)

    def _artifact_path(self, match, artifacts):
        """Путь артефакта: из описания библиотеки, а для генерируемых файлов — по координатам, как в Maven."""
        group, artifact, version = match.group("group"), match.group("artifact"), match.group("version")
        classifier = match.group("classifier")
        ext = match.group("ext")
        coords = f"{group}:{artifact}:{version}" + (f":{classifier}" if classifier else "") + (f"@{ext}" if ext else "")
        art = artifacts.get(self._coords(coords))
        if art:
            rel = art["path"]
        else:
            rel = f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}"
            rel += (f"-{classifier}" if classifier else "") + f".{ext or 'jar'}"
        return self.vm.libraries_dir / rel

    @staticmethod
    def _coords(name):
        """Координаты библиотеки без суффикса @jar: одна и та же библиотека записывается в профиле
        и как group:artifact:version, и как group:artifact:version@jar"""
        return name[:-4] if name.endswith("@jar") else name

    @staticmethod
    def _jar_main_class(jar):
        try:
            with zipfile.ZipFile(jar) as zf:
                manifest = zf.read("META-INF/MANIFEST.MF").decode("utf-8", "replace")
        except Exception:
            return None
        match = re.search(r"^Main-Class:\s*(\S+)", manifest, re.MULTILINE)
        return match.group(1) if match else None

    @staticmethod
    def _class_count(jar):
        if not jar:
            return 0
        try:
            with zipfile.ZipFile(jar) as zf:
                return sum(1 for name in zf.namelist() if name.endswith(".class"))
        except Exception:
            return 0

    def _install_fabric_like(self, mc_version, loader_version, loader_name, cb):
        cb(f"Подготовка {loader_name.capitalize()}...", 5)
        
        if not loader_version:
            api = self.FABRIC_API if loader_name == "fabric" else self.QUILT_API
            r = requests.get(f"{api}/{mc_version}", timeout=20)
            r.raise_for_status()
            data = r.json()
            if not data:
                raise RuntimeError(f"Нет доступных версий {loader_name} для {mc_version}")
            loader_version = data[0]["loader"]["version"]

        cb(f"Загрузка профиля {loader_name.capitalize()} {loader_version}...", 15)
        api = self.FABRIC_API if loader_name == "fabric" else self.QUILT_API
        url = f"{api}/{mc_version}/{loader_version}/profile/json"
        r = requests.get(url, timeout=30)
        r.raise_for_status()
        profile_json = r.json()

        version_id = profile_json.get("id", f"{loader_name}-{loader_version}")
        v_dir = self.versions_dir / version_id
        v_dir.mkdir(parents=True, exist_ok=True)
        
        with open(v_dir / f"{version_id}.json", "w", encoding="utf-8") as f:
            json.dump(profile_json, f, indent=2)

        cb(f"{loader_name.capitalize()} {loader_version} установлен", 100)
        return version_id

    def _install_installer_based(self, mc_version, loader_version, loader_name, cb):
        # Этот метод теперь используется только для Forge (т.к. NeoForge переписан)
        cb(f"Поиск {loader_name.capitalize()}...", 5)
        if not loader_version:
            raise ValueError(f"Для {loader_name.capitalize()} необходимо указать версию загрузчика")

        expected_id = f"{mc_version}-{loader_name}-{loader_version}"
        url_official = f"{self.FORGE_MAVEN}/{mc_version}-{loader_version}/forge-{mc_version}-{loader_version}-installer.jar"
        url_mirror = f"https://bmclapi2.bangbang93.com/maven/net/minecraftforge/forge/{mc_version}-{loader_version}/forge-{mc_version}-{loader_version}-installer.jar"

        existing_id, existing_json = self.find_installed_loader(mc_version, loader_name, loader_version)
        if existing_id and existing_json:
            cb(f"{loader_name.capitalize()} {loader_version} уже установлен", 100)
            return existing_id

        installer_path = self.game_dir / f"{loader_name}-installer.jar"
        cb(f"Скачивание инсталлятора {loader_name.capitalize()}...", 10)

        # Качаем сами, со сверкой sha1 и запасным зеркалом: у pypdl разных версий разный набор аргументов start()
        # (в 1.4.x нет mirrors — TypeError), а при сбое сети он не бросает исключение, и установка шла дальше без файла.
        sha1 = self._fetch_sha1(f"{url_official}.sha1") or self._fetch_sha1(f"{url_mirror}.sha1")
        error = None
        for url in (url_official, url_mirror):
            try:
                self._download_verified(url, installer_path, sha1=sha1)
                error = None
                break
            except Exception as e:
                error = e
        if error is not None:
            raise RuntimeError(f"Не удалось скачать инсталлятор {loader_name}:\n{error}")
        cb("Инсталлятор успешно скачан", 20)

        profiles_file = self.game_dir / "launcher_profiles.json"
        if not profiles_file.exists():
            with open(profiles_file, "w", encoding="utf-8") as f:
                json.dump({"profiles": {}}, f)

        self._pre_download_libraries(installer_path, cb)

        cb(f"Установка {loader_name.capitalize()} (запуск инсталлятора)...", 40)
        java = self.jm.get_java_for_minecraft(mc_version, progress_cb=cb)
        if not java:
            raise RuntimeError("Java не найдена для запуска инсталлятора")

        args = [java, "-jar", str(installer_path), "--installClient", str(self.game_dir)]
        installer_log = get_launcher_log(f"{loader_name}_installer_output.log")

        try:
            with open(installer_log, "w", encoding="utf-8") as log_file:
                process = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd=str(self.game_dir)
                )
                for line in process.stdout:
                    log_file.write(line)
                    log_file.flush()
                    if "Installing" in line or "Downloading" in line:
                        cb(line.strip(), 60)
                process.wait()

                if process.returncode != 0:
                    raise RuntimeError(
                        f"Инсталлятор {loader_name} завершился с ошибкой (код {process.returncode}).\n"
                        f"Подробности в файле: {installer_log.name}"
                    )
        except Exception as e:
            raise RuntimeError(f"Ошибка при запуске инсталлятора: {e}")
        finally:
            if installer_path.exists():
                installer_path.unlink()

        cb(f"Поиск установленной версии...", 90)
        found_id, found_json = self.find_installed_loader(mc_version, loader_name, loader_version)
        if found_id and found_json:
            cb(f"{loader_name.capitalize()} {loader_version} установлен", 100)
            return found_id

        raise RuntimeError(f"Не удалось найти папку установленной версии {loader_name} для Minecraft {mc_version}")

    def _pre_download_libraries(self, installer_path, cb):
        cb("Предварительное скачивание библиотек...", 25)
        
        hardcoded_libs = [
            "net/neoforged/neoform/1.21.1-20240808.144430/neoform-1.21.1-20240808.144430.zip",
            "net/neoforged/AutoRenamingTool/2.0.3/AutoRenamingTool-2.0.3-all.jar",
            "net/neoforged/installertools/installertools/2.1.2/installertools-2.1.2.jar",
            "net/neoforged/srgutils/1.0.0/srgutils-1.0.0.jar",
            "net/neoforged/installertools/cli-utils/2.1.2/cli-utils-2.1.2.jar",
            "net/neoforged/installertools/jarsplitter/2.1.2/jarsplitter-2.1.2.jar",
            "net/neoforged/neoforge/21.1.265/neoforge-21.1.265-universal.jar"
        ]
        
        for lib_path in hardcoded_libs:
            dest = self.game_dir / "libraries" / lib_path
            if dest.exists(): continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://neoforged.forgecdn.net/releases/{lib_path}"
            if not self._download_file(url, dest):
                url = f"https://bmclapi2.bangbang93.com/maven/{lib_path}"
                self._download_file(url, dest)

        try:
            with zipfile.ZipFile(installer_path) as zf:
                if "install_profile.json" not in zf.namelist():
                    return
                
                profile = json.loads(zf.read("install_profile.json").decode("utf-8"))
                
                libs = profile.get("libraries", [])
                if not libs and "versionInfo" in profile:
                    libs = profile["versionInfo"].get("libraries", [])

                for lib in libs:
                    path_str = None
                    official_url = None
                    
                    artifact = lib.get("downloads", {}).get("artifact")
                    if artifact:
                        path_str = artifact.get("path")
                        official_url = artifact.get("url")
                    elif "name" in lib:
                        parts = lib["name"].split(":")
                        if len(parts) >= 3:
                            group, artifact_name, ver = parts[0], parts[1], parts[2]
                            classifier = parts[3] if len(parts) > 3 else None
                            
                            path_str = f"{group.replace('.', '/')}/{artifact_name}/{ver}/{artifact_name}-{ver}"
                            if classifier:
                                path_str += f"-{classifier}"
                            path_str += ".jar"
                            
                            if "neoforge" in group:
                                official_url = f"https://neoforged.forgecdn.net/releases/{path_str}"
                            elif "minecraftforge" in group:
                                official_url = f"https://maven.minecraftforge.net/{path_str}"
                            else:
                                official_url = f"https://libraries.minecraft.net/{path_str}"
                                
                    if not path_str or not official_url:
                        continue
                        
                    dest = self.game_dir / "libraries" / path_str
                    if dest.exists(): continue
                    
                    mirror_url = official_url
                    if "neoforged.forgecdn.net" in official_url:
                        mirror_url = official_url.replace("https://neoforged.forgecdn.net/releases", "https://bmclapi2.bangbang93.com/maven")
                    elif "maven.minecraftforge.net" in official_url:
                        mirror_url = official_url.replace("https://maven.minecraftforge.net", "https://bmclapi2.bangbang93.com/maven")
                        
                    success = False
                    for url in [mirror_url, official_url]:
                        try:
                            r = requests.get(url, stream=True, timeout=10, headers={"User-Agent": "LuckyLauncher/1.0"})
                            r.raise_for_status()
                            dest.parent.mkdir(parents=True, exist_ok=True)
                            with open(dest, "wb") as f:
                                for chunk in r.iter_content(chunk_size=8192):
                                    f.write(chunk)
                            success = True
                            break
                        except Exception:
                            pass
                            
                    if not success:
                        print(f"Не удалось скачать {path_str} ни с зеркала, ни с оф. сервера")
                            
        except Exception as e:
            print(f"Ошибка предварительного скачивания: {e}")

    def _install_liteloader(self, mc_version, loader_version, cb):
        cb(f"Подготовка LiteLoader {loader_version}...", 10)
        
        if not loader_version:
            raise ValueError("Не указана версия LiteLoader")
            
        version_id = f"{mc_version}-liteloader-{loader_version}"
        v_dir = self.versions_dir / version_id
        v_dir.mkdir(parents=True, exist_ok=True)
        
        lib_path_str = f"com/mumfrey/liteloader/{loader_version}/liteloader-{loader_version}.jar"
        lib_dest = self.game_dir / "libraries" / lib_path_str
        lib_dest.parent.mkdir(parents=True, exist_ok=True)
        
        from ui.assets_helper import ASSETS_DIR
        local_dir = ASSETS_DIR / "liteloader"
        local_jar = None
        
        if local_dir.exists():
            if (local_dir / f"liteloader-{loader_version}.jar").exists():
                local_jar = local_dir / f"liteloader-{loader_version}.jar"
            elif (local_dir / f"liteloader-installer-{loader_version}.jar").exists():
                local_jar = local_dir / f"liteloader-installer-{loader_version}.jar"
            else:
                for f in local_dir.glob("*.jar"):
                    if mc_version in f.name:
                        local_jar = f
                        break
        
        if local_jar and local_jar.exists():
            cb("Копирование LiteLoader из встроенных ресурсов...", 30)
            try:
                import shutil
                shutil.copyfile(local_jar, lib_dest)
            except Exception as e:
                raise RuntimeError(f"Не удалось скопировать локальный файл LiteLoader: {e}")
        else:
            cb("Скачивание библиотеки LiteLoader...", 30)
            urls = [
                f"https://bmclapi2.bangbang93.com/maven/{lib_path_str}",
                f"https://dl.liteloader.com/repo/{lib_path_str}",
            ]
            success = False
            for url in urls:
                try:
                    r = requests.get(url, stream=True, timeout=15)
                    r.raise_for_status()
                    with open(lib_dest, "wb") as f:
                        for chunk in r.iter_content(8192):
                            f.write(chunk)
                    success = True
                    break
                except Exception:
                    pass
            if not success:
                raise RuntimeError("Не удалось найти файл LiteLoader.")
                
        lw_path_str = "net/minecraft/launchwrapper/1.12/launchwrapper-1.12.jar"
        lw_dest = self.game_dir / "libraries" / lw_path_str
        lw_dest.parent.mkdir(parents=True, exist_ok=True)
        
        if not lw_dest.exists():
            cb("Скачивание LaunchWrapper...", 50)
            try:
                r = requests.get(f"https://libraries.minecraft.net/{lw_path_str}", timeout=15)
                r.raise_for_status()
                with open(lw_dest, "wb") as f:
                    f.write(r.content)
            except Exception as e:
                print(f"Не удалось скачать launchwrapper: {e}")

        liteloader_json = {
            "id": version_id,
            "inheritsFrom": mc_version,
            "mainClass": "net.minecraft.launchwrapper.Launch",
            "arguments": {
                "game": ["--tweakClass", "com.mumfrey.liteloader.launch.LiteLoaderTweaker"]
            },
            "libraries": [
                {"name": f"com.mumfrey:liteloader:{loader_version}"},
                {"name": "net.minecraft:launchwrapper:1.12"}
            ]
        }
        
        with open(v_dir / f"{version_id}.json", "w", encoding="utf-8") as f:
            json.dump(liteloader_json, f, indent=2)
            
        cb("LiteLoader установлен", 100)
        return version_id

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
        merged["libraries"] = child_libs + parent_libs
        
        if "arguments" in child_json or "arguments" in parent_json:
            merged_args = {}
            for arg_type in ["game", "jvm"]:
                child_args = child_json.get("arguments", {}).get(arg_type, [])
                parent_args = parent_json.get("arguments", {}).get(arg_type, [])
                merged_args[arg_type] = child_args + parent_args
            merged["arguments"] = merged_args
            
        return merged