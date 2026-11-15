from pathlib import Path
from core.config import Config


def get_logs_dir() -> Path:
    d = Config().app_dir / "logs"
    d.mkdir(parents=True, exist_ok=True)
    return d


def get_launcher_log(name: str) -> Path:
    return get_logs_dir() / name


def get_game_log(version: str) -> Path:
    return get_logs_dir() / f"latest_game_{version}.log"