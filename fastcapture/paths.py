"""Shared base for repository assets and the PyInstaller resource directory."""
from pathlib import Path

# PyInstaller preserves package paths beneath its resource directory.
RESOURCE_ROOT = Path(__file__).resolve().parents[1]
