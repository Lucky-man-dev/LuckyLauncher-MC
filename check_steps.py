from pathlib import Path

ROOT = Path(__file__).parent

def read(p):
    p = ROOT / p
    return p.read_text(encoding="utf-8") if p.exists() else ""

checks = [
    ("Шаг 1", [
        ("core/yggdrasil_manager.py существует", (ROOT / "core/yggdrasil_manager.py").exists()),
        ("requirements.txt содержит keyring", "keyring" in read("requirements.txt").lower()),
    ]),
    ("Шаг 2", [
        ("config.py: 'accounts'", '"accounts": {}' in read("core/config.py")),
        ("config.py: 'client_token'", '"client_token"' in read("core/config.py")),
        ("config.py: 'active_account'", '"active_account"' in read("core/config.py")),
    ]),
    ("Шаг 3", [
        ("skin_manager.py: _sanitize_name", "def _sanitize_name" in read("core/skin_manager.py")),
        ("skin_manager.py: _detect_model", "def _detect_model" in read("core/skin_manager.py")),
        ("skin_manager.py: meta.json", "meta.json" in read("core/skin_manager.py")),
    ]),
    ("Шаг 4", [
        ("skin_view.py: _box_quads", "def _box_quads" in read("ui/widgets/skin_view.py")),
        ("skin_view.py: _build_faces", "def _build_faces" in read("ui/widgets/skin_view.py")),
        ("skin_view.py: model param", 'model: str = "classic"' in read("ui/widgets/skin_view.py")),
        ("skin_view.py: SmoothPixmapTransform=False", "SmoothPixmapTransform, False" in read("ui/widgets/skin_view.py")),
    ]),
    ("Шаг 5", [
        ("ui/dialogs/account_dialog.py существует", (ROOT / "ui/dialogs/account_dialog.py").exists()),
        ("AccountDialog определён", "class AccountDialog" in read("ui/dialogs/account_dialog.py")),
    ]),
    ("Шаг 6", [
        ("ui/widgets/account_widget.py существует", (ROOT / "ui/widgets/account_widget.py").exists()),
        ("AccountWidget определён", "class AccountWidget" in read("ui/widgets/account_widget.py")),
    ]),
    ("Шаг 7", [
        ("skin_page.py: _SkinListWidget", "class _SkinListWidget" in read("ui/pages/skin_page.py")),
        ("skin_page.py: QTabWidget", "QTabWidget" in read("ui/pages/skin_page.py")),
        ("skin_page.py: AccountWidget импорт", "from ui.widgets.account_widget import AccountWidget" in read("ui/pages/skin_page.py")),
        ("skin_page.py: file_dropped", "file_dropped" in read("ui/pages/skin_page.py")),
    ]),
    ("Шаг 8", [
        ("version_manager.py: auth_token param", 'auth_token="0"' in read("core/version_manager.py")),
        ("version_manager.py: user_type param", 'user_type="legacy"' in read("core/version_manager.py")),
        ("version_manager.py: authlib_injector param", "authlib_injector=None" in read("core/version_manager.py")),
        ("version_manager.py: -javaagent", '"-javaagent:' in read("core/version_manager.py")),
    ]),
    ("Шаг 9", [
        ("main_window.py: YggdrasilManager импорт", "from core.yggdrasil_manager import YggdrasilManager" in read("ui/main_window.py"),),
        ("main_window.py: ensure_valid_session", "ensure_valid_session" in read("ui/main_window.py"),),
        ("main_window.py: download_injector", "download_injector" in read("ui/main_window.py"),),
        ("main_window.py: LaunchWorker.injector_path", "injector_path" in read("ui/main_window.py"),),
    ]),
    ("Шаг 10", [
        ("theme.py: SkinName стиль", "SkinName" in read("ui/theme.py")),
        ("theme.py: SkinHint стиль", "SkinHint" in read("ui/theme.py")),
        ("theme.py: AccountStatus стиль", "AccountStatus" in read("ui/theme.py")),
        ("ui/dialogs/__init__.py: AccountDialog", "AccountDialog" in read("ui/dialogs/__init__.py")),
    ]),
]

print("=" * 60)
for step, items in checks:
    all_ok = all(ok for _, ok in items)
    status = "✅ ПРИМЕНЁН" if all_ok else ("⚠️  ЧАСТИЧНО" if any(ok for _, ok in items) else "❌ НЕТ")
    print(f"{step}: {status}")
    for name, ok in items:
        print(f"   {'✓' if ok else '✗'} {name}")
print("=" * 60)
print("Следующий шаг = первый, где статус не ✅ ПРИМЕНЁН")