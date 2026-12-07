"""Install the staged onedir build without rewriting identical files held open by Windows."""
from pathlib import Path
from tempfile import NamedTemporaryFile
import filecmp
import hashlib
import os
import shutil
import sys
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "build/package/FastCapture"


def reuse_stdlib(destination):
    # PyInstaller can change archive order while using byte-identical Python modules.
    live = destination / "_internal/base_library.zip"
    staged = PACKAGE / "_internal/base_library.zip"
    if not live.is_file() or filecmp.cmp(live, staged, shallow=False):
        return
    try:
        with zipfile.ZipFile(live) as old, zipfile.ZipFile(staged) as new:
            same = sorted(old.namelist()) == sorted(new.namelist()) and all(old.read(k) == new.read(k) for k in old.namelist())
    except (OSError, zipfile.BadZipFile):
        return
    if same:
        shutil.copyfile(live, staged)


def install(destination):
    files = [p for p in PACKAGE.rglob("*") if p.is_file()]
    for source in sorted(files, key=lambda p: p == PACKAGE / "FastCapture.exe"):
        target = destination / source.relative_to(PACKAGE)
        if target.is_file() and filecmp.cmp(source, target, shallow=False):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            staged = Path(temp.name)
        try:
            shutil.copyfile(source, staged)
            try:
                os.replace(staged, target)
            except PermissionError:
                if not target.is_file():
                    raise
                backup = ROOT / "build" / ("previous-" + uuid.uuid4().hex + "-" + target.name)
                os.replace(target, backup)
                try:
                    os.replace(staged, target)
                except BaseException:
                    os.replace(backup, target)
                    raise
        finally:
            staged.unlink(missing_ok=True)
    if not all(filecmp.cmp(p, destination / p.relative_to(PACKAGE), shallow=False) for p in files):
        raise OSError(f"Incomplete portable build at {destination}")
    retired = destination / "_internal/photocraft-win/photocraft.exe"
    # Recognize the retired bundled EXE even when updating without the old desktop distribution.
    if retired.is_file():
        with retired.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest == "c118ea726ab34a9e5c068e82bebf1a637b7125afc42589b56fbe7a24ef289165":
            retired.unlink()
    print(f"Verified {destination} ({len(files)} files)", flush=True)


if __name__ == "__main__":
    dest = Path(sys.argv[1]).resolve()
    reuse_stdlib(dest)
    install(dest)
