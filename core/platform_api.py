import requests
from pathlib import Path

MODRINTH_API = "https://api.modrinth.com/v2"
CURSEFORGE_API = "https://curseforge-proxy.ваш-аккаунт.workers.dev"
CURSEFORGE_GAME_ID = 432

class PlatformAPI:
    def __init__(self, curseforge_key: str = ""):
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "LuckyLauncher/1.0 (contact@example.com)"})

    def modrinth_search(self, query, project_type, game_version, loader=None, offset=0, limit=20):
        facets = [[f"project_type:{project_type}"]]
        if game_version: facets.append([f"versions:{game_version}"])
        if loader and project_type == "mod": facets.append([f"categories:{loader}"])
        params = {"query": query or "", "facets": str(facets).replace("'", '"'), "index": "relevance", "offset": offset, "limit": limit}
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

    def _cf_headers(self):
        return {"Accept": "application/json"}

    def _cf_class_id(self, project_type):
        return {"mod": 6, "resourcepack": 12, "shader": 6552}[project_type]

    def _cf_loader_type(self, loader):
        return {"forge": 1, "fabric": 4, "quilt": 5, "neoforge": 6}.get(loader)

    def curseforge_search(self, query, project_type, game_version, loader=None, offset=0, limit=20):
        params = {"gameId": CURSEFORGE_GAME_ID, "classId": self._cf_class_id(project_type), "searchFilter": query or "", "gameVersion": game_version or "", "index": offset, "pageSize": limit, "sortField": 2, "sortOrder": "desc"}
        lt = self._cf_loader_type(loader) if project_type == "mod" else None
        if lt: params["modLoaderType"] = lt
        r = self._session.get(f"{CURSEFORGE_API}/v1/mods/search", params=params, headers=self._cf_headers(), timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])

    def curseforge_files(self, mod_id, game_version=None, loader=None):
        params = {"pageSize": 50}
        if game_version: params["gameVersion"] = game_version
        lt = self._cf_loader_type(loader) if loader else None
        if lt: params["modLoaderType"] = lt
        r = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files", params=params, headers=self._cf_headers(), timeout=20)
        r.raise_for_status()
        return r.json().get("data", [])

    def curseforge_download(self, mod_id, file_id, dest_dir: Path, progress_cb=None):
        r = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files/{file_id}/download-url", headers=self._cf_headers(), timeout=20)
        r.raise_for_status()
        url = r.json().get("data")
        if not url: raise ValueError("Не удалось получить ссылку на скачивание")
        f_info = self._session.get(f"{CURSEFORGE_API}/v1/mods/{mod_id}/files/{file_id}", headers=self._cf_headers(), timeout=20).json().get("data", {})
        filename = f_info.get("fileName") or f"{file_id}.jar"
        return self._download(url, Path(dest_dir) / filename, progress_cb)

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