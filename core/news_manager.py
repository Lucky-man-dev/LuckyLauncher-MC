"""Загрузка и кэширование новостей: свои (JSON-файл владельца) + Minecraft.net (RSS)."""
import json
import time
import html
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

NEWS_RSS_URL = "https://www.minecraft.net/en-us/feeds/community-content/rss"
# Ссылка на news.json владельца лаунчера (raw GitHub или свой сайт, формат — examples/news.example.json).
# Когда появится сайт — замените адрес здесь одной строкой и пересоберите;
# временно адрес можно задать в настройках (ключ news_feed_url) без пересборки.
OWNER_NEWS_URL = ""
CACHE_TTL = 30 * 60  # 30 минут
MAX_ITEMS = 25
OWNER_MAX_ITEMS = 50


class NewsManager:
    def __init__(self, app_dir: Path):
        self.app_dir = Path(app_dir)
        self.cache_file = self.app_dir / "news_cache.json"
        self._session = requests.Session()
        self._session.headers.update({"User-Agent": "LuckyLauncher/1.0"})

    def get_news(self, force=False):
        """Возвращает (list[dict], from_cache: bool, error: str|None).
        Свои новости (source="launcher") идут в начале списка, ниже — RSS Minecraft.
        Кэш свежее CACHE_TTL — отдаём сразу. Иначе — пробуем обновить оба источника;
        обновить не удалось ни один — отдаём кэш и сообщаем об ошибке.
        """
        cached = self._load_cache()
        now = time.time()

        if cached and not force:
            age = now - cached.get("timestamp", 0)
            if age < CACHE_TTL:
                return self._items_from_cache(cached), True, None

        errors = []
        owner_items, rss_items = [], []
        try:
            owner_items = self._fetch_owner_news()
        except Exception as e:
            errors.append(f"свои новости: {e}")
        try:
            rss_items = self._fetch_rss()
        except Exception as e:
            errors.append(f"RSS Minecraft: {e}")

        if not owner_items and not rss_items:
            error = "; ".join(errors) or "нет доступа к источникам новостей"
            if cached:
                return self._items_from_cache(cached), True, error
            return [], False, error

        if errors:
            print(f"[News] часть источников недоступна: {'; '.join(errors)}")
        items = self._merge(owner_items, rss_items)
        self._save_cache(owner_items, rss_items, now)
        return items, False, None

    @staticmethod
    def _merge(owner_items, rss_items):
        return list(owner_items) + list(rss_items)

    def _items_from_cache(self, cached):
        owner = cached.get("owner_items")
        rss = cached.get("items")
        return self._merge(owner if isinstance(owner, list) else [], rss if isinstance(rss, list) else [])

    def _owner_news_url(self):
        try:
            from core.config import Config
            url = (Config().get("news_feed_url") or "").strip()
        except Exception:
            url = ""
        return url or OWNER_NEWS_URL

    def _fetch_owner_news(self):
        """Свои новости владельца из news.json; любой сбой даёт [] и не рвёт остальную ленту."""
        url = self._owner_news_url()
        if not url:
            return []
        r = self._session.get(url, timeout=(10, 20))
        r.raise_for_status()
        data = r.json()
        entries = data.get("news", []) if isinstance(data, dict) else []
        if not isinstance(entries, list):
            raise ValueError('поле "news" должно быть списком')
        items = []
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            title = entry.get("title")
            if not isinstance(title, str) or not title.strip():
                continue  # новости без заголовка пропускаем
            def _field(name):
                value = entry.get(name)
                return value.strip() if isinstance(value, str) else ""
            items.append({
                "title": title.strip(),
                "date": _field("date"),
                "description": _field("text"),
                "link": _field("link"),
                "source": "launcher",
            })
            if len(items) >= OWNER_MAX_ITEMS:
                break
        items.sort(key=lambda it: it["date"], reverse=True)
        return items

    def _fetch_rss(self):
        r = self._session.get(NEWS_RSS_URL, timeout=15)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        items = []
        for item in root.iter("item"):
            title = (item.findtext("title") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            desc_raw = item.findtext("description") or ""
            desc = self._clean_html(desc_raw)

            # link может быть <link>текст</link> или <a10:link href="..."/>
            link = ""
            for child in item:
                tag = child.tag.split("}")[-1]  # убираем namespace, если есть
                if tag == "link":
                    link = (child.text or "").strip() or (child.get("href") or "").strip()
                    if link:
                        break
            # фоллбэк: ищем по локальному имени
            if not link:
                for el in item.iter():
                    if el.tag.split("}")[-1] == "link":
                        link = (el.text or "").strip() or (el.get("href") or "").strip()
                        if link:
                            break

            if not title or not link:
                continue

            items.append({
                "title": html.unescape(title),
                "link": link,
                "date": pub_date,
                "description": desc,
            })
            if len(items) >= MAX_ITEMS:
                break
        return items

    @staticmethod
    def _clean_html(text):
        # Убираем теги
        text = re.sub(r"<[^>]+>", " ", text)
        # Схлопываем пробелы
        text = re.sub(r"\s+", " ", text).strip()
        return html.unescape(text)

    def _load_cache(self):
        if not self.cache_file.is_file():
            return None
        try:
            with open(self.cache_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("items"), list):
                return data
        except Exception:
            pass
        return None

    def _save_cache(self, owner_items, rss_items, timestamp):
        try:
            self.app_dir.mkdir(parents=True, exist_ok=True)
            with open(self.cache_file, "w", encoding="utf-8") as f:
                json.dump({"timestamp": timestamp, "items": rss_items, "owner_items": owner_items}, f, ensure_ascii=False, indent=2)
        except Exception:
            pass