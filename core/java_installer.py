# core/java_installer.py

import os
import platform
import tarfile
import zipfile
from pathlib import Path

import requests

from core.config import Config

ADOPTIUM_FEATURE_RELEASES = "https://api.adoptium.net/v3/assets/feature_releases/{version}/ga?architecture={arch}&image_type=jre&os={os}&page_size=1"
ADOPTIUM_ASSETS_LATEST = "https://api.adoptium.net/v3/assets/latest/{version}/hotspot?image_type=jre&os={os}&architecture={arch}&vendor=adoptium"
ADOPTIUM_AVAILABLE_URL = "https://api.adoptium.net/v3/info/available_releases"

# Прямые ссылки Azul Zulu (резервный источник для архивных версий)
ZULU_DOWNLOAD_BASE = "https://cdn.azul.com/zulu/bin/"


def _get_os_arch():
    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "windows":
        os_name = "windows"
        arch = "x64" if "64" in machine else "x86"
    elif system == "darwin":
        os_name = "mac"
        arch = "aarch64" if machine in ("arm64", "aarch64") else "x64"
    else:
        os_name = "linux"
        arch = "aarch64" if machine in ("aarch64", "arm64") else "x64"
    return os_name, arch


def get_java_home(major_version: int) -> Path:
    return Config().app_dir / "java" / str(major_version)


def find_java_executable(major_version: int):
    java_home = get_java_home(major_version)
    if not java_home.exists():
        return None
    exe_name = "java.exe" if platform.system() == "Windows" else "java"
    for root, dirs, files in os.walk(java_home):
        if exe_name in files and Path(root).name == "bin":
            return str(Path(root) / exe_name)
    return None


def get_available_java_versions() -> list[int]:
    try:
        r = requests.get(ADOPTIUM_AVAILABLE_URL, timeout=10)
        r.raise_for_status()
        return sorted([int(v) for v in r.json().get("available_releases", [])])
    except Exception:
        return []


def _fetch_from_adoptium(major_version: int, os_name: str, arch: str) -> str | None:
    """Поиск JRE на официальном API Adoptium."""
    headers = {"User-Agent": "LuckyLauncher/1.0"}
    
    # 1. Поиск в архивах feature_releases
    url_archive = ADOPTIUM_FEATURE_RELEASES.format(version=major_version, arch=arch, os=os_name)
    try:
        r = requests.get(url_archive, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and data:
                for binary in data[0].get("binaries", []):
                    if binary.get("image_type") == "jre" and binary.get("os") == os_name:
                        link = binary.get("package", {}).get("link")
                        if link:
                            return link
    except Exception:
        pass

    # 2. Проверка в assets/latest (для действующих LTS)
    url_latest = ADOPTIUM_ASSETS_LATEST.format(version=major_version, os=os_name, arch=arch)
    try:
        r = requests.get(url_latest, headers=headers, timeout=10)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and data:
                for binary in data[0].get("binaries", []):
                    if binary.get("image_type") == "jre" and binary.get("os") == os_name:
                        link = binary.get("package", {}).get("link")
                        if link:
                            return link
    except Exception:
        pass

    return None


def _fetch_from_zulu(major_version: int, os_name: str, arch: str) -> str | None:
    """Поиск JRE в архивах Azul Zulu (для снятых с поддержки версий, например Java 16)."""
    if os_name != "windows":
        return None

    # Известные финальные сборки для архивных версий Java (Windows x64)
    zulu_known_releases = {
        16: "zulu16.32.15-ca-jre16.0.2-win_x64.zip",
        # При необходимости сюда можно добавить другие архивные версии
    }

    filename = zulu_known_releases.get(major_version)
    if filename:
        return ZULU_DOWNLOAD_BASE + filename

    return None


def _fetch_download_url(major_version: int, os_name: str, arch: str) -> str | None:
    """Возвращает ссылку на скачивание JRE (сначала Adoptium, затем резервный источник)."""
    url = _fetch_from_adoptium(major_version, os_name, arch)
    if url:
        return url

    # Если в Adoptium нет (например, Java 16), пробуем загрузить из архива Azul Zulu
    return _fetch_from_zulu(major_version, os_name, arch)


def resolve_java_version(requested_major: int) -> int:
    os_name, arch = _get_os_arch()
    
    # Если удалось найти ссылку на точную версию (в Adoptium или Zulu) — используем её
    if _fetch_download_url(requested_major, os_name, arch):
        return requested_major

    # Если точной версии нет нигде, ищем ближайшую из поддерживаемых LTS
    available = get_available_java_versions()
    if not available:
        return requested_major

    closest = min(available, key=lambda x: abs(x - requested_major))
    return closest


def install_java(major_version: int, progress_cb=None) -> str:
    cb = progress_cb or (lambda msg, pct: None)
    
    actual_major = resolve_java_version(major_version)
    if actual_major != major_version:
        cb(f"Java {major_version} недоступна. Используем Java {actual_major}...", 0)
    else:
        cb(f"Подготовка Java {major_version}...", 0)
    
    existing = find_java_executable(actual_major)
    if existing:
        return existing

    os_name, arch = _get_os_arch()
    url = _fetch_download_url(actual_major, os_name, arch)

    if not url:
        raise RuntimeError(f"Не удалось найти JRE дистрибутив для Java {actual_major}")

    dest_dir = get_java_home(actual_major)
    dest_dir.mkdir(parents=True, exist_ok=True)

    cb(f"Скачивание Java {actual_major}...", 0)

    tmp_file = dest_dir / f"java-{actual_major}.tmp"
    try:
        with requests.get(url, stream=True, timeout=120) as r:
            r.raise_for_status()
            total = int(r.headers.get("Content-Length", 0))
            downloaded = 0
            with open(tmp_file, "wb") as f:
                for chunk in r.iter_content(chunk_size=1024 * 1024):
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)
                    if total:
                        pct = int(downloaded / total * 80)
                        cb(f"Скачивание Java {actual_major}... {downloaded // (1024 * 1024)} МБ", pct)

        cb(f"Распаковка Java {actual_major}...", 85)

        if zipfile.is_zipfile(tmp_file):
            with zipfile.ZipFile(tmp_file, "r") as zf:
                zf.extractall(dest_dir)
        elif tarfile.is_tarfile(tmp_file):
            with tarfile.open(tmp_file, "r:*") as tf:
                tf.extractall(dest_dir)
        else:
            raise RuntimeError("Неизвестный формат архива Java")
    finally:
        if tmp_file.exists():
            tmp_file.unlink()

    cb(f"Java {actual_major} установлена", 100)
    exe = find_java_executable(actual_major)
    if not exe:
        raise RuntimeError(f"Java {actual_major} распакована, но исполняемый файл не найден")
    return exe