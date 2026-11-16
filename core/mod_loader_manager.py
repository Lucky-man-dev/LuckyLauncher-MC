import os
import json
import subprocess
import shutil
import zipfile
import requests
from pathlib import Path
from pypdl import Pypdl
from core.i18n import I18n
from core.log_paths import get_launcher_log


class ModLoaderManager:
    def __init__(self, version_manager, java_manager):
        self.vm = version_manager
        self.jm = java_manager
        self.game_dir = self.vm.game_dir
        self.versions_dir = self.vm.versions_dir
        
        self.FABRIC_API = "https://meta.fabricmc.net/v2/versions/loader"
        self.QUILT_API = "https://meta.quiltmc.org/v3/versions/loader"
        self.FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
        self.NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"
        self.LITELOADER_URL = "https://dl.liteloader.com/versions/versions.json"

    def get_available_loader_versions(self, mc_version, loader_type):
        import re
        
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
                    "1.12.2": ["1.12.2-SNAPSHOT"],
                    "1.12.1": ["1.12.1-SNAPSHOT"],
                    "1.12": ["1.12-SNAPSHOT"],
                    "1.11.2": ["1.11.2-SNAPSHOT"],
                    "1.10.2": ["1.10.2"],
                    "1.9.4": ["1.9.4"],
                    "1.8.9": ["1.8.9"],
                    "1.8": ["1.8"],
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
                url = "https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml"
                r = session.get(url, headers=headers, timeout=10)
                if r.status_code == 200:
                    versions = re.findall(r"<version>([^<]+)</version>", r.text)
                    parts = mc_version.split(".")
                    if len(parts) >= 2:
                        prefix = f"{parts[1]}.{parts[2] if len(parts) > 2 else '0'}."
                        matching = [v for v in versions if v.startswith(prefix)]
                        return sorted(matching, reverse=True)
                        
        except Exception as e:
            print(f"[ERROR] Не удалось получить версии {loader_type}: {e}")
            
        return []

    def install_loader(self, mc_version, loader_type, loader_version=None, progress_cb=None):
        cb = progress_cb or (lambda msg, pct: None)
        
        if loader_type == "fabric":
            return self._install_fabric_like(mc_version, loader_version, "fabric", cb)
        elif loader_type == "quilt":
            return self._install_fabric_like(mc_version, loader_version, "quilt", cb)
        elif loader_type == "forge":
            return self._install_installer_based(mc_version, loader_version, "forge", cb)
        elif loader_type == "neoforge":
            return self._install_installer_based(mc_version, loader_version, "neoforge", cb)
        elif loader_type == "liteloader":
            return self._install_liteloader(mc_version, loader_version, cb)
        else:
            raise ValueError(f"Неизвестный загрузчик: {loader_type}")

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
        cb(f"Поиск {loader_name.capitalize()}...", 5)
        
        if loader_name == "forge":
            if not loader_version:
                raise ValueError("Для Forge необходимо указать версию загрузчика")
            expected_id = f"{mc_version}-{loader_name}-{loader_version}"
            url_official = f"{self.FORGE_MAVEN}/{mc_version}-{loader_version}/forge-{mc_version}-{loader_version}-installer.jar"
            url_mirror = f"https://bmclapi2.bangbang93.com/maven/net/minecraftforge/forge/{mc_version}-{loader_version}/forge-{mc_version}-{loader_version}-installer.jar"
        else:
            if not loader_version:
                raise ValueError("Для NeoForge необходимо указать версию загрузчика")
            expected_id = f"{loader_name}-{loader_version}"  # NeoForge: "neoforge-21.1.264"
            url_official = f"{self.NEOFORGE_MAVEN}/{loader_version}/neoforge-{loader_version}-installer.jar"
            url_mirror = f"https://bmclapi2.bangbang93.com/maven/net/neoforged/neoforge/{loader_version}/neoforge-{loader_version}-installer.jar"

        # --- ПРОВЕРКА: уже установлен? ---
        v_dir = self.versions_dir / expected_id
        if (v_dir / f"{expected_id}.json").exists():
            cb(f"{loader_name.capitalize()} {loader_version} уже установлен", 100)
            return expected_id

        # Если по точному expected_id нет, ищем по содержимому (на случай старых установок)
        if self.versions_dir.exists():
            for d in self.versions_dir.iterdir():
                if d.is_dir() and loader_name in d.name.lower():
                    json_file = d / f"{d.name}.json"
                    if json_file.exists():
                        try:
                            with open(json_file, "r", encoding="utf-8") as f:
                                data = json.load(f)
                                if data.get("inheritsFrom") == mc_version:
                                    # Нашли папку с правильным inheritsFrom
                                    cb(f"{loader_name.capitalize()} {loader_version} уже установлен", 100)
                                    return d.name
                        except Exception:
                            pass

        # --- Скачивание и запуск инсталлятора ---
        installer_path = self.game_dir / f"{loader_name}-installer.jar"
        cb(f"Скачивание инсталлятора {loader_name.capitalize()}...", 10)

        try:
            dl = Pypdl(max_concurrent=1)
            dl.start(
                url=url_official,
                file_path=str(installer_path),
                segments=5,
                retries=2,
                mirrors=[url_mirror],
                overwrite=True
            )
            cb("Инсталлятор успешно скачан", 20)
        except Exception as e:
            raise RuntimeError(f"Не удалось скачать инсталлятор {loader_name}: {e}")

        profiles_file = self.game_dir / "launcher_profiles.json"
        if not profiles_file.exists():
            with open(profiles_file, "w", encoding="utf-8") as f:
                json.dump({"profiles": {}}, f)

        self._pre_download_libraries(installer_path, cb)

        cb(f"Установка {loader_name.capitalize()} (запуск инсталлятора)...", 40)
        java = self.jm.get_java_for_minecraft(mc_version, progress_cb=cb)
        if not java:
            raise RuntimeError("Java не найдена для запуска инсталлятора")

        print(f"[INSTALLER] Используем Java: {java}")
        args = [java, "-jar", str(installer_path), "--installClient", str(self.game_dir)]
        installer_log = get_launcher_log(f"{loader_name}_installer_output.log")

        try:
            with open(installer_log, "w", encoding="utf-8") as log_file:
                process = subprocess.Popen(
                    args,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    cwd=str(self.game_dir)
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

        # --- Финальный поиск после установки ---
        if (self.versions_dir / expected_id / f"{expected_id}.json").exists():
            cb(f"{loader_name.capitalize()} {loader_version} установлен", 100)
            return expected_id

        if self.versions_dir.exists():
            for d in self.versions_dir.iterdir():
                if d.is_dir() and loader_name in d.name.lower():
                    json_file = d / f"{d.name}.json"
                    if json_file.exists():
                        try:
                            with open(json_file, "r", encoding="utf-8") as f:
                                data = json.load(f)
                                if data.get("inheritsFrom") == mc_version:
                                    cb(f"{loader_name.capitalize()} {loader_version} установлен", 100)
                                    return d.name
                        except Exception:
                            pass

        raise RuntimeError(f"Не удалось найти папку установленной версии {loader_name} для Minecraft {mc_version}")

    def _pre_download_libraries(self, installer_path, cb):
        cb("Предварительное скачивание библиотек...", 25)
        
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
                                official_url = f"https://maven.neoforged.net/releases/{path_str}"
                            elif "minecraftforge" in group:
                                official_url = f"https://maven.minecraftforge.net/{path_str}"
                            else:
                                official_url = f"https://libraries.minecraft.net/{path_str}"
                                
                    if not path_str or not official_url:
                        continue
                        
                    dest = self.game_dir / "libraries" / path_str
                    if dest.exists(): continue
                    
                    mirror_url = official_url
                    if "maven.neoforged.net" in official_url:
                        mirror_url = official_url.replace("maven.neoforged.net/releases", "bmclapi2.bangbang93.com/maven")
                    elif "maven.minecraftforge.net" in official_url:
                        mirror_url = official_url.replace("maven.minecraftforge.net", "bmclapi2.bangbang93.com/maven")
                        
                    success = False
                    try:
                        r = requests.get(official_url, stream=True, timeout=10)
                        r.raise_for_status()
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        with open(dest, "wb") as f:
                            for chunk in r.iter_content(chunk_size=8192):
                                f.write(chunk)
                        success = True
                    except Exception:
                        pass
                        
                    if not success:
                        try:
                            dl = Pypdl(max_concurrent=1)
                            dl.start(url=mirror_url, file_path=str(dest), segments=3, retries=2, overwrite=True)
                        except Exception as e:
                            print(f"Не удалось скачать {path_str} ни с оф. сервера, ни с зеркала: {e}")
                            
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
                {
                    "name": f"com.mumfrey:liteloader:{loader_version}",
                },
                {
                    "name": "net.minecraft:launchwrapper:1.12",
                }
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