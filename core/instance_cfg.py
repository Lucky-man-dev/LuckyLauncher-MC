import io
from pathlib import Path
from configparser import ConfigParser


def write_instance_cfg(build_dir: Path, build_config: dict):
    cfg = ConfigParser()
    cfg.optionxform = str

    memory = build_config.get("memory", 2048)
    jvm_args = build_config.get("jvm_args", "")
    java_path = build_config.get("java_path", "")

    cfg["General"] = {
        "InstanceType": "OneSix",
        "name": build_config.get("name", build_dir.name),
        "iconKey": build_config.get("icon", "") or "default",
        "JavaPath": java_path,
        "JvmArgs": jvm_args,
        "MinMemAlloc": str(min(1024, memory)),
        "MaxMemAlloc": str(memory),
        "OverrideMemory": "true",
        "OverrideJavaArgs": "true" if jvm_args else "false",
        "OverrideJavaLocation": "true" if java_path else "false",
        "LaunchMaximized": "false",
        "MinecraftWinWidth": "854",
        "MinecraftWinHeight": "480",
        "lastTimePlayed": str(build_config.get("last_played", 0)),
        "totalTimePlayed": "0",
    }

    path = build_dir / "instance.cfg"
    buffer = io.StringIO()
    cfg.write(buffer)
    text = buffer.getvalue()
    try:
        if path.read_text(encoding="utf-8") == text:
            return path  # содержимое то же — не перезаписываем (BuildManager делает это при каждом своём создании)
    except Exception:
        pass
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path