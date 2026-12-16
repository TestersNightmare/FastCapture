"""Choose a release version and build FastCapture without replacing a running portable copy."""
import argparse
from pathlib import Path
import subprocess
import sys

from fastcapture.app.versioning import version_parts

ROOT = Path(__file__).resolve().parent
VERSION_FILE = ROOT / "VERSION"


def main():
    parser = argparse.ArgumentParser(description="FastCapture 程序和安装包打包")
    parser.add_argument("-v", "--version", help="三段数字版本，例如 1.0.6")
    parser.add_argument("--yes", action="store_true", help="未指定版本时直接使用当前版本")
    parser.add_argument("--skip-installer", action="store_true", help="只生成程序目录")
    args = parser.parse_args()
    previous = VERSION_FILE.read_text(encoding="ascii").strip()
    version = args.version
    if version is None and not args.yes:
        try:
            version = input(f"请输入打包版本号（回车使用 {previous}）\n> ").strip()
        except EOFError:
            parser.error("无法交互输入，请使用 --version 或 --yes")
    version = version or previous
    try:
        version_parts(version)
    except ValueError as exc:
        parser.error(str(exc))
    version = version.removeprefix("v")
    print(f"FastCapture 打包版本 {version}", flush=True)
    VERSION_FILE.write_text(version + "\n", encoding="ascii")
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
               "-File", str(ROOT / "build.ps1"), "-PackageOnly"]
    if args.skip_installer:
        command.append("-SkipInstaller")
    try:
        result = subprocess.run(command, cwd=ROOT)
    except KeyboardInterrupt:
        print("构建已取消。", file=sys.stderr)
        result = None
    except OSError as exc:
        print(f"无法启动构建：{exc}", file=sys.stderr)
        result = None
    if result is None or result.returncode:
        VERSION_FILE.write_text(previous + "\n", encoding="ascii")
        print("构建失败，已恢复 VERSION。已有或部分生成的产物可能仍留在输出目录。", file=sys.stderr)
        return 1
    print(f"程序目录：{ROOT / 'build' / 'package' / 'FastCapture'}")
    if not args.skip_installer:
        print(f"安装包：{ROOT / 'release' / 'FastCapture-Setup-x64.exe'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
