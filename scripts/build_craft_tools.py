"""Compile the editor's ported Rust kernels directly from the project sources."""
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def build():
    source = ROOT / "native/editor/lib.rs"
    library = ROOT / "build/pixels/craft_tools.dll"
    library.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "rustc", "+stable", "--edition=2024",
        "--crate-type=cdylib", "-C", "opt-level=3", "-A", "dead_code",
        str(source), "-o", str(library),
    ], check=True)


if __name__ == "__main__":
    build()
