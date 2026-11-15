"""Yggdrasil-аутентификация (Ely.by / LittleSkin / custom) и authlib-injector."""
import base64
import json
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests

try:
    import keyring
    import keyring.errors
    _HAS_KEYRING = True
except Exception:
    _HAS_KEYRING = False


SERVICES = {
    "ely.by": {
        "name": "Ely.by",
        "api": "https://authserver.ely.by/api",
        "injector": "https://authserver.ely.by/api/authlib-injector",
        "site": "https://ely.by",
        "register": "https://ely.by/register",
    },
    "littleskin": {
        "name": "LittleSkin",
        "api": "https://littleskin.cn/api/yggdrasil",
        "injector": "https://littleskin.cn/api/yggdrasil",
        "site": "https://littleskin.cn",
        "register": "https://littleskin.cn/auth/register",
    },
}

INJECTOR_RELEASES_URL = "https://api.github.com/repos/yushijinhun/authlib-injector/releases/latest"
KEYRING_SERVICE = "LuckyLauncher"


class YggdrasilError(RuntimeError):
    pass


class YggdrasilManager:
    def __init__(self, config, progress_cb=None):
        self.config = config
        self.app_dir = Path(config.app_dir)
        self.libraries_dir = self.app_dir / "libraries"
        self.libraries_dir.mkdir(parents=True, exist_ok=True)
        self.injector_path = self.libraries_dir / "authlib-injector.jar"
        self.progress_cb = progress_cb or (lambda msg, pct: None)
        self._session = requests.Session()
        self._memory_tokens = {}
        self._client_token = self._ensure_client_token()

    # ---------- client token ----------
    def _ensure_client_token(self):
        ct = self.config.get("client_token")
        if not ct:
            ct = str(uuid.uuid4())
            try:
                self.config.set("client_token", ct)
            except Exception:
                pass
        return ct

    # ---------- keyring ----------
    def _tk_key(self, api_url, username):
        host = urlparse(api_url).netloc or "unknown"
        return f"token:{host}:{username}"

    def _ct_key(self, api_url, username):
        host = urlparse(api_url).netloc or "unknown"
        return f"client:{host}:{username}"

    def _save_token(self, api_url, username, access_token, client_token):
        self._memory_tokens[(api_url, username)] = (access_token, client_token)
        if not _HAS_KEYRING:
            return
        try:
            keyring.set_password(KEYRING_SERVICE, self._tk_key(api_url, username), access_token)
            keyring.set_password(KEYRING_SERVICE, self._ct_key(api_url, username), client_token)
        except Exception:
            pass

    def _load_token(self, api_url, username):
        if _HAS_KEYRING:
            try:
                at = keyring.get_password(KEYRING_SERVICE, self._tk_key(api_url, username))
                ct = keyring.get_password(KEYRING_SERVICE, self._ct_key(api_url, username))
                if at:
                    return at, ct
            except Exception:
                pass
        return self._memory_tokens.get((api_url, username), (None, None))

    def _delete_token(self, api_url, username):
        self._memory_tokens.pop((api_url, username), None)
        if not _HAS_KEYRING:
            return
        for k in (self._tk_key(api_url, username), self._ct_key(api_url, username)):
            try:
                keyring.delete_password(KEYRING_SERVICE, k)
            except Exception:
                pass

    # ---------- Yggdrasil ----------
    def authenticate(self, api_url, username, password, totp=None):
        pwd = f"{password}:{totp}" if totp else password
        body = {
            "agent": {"name": "Minecraft", "version": 1},
            "username": username,
            "password": pwd,
            "clientToken": self._client_token,
            "requestUser": False,
        }
        try:
            r = self._session.post(f"{api_url.rstrip('/')}/authserver/authenticate", json=body, timeout=30)
        except Exception as e:
            raise YggdrasilError(f"Сетевая ошибка: {e}")
        if r.status_code == 403:
            raise YggdrasilError("Неверный логин, пароль или код 2FA.")
        if r.status_code == 400:
            raise YggdrasilError(self._err_text(r))
        if r.status_code != 200:
            raise YggdrasilError(self._err_text(r))
        data = r.json()
        sp = data.get("selectedProfile") or {}
        if not sp:
            raise YggdrasilError("У аккаунта нет игрового профиля Minecraft.")
        profile = {
            "name": sp.get("name") or username,
            "uuid": self._format_uuid(sp.get("id") or ""),
            "access_token": data.get("accessToken", ""),
            "client_token": data.get("clientToken", self._client_token),
        }
        self._save_token(api_url, profile["name"], profile["access_token"], profile["client_token"])
        return profile

    def refresh(self, api_url, access_token, client_token):
        body = {"accessToken": access_token, "clientToken": client_token}
        r = self._session.post(f"{api_url.rstrip('/')}/authserver/refresh", json=body, timeout=30)
        if r.status_code != 200:
            raise YggdrasilError(self._err_text(r))
        data = r.json()
        sp = data.get("selectedProfile") or {}
        return {
            "name": sp.get("name"),
            "uuid": self._format_uuid(sp.get("id") or ""),
            "access_token": data.get("accessToken", ""),
            "client_token": data.get("clientToken", client_token),
        }

    def validate(self, api_url, access_token, client_token):
        try:
            r = self._session.post(
                f"{api_url.rstrip('/')}/authserver/validate",
                json={"accessToken": access_token, "clientToken": client_token},
                timeout=30,
            )
        except Exception:
            return False
        return r.status_code == 204

    def get_profile(self, api_url, uuid_str):
        uuid_hex = (uuid_str or "").replace("-", "")
        try:
            r = self._session.get(
                f"{api_url.rstrip('/')}/sessionserver/session/minecraft/profile/{uuid_hex}",
                timeout=30,
            )
        except Exception:
            return None
        if r.status_code != 200:
            return None
        try:
            data = r.json()
        except Exception:
            return None
        skin_url, cape_url, model = self._parse_textures(data)
        return {
            "name": data.get("name", ""),
            "uuid": self._format_uuid(data.get("id", "")),
            "skin_url": skin_url,
            "cape_url": cape_url,
            "model": model,
        }

    # ---------- helpers ----------
    def _parse_textures(self, data):
        for prop in data.get("properties") or []:
            if prop.get("name") != "textures":
                continue
            try:
                decoded = json.loads(base64.b64decode(prop.get("value", "")).decode("utf-8"))
            except Exception:
                return None, None, "classic"
            textures = decoded.get("textures") or {}
            skin = textures.get("SKIN") or {}
            cape = textures.get("CAPE") or {}
            model = "slim" if skin.get("metadata", {}).get("model") == "slim" else "classic"
            return skin.get("url"), cape.get("url"), model
        return None, None, "classic"

    def _format_uuid(self, s):
        s = (s or "").replace("-", "")
        if len(s) != 32:
            return s
        return f"{s[0:8]}-{s[8:12]}-{s[12:16]}-{s[16:20]}-{s[20:32]}"

    def _err_text(self, r):
        try:
            data = r.json()
            msg = data.get("errorMessage") or data.get("error") or r.text
        except Exception:
            msg = r.text or f"HTTP {r.status_code}"
        return f"Сервер вернул ошибку: {msg}"

    # ---------- authlib-injector ----------
    def download_injector(self, force=False):
        custom = self.config.get("authlib_injector_path")
        if custom:
            p = Path(custom)
            if p.exists():
                return p
        if self.injector_path.exists() and not force:
            return self.injector_path
        self.progress_cb("Получение списка релизов authlib-injector...", 0)
        try:
            r = self._session.get(INJECTOR_RELEASES_URL, timeout=30)
            r.raise_for_status()
            data = r.json()
        except Exception as e:
            raise YggdrasilError(f"Не удалось получить информацию о authlib-injector: {e}")
        jar_url = None
        for asset in data.get("assets") or []:
            if (asset.get("name") or "").endswith(".jar"):
                jar_url = asset.get("browser_download_url")
                break
        if not jar_url:
            raise YggdrasilError("В последнем релизе authlib-injector не найден .jar")
        self.progress_cb("Скачивание authlib-injector...", 10)
        self._download_file(jar_url, self.injector_path)
        self.progress_cb("authlib-injector готов", 100)
        return self.injector_path

    def _download_file(self, url, path):
        r = self._session.get(url, timeout=60, stream=True)
        r.raise_for_status()
        tmp = path.with_suffix(path.suffix + ".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(65536):
                if chunk:
                    f.write(chunk)
        tmp.replace(path)

    # ---------- active account ----------
    def get_active(self):
        key = self.config.get("active_account")
        if not key:
            return None
        return (self.config.get("accounts") or {}).get(key)

    def ensure_valid_session(self):
        """Возвращает dict для запуска игры, либо None, если валидной сессии нет."""
        acc = self.get_active()
        if not acc:
            return None
        service = acc.get("service", "")
        api_url = acc.get("api_url") or SERVICES.get(service, {}).get("api")
        if not api_url:
            return None
        injector_url = SERVICES.get(service, {}).get("injector") or api_url
        username = acc.get("username", "")
        access_token, client_token = self._load_token(api_url, username)
        if not access_token:
            return None
        if not self.validate(api_url, access_token, client_token or self._client_token):
            try:
                refreshed = self.refresh(api_url, access_token, client_token or self._client_token)
                access_token = refreshed["access_token"]
                client_token = refreshed["client_token"]
                self._save_token(api_url, username, access_token, client_token)
            except Exception:
                return None
        return {
            "access_token": access_token,
            "client_token": client_token or self._client_token,
            "api_url": api_url,
            "injector_url": injector_url,
            "profile": {"name": username, "uuid": acc.get("uuid", "")},
        }

    def logout(self, service_key=None):
        key = service_key or self.config.get("active_account")
        accounts = dict(self.config.get("accounts") or {})
        acc = accounts.get(key)
        if acc:
            api_url = acc.get("api_url") or SERVICES.get(acc.get("service", ""), {}).get("api")
            self._delete_token(api_url, acc.get("username", ""))
            accounts.pop(key, None)
            self.config.set("accounts", accounts)
        if self.config.get("active_account") == key:
            self.config.set("active_account", None)