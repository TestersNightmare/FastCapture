# -*- coding: utf-8 -*-
"""SubsPlayer 播放器打包构建脚本"""

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
VERSION_RE = re.compile(r"^[0-9A-Za-z][0-9A-Za-z._+-]*$")


def find_iscc() -> str | None:
    """寻找 Inno Setup 编译器 (ISCC.exe)"""
    iscc = shutil.which("ISCC")
    if iscc:
        return iscc

    candidates = [
        Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        Path(r"C:\Program Files (x86)\Inno Setup 5\ISCC.exe"),
        Path(r"C:\Program Files\Inno Setup 5\ISCC.exe"),
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    return None


def get_current_version() -> str:
    init_py = APP_DIR / "app" / "__init__.py"
    if init_py.is_file():
        m = re.search(
            r'APP_VERSION\s*=\s*["\']([^"\']+)["\']',
            init_py.read_text(encoding="utf-8"),
        )
        if m:
            return m.group(1).strip()
    cfg_path = APP_DIR / "config.json"
    if cfg_path.is_file():
        try:
            ver = json.loads(cfg_path.read_text(encoding="utf-8")).get("version")
            if ver:
                return str(ver).strip()
        except (OSError, json.JSONDecodeError, TypeError):
            pass
    return "1.0.0"


def ask_version(default: str) -> str:
    print(f"请输入本次打包版本号（直接回车使用当前版本: {default}）")
    print("示例: 1.0.1 / 1.2.0 / 1.0.0-beta")
    try:
        raw = input("> ").strip()
    except EOFError:
        raw = ""
    return raw or default


def validate_version(version: str) -> str:
    version = (version or "").strip()
    if not version:
        raise SystemExit("[错误] 版本号不能为空")
    if not VERSION_RE.match(version):
        raise SystemExit(
            f"[错误] 版本号无效: {version!r}\n"
            "  仅允许字母、数字及 . _ + -，且不能以符号开头"
        )
    if any(ch in version for ch in r'\/:*?"<>|'):
        raise SystemExit(f"[错误] 版本号含非法字符: {version!r}")
    return version


def apply_version(version: str) -> None:
    """将版本号写入源码与打包配置，供运行时 / 安装包使用。"""
    init_py = APP_DIR / "app" / "__init__.py"
    init_py.write_text(
        f'# -*- coding: utf-8 -*-\nAPP_VERSION = "{version}"\n',
        encoding="utf-8",
    )
    print(f"  已更新 app/__init__.py → APP_VERSION = {version}")

    cfg_path = APP_DIR / "config.json"
    if cfg_path.is_file():
        data = json.loads(cfg_path.read_text(encoding="utf-8"))
        data["version"] = version
        cfg_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"  已更新 config.json → version = {version}")
    else:
        print("  [提示] 未找到 config.json，跳过")

    cfg_py = APP_DIR / "app" / "config.py"
    if cfg_py.is_file():
        text = cfg_py.read_text(encoding="utf-8")
        new_text, n = re.subn(
            r'("version"\s*:\s*")([^"]*)(")',
            rf'\g<1>{version}\g<3>',
            text,
            count=1,
        )
        if n:
            cfg_py.write_text(new_text, encoding="utf-8")
            print(f"  已更新 app/config.py DEFAULT_CONFIG.version = {version}")


def main():
    parser = argparse.ArgumentParser(description="SubsPlayer EXE / 安装包打包")
    parser.add_argument(
        "-v", "--version",
        help="打包版本号；省略则交互输入（默认当前版本）",
    )
    parser.add_argument(
        "--skip-installer",
        action="store_true",
        help="仅 PyInstaller，不编译 Inno Setup 安装包",
    )
    args = parser.parse_args()

    print("===================================================")
    print("  SubsPlayer 播放器全组件 EXE 安装包一键打包脚本")
    print("===================================================")
    print()

    default_ver = get_current_version()
    version = validate_version(args.version or ask_version(default_ver))
    print()
    print(f"[0/2] 应用打包版本号: {version}")
    apply_version(version)

    # Step 1: PyInstaller build
    print()
    print("[1/2] 正在使用 PyInstaller 编译项目并打包组件至 dist\\SubsPlayer...")
    cmd = [sys.executable, "-m", "PyInstaller", "--clean", "-y", "SubsPlayer.spec"]
    res = subprocess.run(cmd, cwd=APP_DIR)
    if res.returncode != 0:
        print("\n[错误] PyInstaller 打包过程出现异常！")
        sys.exit(1)

    print("\n[成功] PyInstaller 打包完成！")
    print(f"生成包含所有组件的可执行程序目录：{APP_DIR / 'dist' / 'SubsPlayer'}")
    print(f"主程序路径：{APP_DIR / 'dist' / 'SubsPlayer' / 'SubsPlayer.exe'}")

    if args.skip_installer:
        print("\n已指定 --skip-installer，跳过 Inno Setup。")
        return

    # Step 2: Inno Setup build
    print("\n[2/2] 正在检测 Inno Setup 编译器 (ISCC.exe)...")
    iscc = find_iscc()
    # GitHub Release 资源名固定，勿随版本号变化
    setup_name = "subsplayer_installer_win64.exe"
    if not iscc:
        print("\n[提示] 未在系统 PATH 或默认安装路径检测到 Inno Setup (ISCC.exe)。")
        print("  -> 已完成【免安装版】生成：全组件目录位于 dist\\SubsPlayer\\")
        print(f"  -> 若需要生成单文件安装包 ({setup_name})：")
        print("     1. 请下载安装 Inno Setup: https://jrsoftware.org/isdl.php")
        print("     2. 安装后执行：")
        print(f'        ISCC /DMyAppVersion={version} SubsPlayer.iss')
        print("        或者重新运行本打包脚本。")
        return

    print(f"找到 Inno Setup 编译器: {iscc}")
    print(f"正在构建单文件安装包 {setup_name}...")
    res = subprocess.run(
        [iscc, f"/DMyAppVersion={version}", "SubsPlayer.iss"],
        cwd=APP_DIR,
    )
    if res.returncode != 0:
        print("\n[错误] Inno Setup 编译失败！")
        sys.exit(1)

    setup_file = APP_DIR / "Output" / setup_name
    print("\n===================================================")
    print(f" [成功] 安装包已成功生成在：{setup_file}")
    print(f" [版本] {version}")
    print(f" [GitHub 上传名] {setup_name}（固定，勿改名）")
    print("===================================================")


if __name__ == "__main__":
    main()
