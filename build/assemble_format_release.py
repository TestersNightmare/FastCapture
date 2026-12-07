from pathlib import Path
from tempfile import NamedTemporaryFile
import os, filecmp, zipfile, struct, sys
root=Path.cwd()
package=root/"build/package/FastCapture"
files=[p for p in package.rglob("*") if p.is_file()]
exe=package/"FastCapture.exe"
from install_portable import reuse_stdlib, install
reuse_stdlib(root/'dist/FastCapture')
sys.path.insert(0,str(root/"build/packtools"))
import pefile
ico=Path("icon/logo-256.ico").read_bytes()
def check_icon(binary):
    # Both builders embed the supplied frames in PE resources, with new resource IDs.
    with pefile.PE(str(binary),fast_load=True) as pe:
        pe.parse_data_directories(directories=[pefile.DIRECTORY_ENTRY["IMAGE_DIRECTORY_ENTRY_RESOURCE"]])
        types={e.id:e for e in pe.DIRECTORY_ENTRY_RESOURCE.entries}
        def resource(e):
            r=e.directory.entries[0].data.struct
            return pe.get_data(r.OffsetToData,r.Size)
        group=resource(types[14].directory.entries[0])
        assert group[:6]==ico[:6],binary
        images={e.id:resource(e) for e in types[3].directory.entries}
        for i in range(struct.unpack_from('<H',ico,4)[0]):
            n,off=struct.unpack_from('<II',ico,6+16*i+8)
            rid=struct.unpack_from('<H',group,6+14*i+12)[0]
            assert images[rid]==ico[off:off+n],binary
check_icon(exe)
check_icon(root/"release/FastCapture-Setup-x64.exe")
assert filecmp.cmp("icon/logo.png",package/"_internal/icon/logo.png",shallow=False)
assert filecmp.cmp("build/pixels/format_thumbnails.dll",package/"_internal/pixels/format_thumbnails.dll",shallow=False)
for dest in (root/"dist/FastCapture-Update",root/"dist/FastCapture"):
    install(dest)
release=root/"release/FastCapture-Windows-x64.zip"
# Release outputs are gitignored. A fresh checkout must also be able to assemble its first archive.
release.parent.mkdir(parents=True,exist_ok=True)
sources=["VERSION",".gitignore","icon/logo-256.ico","pypdf/LICENSE","build/install_portable.py",
         "build/assemble_format_release.py","build/run_left_checks.py"]
for pattern in ("*.py","*.cpp","*.rs","*.md","*.ps1","*.iss","*.spec","package.cmd","tests/test_*.py",
                "build/qa_*.py","icon/*.md","icon/*.png"):
    sources.extend(p.as_posix() for p in Path(".").glob(pattern) if p.is_file())
sources.extend(p.as_posix() for p in Path("pypdf").rglob("*.py"))
for folder in ("pypdfium2","pypdfium2_raw","pypdfium2_cfg","pypdfium2_licenses"):
    sources.extend(p.as_posix() for p in Path(folder).rglob("*") if p.is_file() and "__pycache__" not in p.parts)
# Ship the same self-contained kernels, notices and audit references used in the checkout.
for folder in ("native/editor", "licenses/photocraft", "docs/reference/photocraft"):
    sources.extend(p.as_posix() for p in Path(folder).rglob("*") if p.is_file())
sources.extend(p.as_posix() for p in Path("icon/controls").rglob("*") if p.is_file())
with NamedTemporaryFile(dir=release.parent,delete=False) as f: tmp=Path(f.name)
try:
    with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
        for n in sorted(set(sources)):z.write(n,n)
        for p in files:z.write(p,"dist/FastCapture/"+p.relative_to(package).as_posix())
    with zipfile.ZipFile(tmp) as z:
        assert z.testzip() is None
        assert z.read("dist/FastCapture/FastCapture.exe")==exe.read_bytes()
        assert len(z.namelist())==len(set(sources))+len(files)
    os.replace(tmp,release)
finally:tmp.unlink(missing_ok=True)
print("Verified application and installer icons, runtime artwork and release archive",release)
