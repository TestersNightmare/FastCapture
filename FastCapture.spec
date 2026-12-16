# Source paths are relative to this checked-in spec so builds also work outside the original checkout.
from pathlib import Path
from importlib.metadata import distribution
import sys

media = "build/media"
pixels = "build/pixels"
pillow = distribution("Pillow")
pillow_license = next(Path(pillow.locate_file(f)) for f in pillow.files
                      if str(f).replace("\\", "/").endswith(".dist-info/licenses/LICENSE"))
a = Analysis(
    ["main.py"],
    binaries=[(f"{pixels}/{name}.dll", "pixels") for name in
              ("image_pixels", "window_target", "format_thumbnails", "craft_tools")]
             + [("pypdfium2_raw/pdfium.dll", "pypdfium2_raw")],
    datas=[("VERSION", "."), ("icon/logo.png", "icon"), ("icon/controls", "icon/controls"),
           ("pypdfium2/version.json", "pypdfium2"), ("pypdfium2_raw/version.json", "pypdfium2_raw"),
           ("pypdfium2_licenses", "licenses/pdfium"), ("pypdf/LICENSE", "licenses/pypdf"),
           ("licenses/photocraft", "licenses/photocraft"),
           (str(pillow_license), "licenses/pillow"),
           (media, "media"), (str(Path(sys.base_prefix) / "LICENSE.txt"), "licenses")],
    excludes=["tkinter", "numpy"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="FastCapture", console=False, upx=False,
          icon="icon/logo-256.ico", version="build/windows-version.txt")
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="FastCapture")
