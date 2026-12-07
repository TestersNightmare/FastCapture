# FastCapture editor kernels

These Rust modules are adapted from the PhotoCraft 0.23.1 source tree. FastCapture compiles them into `craft_tools.dll` and calls the exported functions from [craft_pixels.py](../../fastcapture/editor/craft_pixels.py).

The port uses contiguous pixel buffers and sequential processing for selections, gradients, brush retouching and patterns. The Rust tests cover the algorithms used by this editor. The Qt toolbar groups live in [compact_workbench.py](../../fastcapture/editor/compact_workbench.py).

From the repository root, run `py -3.12 -m scripts.build_craft_tools` to build the DLL. To run the native tests on Windows:

```powershell
rustc +stable --edition=2024 --test -C opt-level=2 native/editor/lib.rs -o build/editor-kernel-tests.exe
.\build\editor-kernel-tests.exe
```

[Upstream notices and licenses](../../licenses/photocraft/) · [Editor interaction reference](../../docs/EDITOR_TOOL_BEHAVIOR.md)
