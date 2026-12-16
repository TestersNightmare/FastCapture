"""Shared version for Qt, Windows file properties, the installer and GitHub releases."""
from fastcapture.paths import RESOURCE_ROOT
from fastcapture.app.versioning import version_parts
from pathlib import Path


VERSION = (RESOURCE_ROOT / "VERSION").read_text("ascii").strip()
PARTS = version_parts(VERSION)
REPOSITORY = "TestersNightmare/FastCapture"
ASSET = "FastCapture-Setup-x64.exe"


if __name__ == "__main__":
    import sys
    # PyInstaller evaluates this resource description while building the application executable.
    resource = """VSVersionInfo(ffi=FixedFileInfo(filevers={parts}, prodvers={parts}, OS=0x40004, fileType=1),
 kids=[StringFileInfo([StringTable('040904B0', [
 StringStruct('ProductName','FastCapture'), StringStruct('FileDescription','FastCapture'),
 StringStruct('FileVersion','{version}'), StringStruct('ProductVersion','{version}'),
 StringStruct('OriginalFilename','FastCapture.exe')])]), VarFileInfo([VarStruct('Translation',[1033,1200])])])"""
    Path(sys.argv[1]).write_text(resource.format(parts=(*PARTS, 0), version=VERSION), encoding="utf8")
