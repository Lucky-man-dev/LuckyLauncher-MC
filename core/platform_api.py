import json
import time
import requests
from pathlib import Path
from urllib.parse import quote

MODRINTH_API = "https://api.modrinth.com/v2"
CURSEFORGE_API = "https://api.curseforge.com"                    # официальный API — по ключу из настроек
CF_CATALOG_API = "https://api.cfwidget.com/minecraft/mc-mods"    # каталог без ключа (файлы и скачивание)
CF_CDN = "https://edge.forgecdn.net"
CURSEFORGE_GAME_ID = 432

# Загрузчик зашитых ключей не публикуется (см. .gitignore) — на свежем клоне его нет,
# и это не должно ломать импорт модуля
try:
    from core import builtin_secrets as _builtin_secrets
except ImportError:
    _builtin_secrets = None


def curseforge_api_key() -> str:
    """Ключ CurseForge: введённый пользователем, иначе зашитый в сборку (см. tools/build_secrets.py)."""
    try:
        from core.config import Config
        user_key = Config().get("curseforge_api_key") or ""
    except Exception:
        user_key = ""
    if user_key:
        return user_key
    return _builtin_secrets.builtin_curseforge_key() if _builtin_secrets is not None else ""


class PlatformAPI:
    def __init__(self, curseforge_key: str = ""):
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "LuckyLauncher/1.0 (contact@example.com)"})
        self._curseforge_key = curseforge_key

    def modrinth_search(self, query, project_type, game_version, loader=None, offset=0, limit=20):
        facets = [[f"project_type:{project_type}"]]
        if game_version: facets.append([f"versions:{game_version}"])
        if loader and project_type == "mod": facets.append([f"categories:{loader}"])
        params = {"query": query or "", "facets": json.dumps(facets), "index": "relevance", "offset": offset, "limit": limit}
        r = self._session.get(f"{MODRINTH_API}/search", params=params, timeout=20)
        r.raise_for_status()
        return r.json().get("hits", [])

    def modrinth_versions(self, project_id, game_version=None, loader=None):
        params = {}
        if game_version: params["game_versions"] = f'["{game_version}"]'
        if loader: params["loaders"] = f'["{loader}"]'
        r = self._session.get(f"{MODRINTH_API}/project/{project_id}/version", params=params, timeout=20)
        r.raise_for_status()
        return r.json()

    def modrinth_download(self, version_obj, dest_dir: Path, progress_cb=None):
        files = version_obj.get("files") or []
        if not files: raise ValueError("У версии нет файлов для скачивания")
        f = files[0]
        return self._download(f["url"], Path(dest_dir) / f.get("filename", "download.jar"), progress_cb)

    def _cf_key(self):
        if not self._curseforge_key:
            self._curseforge_key = curseforge_api_key()
        return self._curseforge_key

    def _cf_headers(self):
        return {"Accept": "application/json", **({"x-api-key": self._cf_key()} if self._cf_key() else {})}

    def _cf_class_id(self, project_type):
        return {"mod": 6, "resourcepack": 12, "shader": 6552}[project_type]

    def _cf_loader_type(self, loader):
        return {"forge": 1, "fabric": 4, "quilt": 5, "neoforge": 6}.get(loader)

    def curseforge_search(self, query, project_type, game_version, loader=None, offset=0, limit=20):
        if not self._cf_key():
            raise ValueError("Для поиска на CurseForge нужен API-ключ: укажите его в «Настройки». Скачивание по ссылке из импорта работает и без ключа")
        params = {"gameId": CURSEFORGE_GAME_ID, "classId": self._cf_class_id(project_type), "searchFilter": query or "", "index": offset, "pageSize": limit, "sortField": 2, "sortOrder": "desc"}
        if game_version: params["gameVersion"] = game_version
        lt = self._cf_loader_type(loader) if project_type == "mod" else None
        if lt: params["modLoaderType"] = lt
        r = self._session.get(f"{CURSEFORGE_API}/v1/mods/search", params=params, headers=self._cf_headers(), timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])

    def curseforge_files(self, mod_id, game_version=None, loader=None):
        if self._cf_key():
            params = {"pageSize": 50}
            if game_version: params["gameVersion"] = game_version
            lt = self._cf_loader_type(loader) if loader else None
            if lt: params["modLoaderType"] = lt
            r = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files", params=params, headers=self._cf_headers(), timeout=20)
            r.raise_for_status()
            return r.json().get("data", [])
        return self._cf_files_from_catalog(mod_id, game_version, loader)

    def _cf_files_from_catalog(self, mod_id, game_version=None, loader=None):
        """Без ключа: файлы проекта из каталога cfwidget, в формате официального API (насколько нужно диалогу)."""
        error = None
        for attempt in range(3):
            try:
                r = self._session.get(f"{CF_CATALOG_API}/{mod_id}", timeout=(10, 60))
                r.raise_for_status()
                data = r.json()
                if isinstance(data, dict) and isinstance(data.get("files"), list):
                    files = data["files"]
                    if loader:
                        want = {"forge": "Forge", "fabric": "Fabric", "quilt": "Quilt", "neoforge": "NeoForge"}.get(loader)
                        if want: files = [f for f in files if want in (f.get("versions") or [])]
                    if game_version:
                        files = [f for f in files if game_version in (f.get("versions") or [])]
                    files.sort(key=lambda f: f.get("id") or 0, reverse=True)
                    return [{"id": f.get("id"), "fileName": f.get("name"), "displayName": f.get("display") or f.get("name"), "gameVersions": f.get("versions") or []} for f in files[:50]]
                error = (data.get("error") or data.get("message")) if isinstance(data, dict) else "неожиданный ответ каталога"
            except Exception as e:
                if isinstance(e, requests.HTTPError) and e.response is not None and e.response.status_code == 404:
                    raise ValueError(f"Проект {mod_id} не найден на CurseForge") from None
                error = e
            time.sleep(2 + 3 * attempt)
        raise ValueError(f"Не удалось получить файлы проекта {mod_id} из каталога CurseForge: {error}")

    def curseforge_download(self, mod_id, file_id, dest_dir: Path, progress_cb=None):
        name, url = None, None
        if self._cf_key():
            try:
                r = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files/{file_id}/download-url", headers=self._cf_headers(), timeout=20)
                r.raise_for_status()
                url = r.json().get("data")
            except Exception:
                url = None
            try:
                f_info = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files/{file_id}", headers=self._cf_headers(), timeout=20).json().get("data") or {}
                name = f_info.get("fileName")
            except Exception:
                name = None
        if not (name and url):
            # Без ключа (или без ссылки в ответе): имя из каталога, файл качается с CDN CurseForge
            name = name or self._cf_catalog_file_name(mod_id, file_id)
            url = url or f"{CF_CDN}/files/{file_id // 1000}/{file_id % 1000}/{quote(name)}"
        return self._download(url, Path(dest_dir) / Path(name).name, progress_cb)

    def _cf_catalog_file_name(self, mod_id, file_id):
        error = None
        for attempt in range(3):
            try:
                r = self._session.get(f"{CF_CATALOG_API}/{mod_id}", timeout=(10, 60))
                r.raise_for_status()
                data = r.json()
                if isinstance(data, dict) and isinstance(data.get("files"), list):
                    name = next((f.get("name") for f in data["files"] if f.get("id") == file_id), None)
                    if name: return name
                    raise ValueError(f"В каталоге CurseForge нет файла {file_id} проекта {mod_id}")
                error = (data.get("error") or data.get("message")) if isinstance(data, dict) else "неожиданный ответ каталога"
            except ValueError:
                raise
            except Exception as e:
                error = e
            time.sleep(2 + 3 * attempt)
        raise ValueError(f"Не удалось получить имя файла {file_id} проекта {mod_id}: {error}")

    def _download(self, url, dest: Path, progress_cb=None):
        dest.parent.mkdir(parents=True, exist_ok=True)
        with self._session.get(url, stream=True, timeout=60) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0) or 0)
            done = 0
            with open(dest, "wb") as f:
                for chunk in r.iter_content(65536):
                    f.write(chunk)
                    done += len(chunk)
                    if progress_cb: progress_cb(done, total)
        return dest