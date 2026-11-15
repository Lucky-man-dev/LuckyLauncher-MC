import json
import zipfile
import re
from pathlib import Path

class ExportManager:
    def __init__(self, build_manager):
        self.bm = build_manager

    def export(self, name, fmt, output_path, progress_cb=None):
        if fmt == "lucky": return self._export_lucky(name, output_path, progress_cb)
        if fmt == "prism": return self._export_prism(name, output_path, progress_cb)
        if fmt == "modrinth": return self._export_modrinth(name, output_path, progress_cb)
        if fmt == "curseforge": return self._export_curseforge(name, output_path, progress_cb)
        raise ValueError(f"Неизвестный формат: {fmt}")

    def _build(self, name):
        b = self.bm.get_build(name)
        if not b: raise ValueError("Сборка не найдена")
        bdir = self.bm.get_build_dir(name)
        game_dir = Path(b.get("game_dir") or (bdir / "minecraft"))
        return b, bdir, game_dir

    def _detect_loader_version(self, build, game_dir):
        if build.get("loader_version"): return build["loader_version"]
        log = game_dir / "logs" / "latest.log"
        if not log.is_file(): return ""
        try: text = log.read_text(encoding="utf-8", errors="replace")
        except Exception: return ""
        loader = build.get("loader", "vanilla")
        patterns = {"fabric": r"Fabric Loader\s+([\d.]+)", "forge": r"Forge mod loading, version ([\d.]+)", "neoforge": r"NeoForge version ([\d.]+)"}
        if loader in patterns:
            m = re.search(patterns[loader], text)
            if m: return m.group(1)
        return ""

    def _zip_dir(self, zf, src: Path, arc_prefix=""):
        src = Path(src)
        if not src.exists(): return
        for item in src.rglob("*"):
            if item.is_file():
                zf.write(item, f"{arc_prefix}{item.relative_to(src)}".replace("\\", "/"))

    def _export_lucky(self, name, output_path, progress_cb=None):
        if progress_cb: progress_cb("Упаковка Lucky...")
        _, bdir, _ = self._build(name)
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            for item in bdir.rglob("*"):
                if item.is_file(): zf.write(item, f"luckylauncher/{item.relative_to(bdir)}")

    def _export_prism(self, name, output_path, progress_cb=None):
        if progress_cb: progress_cb("Упаковка Prism...")
        b, bdir, game_dir = self._build(name)
        loader = b.get("loader", "vanilla")
        loader_ver = self._detect_loader_version(b, game_dir)
        components = [{"uid": "net.minecraft", "version": b.get("version", "1.21.1"), "important": True}]
        if loader == "fabric": components.append({"uid": "net.fabricmc.fabric-loader", "version": loader_ver or "0.15.0"})
        elif loader == "forge": components.append({"uid": "net.minecraftforge", "version": loader_ver or "47.2.0"})
        elif loader == "neoforge": components.append({"uid": "net.neoforged", "version": loader_ver or "21.0.0"})
        mmc_pack = {"formatVersion": 1, "components": components}
        instance_cfg = f"InstanceType=OneSix\nname={b.get('name', name)}\n"
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("mmc-pack.json", json.dumps(mmc_pack, indent=2, ensure_ascii=False))
            zf.writestr("instance.cfg", instance_cfg)
            self._zip_dir(zf, game_dir, arc_prefix=".minecraft/")

    def _export_modrinth(self, name, output_path, progress_cb=None):
        if progress_cb: progress_cb("Упаковка Modrinth...")
        b, bdir, game_dir = self._build(name)
        loader = b.get("loader", "vanilla")
        loader_ver = self._detect_loader_version(b, game_dir)
        deps = {"minecraft": b.get("version", "1.21.1")}
        if loader == "fabric": deps["fabric-loader"] = loader_ver or "0.15.0"
        elif loader == "quilt": deps["quilt-loader"] = loader_ver or "0.22.0"
        elif loader == "forge": deps["forge"] = loader_ver or "47.2.0"
        elif loader == "neoforge": deps["neoforge"] = loader_ver or "21.0.0"
        index = {"formatVersion": 1, "game": "minecraft", "versionId": "1.0.0", "name": b.get("name", name), "files": [], "dependencies": deps}
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("modrinth.index.json", json.dumps(index, indent=2, ensure_ascii=False))
            self._zip_dir(zf, game_dir, arc_prefix="overrides/")

    def _export_curseforge(self, name, output_path, progress_cb=None):
        if progress_cb: progress_cb("Упаковка CurseForge...")
        b, bdir, game_dir = self._build(name)
        loader = b.get("loader", "vanilla")
        loader_ver = self._detect_loader_version(b, game_dir)
        loaders = []
        if loader == "forge": loaders.append({"id": f"forge-{loader_ver or '47.2.0'}", "primary": True})
        elif loader == "neoforge": loaders.append({"id": f"neoforge-{loader_ver or '21.0.0'}", "primary": True})
        elif loader == "fabric": loaders.append({"id": f"fabric-{loader_ver or '0.15.0'}", "primary": True})
        manifest = {"minecraft": {"version": b.get("version", "1.21.1"), "modLoaders": loaders}, "manifestType": "minecraftModpack", "manifestVersion": 1, "name": b.get("name", name), "version": "1.0.0", "author": "LuckyLauncher", "files": []}
        with zipfile.ZipFile(output_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))
            self._zip_dir(zf, game_dir, arc_prefix="overrides/")