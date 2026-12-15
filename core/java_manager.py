import os
import json
import shutil
import subprocess
import re
from pathlib import Path

from core.java_installer import install_java, find_java_executable, resolve_java_version


class JavaManager:
    def __init__(self):
        self._cache = None

    def refresh(self):
        self._cache = None
        return self.find_java_installations()

    def find_java_installations(self):
        if self._cache is not None:
            return self._cache
        found = []

        jh = os.environ.get("JAVA_HOME")
        if jh:
            for exe in ("bin/java.exe", "bin/java"):
                p = Path(jh) / exe
                if p.exists():
                    found.append(str(p))
                    break

        p = shutil.which("java")
        if p:
            found.append(p)

        bases = [
            r"C:\Program Files\Java",
            r"C:\Program Files (x86)\Java",
            r"C:\Program Files\Eclipse Adoptium",
            r"C:\Program Files\Microsoft",
            r"C:\Program Files\Amazon Corretto",
            r"C:\Program Files\Zulu",
            r"C:\Program Files\BellSoft",
            r"C:\Program Files\Semeru",
            r"C:\Program Files\OpenJDK",
            r"C:\Program Files\GraalVM",
            r"C:\Program Files (x86)\Eclipse Adoptium",
            "/usr/lib/jvm",
            "/Library/Java/JavaVirtualMachines",
        ]
        
        user_home = Path.home()
        bases.extend([
            user_home / "AppData" / "Local" / "Programs" / "Eclipse Adoptium",
            user_home / "AppData" / "Local" / "Programs" / "Microsoft" / "jdk",
            user_home / ".jdks",
        ])

        for base in bases:
            bp = Path(base)
            if not bp.exists():
                continue
            for sub in bp.iterdir():
                if not sub.is_dir():
                    continue
                for cand in ("bin/java.exe", "bin/java", "Contents/Home/bin/java"):
                    p = sub / cand
                    if p.exists():
                        found.append(str(p))

        try:
            import winreg
            root = winreg.HKEY_LOCAL_MACHINE
            for subkey in (r"SOFTWARE\JavaSoft\Java Runtime Environment",
                           r"SOFTWARE\JavaSoft\JDK",
                           r"SOFTWARE\JavaSoft\JRE"):
                try:
                    key = winreg.OpenKey(root, subkey)
                    n = winreg.QueryInfoKey(key)[0]
                    for i in range(n):
                        ver = winreg.EnumKey(key, i)
                        k2 = winreg.OpenKey(key, ver)
                        try:
                            hp, _ = winreg.QueryValueEx(k2, "JavaHome")
                            p = Path(hp) / "bin" / "java.exe"
                            if p.exists():
                                found.append(str(p))
                        except OSError:
                            pass
                except OSError:
                    continue
        except ImportError:
            pass

        try:
            from core.config import Config
            managed_dir = Config().app_dir / "java"
            if managed_dir.exists():
                for sub in managed_dir.iterdir():
                    if sub.is_dir() and sub.name.isdigit():
                        exe = find_java_executable(int(sub.name))
                        if exe:
                            found.append(exe)
        except Exception:
            pass

        uniq = []
        for p in found:
            if p not in uniq:
                uniq.append(p)

        result = []
        for p in uniq:
            info = self._probe(p)
            if info:
                result.append(info)
                
        result.sort(key=lambda x: x.get("major", 0), reverse=True)
        
        self._cache = result
        return result

    def _probe(self, path):
        try:
            out = subprocess.run([path, "-version"],
                                 capture_output=True, text=True, timeout=10)
            text = (out.stderr or "") + (out.stdout or "")
            m = re.search(r'version "([^"]+)"', text)
            if not m:
                return None
            version = m.group(1)
            major = version.split(".")[0]
            if major == "1":
                parts = version.split(".")
                if len(parts) > 1:
                    major = parts[1]
            return {
                "path": path,
                "version": version,
                "major": int(major) if major.isdigit() else 0,
                "raw": text.strip(),
            }
        except Exception:
            return None

    def _major_from_version_json(self, mc_version: str):
        """Требуемая Java из JSON самой версии (javaVersion.majorVersion) — для снапшотов и новых версий
        там всегда актуально. Профиль загрузчика наследует ванильную версию через inheritsFrom. Нет JSON — None."""
        if not isinstance(mc_version, str) or Path(mc_version).name != mc_version:
            return None
        try:
            from core.config import Config
            versions_dir = Config().game_dir / "versions"
            path = versions_dir / mc_version / f"{mc_version}.json"
            data = json.loads(path.read_text(encoding="utf-8"))
            for _ in range(5):
                java_version = data.get("javaVersion")
                major = java_version.get("majorVersion") if isinstance(java_version, dict) else None
                if isinstance(major, int) and major > 0:
                    return major
                parent = data.get("inheritsFrom")
                if not isinstance(parent, str) or not parent:
                    break
                data = json.loads((versions_dir / parent / f"{parent}.json").read_text(encoding="utf-8"))
        except Exception:
            pass
        return None

    def _required_major(self, mc_version: str) -> int:
        from_json = self._major_from_version_json(mc_version)
        if from_json:
            return from_json
        try:
            clean_ver = mc_version.split("-")[0].strip()
            parts = clean_ver.split(".")
            
            if clean_ver.startswith("26.") or (parts[0].isdigit() and int(parts[0]) >= 26):
                return 25
                
            if parts[0] == "1" and len(parts) >= 2:
                minor = int(parts[1])
                patch = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                
                if minor >= 21 or (minor == 20 and patch >= 5):
                    return 21
                elif minor >= 18:
                    return 17
                elif minor == 17:
                    return 16
                else:
                    return 8
            else:
                return 8
        except Exception:
            return 8

    def ensure_java(self, major_version: int, progress_cb=None) -> str:
        actual_major = resolve_java_version(major_version)
        exe = find_java_executable(actual_major)
        if exe:
            return exe
        for inst in self.find_java_installations():
            if inst.get("major", 0) == actual_major:
                return inst["path"]
        return install_java(major_version, progress_cb)

    def get_java_for_minecraft(self, mc_version: str, progress_cb=None):
        insts = self.find_java_installations()
        required = self._required_major(mc_version)

        if required:
            for inst in insts:
                if inst.get("major", 0) == required:
                    return inst["path"]
            try:
                path = self.ensure_java(required, progress_cb)
                self.refresh()
                return path
            except Exception as e:
                print(f"[JavaManager] Auto-install Java {required} failed: {e}")

        if insts:
            return insts[0]["path"]
        return None