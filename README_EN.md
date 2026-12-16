<p align="center"><img src="icon/logo.png" width="72" alt="FastCapture"></p>

# FastCapture

[简体中文](README.md) · **English**　｜　[Download for Windows](https://github.com/TestersNightmare/FastCapture/releases)

FastCapture is a Windows desktop app for taking screenshots, editing images, and recording video. Capture a sequence of steps, add arrows and numbers in separate tabs, then stitch the images together or turn them into a PDF. While the app runs in the system tray, press **Win + V** to reuse clipboard entries. Desktop tools let you pin reference images, measure distances, and recognize text on screen.

[Capture](#capture-and-output) · [Desktop tools](#desktop-tools) · [Clipboard](#clipboard-history) · [Viewer](#image-viewer-and-workspaces) · [Editing](#image-editing-and-annotation) · [Conversion](#format-conversion-and-stitching) · [PDF](#pdf-and-printing) · [Recording](#recording-and-trimming) · [OCR](#text-recognition-and-translation) · [Settings](#settings-and-windows-integration) · [Shortcuts](#common-keyboard-shortcuts)

## Get started

1. Download and run `FastCapture-Setup-x64.exe`. FastCapture supports 64-bit Windows 10 (version 1809 or later) and Windows 11.
2. Choose **Rectangular selection** on the floating toolbar and drag over the area you want. Release to open the capture in the editor. Each subsequent capture opens in a new tab.
3. Add arrows, text, or step numbers. Press **Ctrl + S** to save. New captures use a timestamp as the default filename, such as `2026.12.07_14.16.53.png`.
4. Choose **Open file** on the toolbar to view an existing image or PDF. Right-click the FastCapture tray icon for additional capture modes, output destinations, recording, and settings.

## Capture and output

| Mode | How to use it |
| --- | --- |
| Rectangular and freehand regions | Drag a rectangle or trace an irregular outline with the mouse button held down. Press **Esc** to cancel a selection. |
| Active window and window capture | Capture the foreground window directly, or move the pointer over windows and controls to highlight a target. Point at a title bar or menu bar to select the whole window. |
| Full screen and last region | Capture the entire desktop, including multiple monitors. Reuse the previous region's position and dimensions for before-and-after comparisons. |
| Fixed size | Choose a landscape, portrait, or square preset such as `640×480`, `1280×720`, or `1920×1080`. You can also enter a custom size in pixels. Click to position the frame. |
| Fixed aspect ratio | Choose `4:3`, `16:9`, `9:16`, `21:9`, `1:1`, or another preset, or enter a custom ratio. Drag to resize the selection while keeping its proportions. |
| Scrolling capture | Click inside the scrollable content. FastCapture scrolls, stitches the frames, and stops at the bottom. Once scrolling starts, press **Esc** to stop early and keep the portion already stitched. |
| Delayed capture | Set a delay of 0 to 60 seconds under **Capture → Delay in seconds** in the tray menu. Use the delay to open a menu, position the pointer, or switch windows. |
| Timed capture | Choose an interval of 1 to 86,400 seconds and an output folder. FastCapture saves full-screen PNG files at that interval. Stop the timer from the tray's **Capture** menu. |

Keep the target window visible and stationary during scrolling capture. Fixed bars, changing content, or a region that stops scrolling can leave too little overlap to match successive frames. If the first scroll cannot be stitched, FastCapture reports the problem.

**Where do captures go?** Ordinary captures started from the toolbar or viewer open in the editor. For ordinary captures started from the tray or a global shortcut, **Capture output** lets you choose the editor, clipboard, autosave, a pinned image, printing, Word, Excel, PowerPoint, or Outlook. Timed captures go directly to the selected folder. Pinning, OCR, and translation open their own tools.

## Desktop tools

- **Floating toolbar.** Arrange it horizontally or vertically, hide it at a screen edge, or collapse it after an action. The 14-pixel control strip splits evenly between the window action, move handle, and resize handle. Read them top to bottom on a horizontal toolbar and left to right on a vertical toolbar. Drag the resize handle to change the tool buttons from 18 to 72 pixels.
- **Closing and restoring.** The first click on the close button lets you choose between minimizing to the tray and quitting. Change this later under **Close button action**. Click the tray icon to bring back the toolbar.
- **Pin an image.** Select a screen region or pin the current image from the viewer above other windows. Drag to move it, scroll to zoom, right-click to copy, and double-click or press **Esc** to close.
- **Inspect the screen.** Click a pixel with the color picker to copy its hexadecimal value. The ruler reports horizontal, vertical, and straight-line distances in pixels. Crosshairs show screen coordinates. Use the magnifier for details and the spotlight to draw attention to part of a demonstration.

## Clipboard history

With FastCapture running and clipboard history enabled, press **Win + V** to open the picker near the pointer. You can also open it from **Settings and help → Clipboard → Clipboard history** in the viewer or **Clipboard** in the tray menu. History is enabled by default. Use the same menu to turn it off.

The picker opens on the category of the most recent entry. Each category remembers its search field and query while the picker is open. Reopening it resets the searches.

**Which images are saved automatically?** Images copied in browsers such as Chrome, Edge, and Firefox can appear in history. For File Explorer copies, FastCapture uses the file paths in preference to thumbnail previews and sorts the entries by file type. Images copied from FastCapture or recognized editors such as Photoshop, Paint, Paint.NET, GIMP, and Krita skip history and remain available through **Ctrl + V**. This filter leaves plain text and explicit **Save to clipboard** actions unchanged. When the source is unknown and the FastCapture copy marker is absent, recording follows the clipboard content.

| Category | Display and behavior | Search examples |
| --- | --- | --- |
| Text | One line per entry, newest first. Copying the same text again updates its timestamp. Searches cover the entire text. Click a preview to paste the full entry. | Enter `project status` to match both words, choose **Phrase** to match them in order, or filter by copy date. |
| Images | Screenshots and recognized image files appear as square thumbnails. Up to 10 frequently used images appear first, ranked by click count. The rest appear newest first. | Search by name, format, dimensions, or date. Try `PNG`, `.gif`, `1920×1080`, or `1920`. |
| Files | Ordinary file entries store the source path. Click to copy the file from that location into the current folder. Conflicting names get a numeric suffix. | Search by filename, extension, path, or date. Try `report`, `*.pdf`, or `D:\Projects`. |
| Symbols | Insert punctuation, math symbols, arrows, units, currencies, shapes, check marks, circled numbers, and more at the original insertion point. | Search by symbol, name, or Unicode code point. Try `→`, `arrow`, or `U+2192`. |

- **Paste an entry.** Press **Win + V** in the destination app, then click an entry or press **Enter**. Press **↓** in the search box to move to the results. If the destination does not accept automatic paste, press **Ctrl + V**.
- **Add a file.** After installation, right-click a file in Windows Explorer and choose **保存到剪贴板** (Save to clipboard). Recognized image files appear under Images and other files under Files. Copying a file normally also adds it to history.
- **Copy to the current folder.** Open the picker from File Explorer, the desktop, or the FastCapture viewer to copy into that folder or the active workspace directory. If FastCapture cannot determine a destination, it asks you to choose one. Moving or deleting the source can break entries that refer to its path.
- **Filter and remove entries.** Dates use local time, for example `2026-12-16`. Choose **Delete** or press **Delete** in the list to remove one entry. Confirming **Clear history** removes entries across all history categories, even with a search filter active. Built-in symbols and external source files are unaffected.
- **Local storage.** The `clipboard-history.sqlite3` database and app-managed images reside in the current Windows user's local application data directory. Automatic recording respects clipboard history exclusion flags set by the source app. Turning history off stops monitoring and releases **Win + V**. Clear existing records separately. You can turn recording off before copying sensitive material.
- **Animated WebP.** When FastCapture receives a WebP file or the original WebP data, it attempts to convert animations to GIF. A successful conversion keeps the GIF in history without an extra copy of the animated WebP. If conversion fails, the WebP remains available. Static WebP files retain their format. See [format conversion](#format-conversion-and-stitching).

## Image viewer and workspaces

- **Open and navigate.** Use the toolbar, recent files, drag and drop, or Windows **Open with**. Scroll to browse images in the same folder. Hold **Ctrl** and scroll to zoom around the pointer. Fit the window or width, display actual size, zoom to a selection, or switch to Compact mode.
- **File operations.** Click the upper-left logo to access recent files, show a file in its folder, create a blank image or an image from the clipboard, acquire an image from a WIA scanner, inspect properties, save a copy, rename a file, or move it to the Recycle Bin.
- **Tabs.** Duplicate the current document, save all changes, or close other tabs, saved tabs, or tabs on one side. Press **Q** to hide the viewer temporarily and start a rectangular capture.
- **Linked edits.** When the same capture appears in the viewer and editor, the two views share the image, annotations, save state, and undo and redo history.
- **Workspaces.** Organize tabs into 10 workspaces with individual names and save folders. Show or hide the workspace bar and move or copy tabs between workspaces.
- **Animation playback.** View animated GIF and WebP images. Keep the source file and use the dedicated animation converter when you need to preserve motion.

## Image editing and annotation

Choose **Edit** in the viewer or take a screenshot to enter the editor. Pick a tool on the left, then choose a variant and adjust its settings above the document tabs. Choose **New drawing** from the tray to start with a blank canvas.

| Tool group | Features |
| --- | --- |
| Selections | Rectangular, elliptical, single-row, and single-column marquees. Freehand, polygonal, and magnetic lassos. Magic wand, object selection, and quick selection. Select all, invert, deselect, or enter an exact position and size. |
| Crop and transform | Drag an edge or corner to crop. Press **Esc** to cancel. Crop to a selection, extend the canvas, resize by pixels or percentage, lock proportions, rotate by 90°, 180°, or any angle, and flip horizontally or vertically. |
| Lines and arrows | Straight lines, polylines, right-angle connectors, three-point arcs, dimension lines, and solid, hollow, open, double-ended, or block arrows. Adjust colors, widths, and endpoints. |
| Text and steps | Add straight or curved text, rectangular, rounded, or oval callouts, and sequential numbers. Adjust fonts, sizes, colors, and fills. |
| Outlines and fills | Draw outlined or filled rectangles, ellipses, polygons, stars, triangles, diamonds, and hexagons. |
| Retouching | Pencil, eraser, clone stamp, pattern stamp, paint bucket, gradient, blur, sharpen, smudge, dodge, burn, and sponge. |
| Color and lighting | Adjust color, lighting, and channels, make a background color transparent, reduce the palette, count colors, or sample a screen pixel. |
| Effects and emphasis | Blur, mosaic, spotlight, edge effects, watermarks, reflections, sharpening and unsharp mask, grayscale, sepia, negative, sketch, and oil painting. |
| Layers and objects | Add, duplicate, delete, show, hide, reorder, and merge layers down. Adjust opacity, move, resize, or rotate annotations, and undo or redo edits. |
| Selection output | Cut, copy, copy merged, paste, paste in place, turn a selection into a separate object, or save only the selected region. |

Choose **Save editable project** and keep the `.fcimg` file if you plan to revise annotations later. Export a regular image for sharing. The exported image combines the layers and annotations into a single picture.

## Format conversion and stitching

| Task | Supported options |
| --- | --- |
| Open images | BMP, GIF, JPEG (including JPG and JFIF), PNG, ICO, TGA, TIFF, WebP, SVG, PBM, PGM, PPM, PCX, and `.fcimg` projects. |
| Save images | PNG, JPEG, WebP, BMP, TIFF, GIF, PCX, and TGA. Regular image export saves the current canvas. |
| PNG → ICO | Choose **Tools → Format conversion → PNG → ICO** in the viewer. Use a 16, 32, or 256 pixel preset or choose a custom side length from 1 to 256 pixels. |
| WebP → GIF | Choose **WebP → GIF** in the same menu, select an animated WebP, and choose a GIF destination. Static WebP files trigger a message explaining that conversion is unnecessary. |
| Horizontal and vertical stitching | Join multiple images side by side or top to bottom in sequence. Empty space is filled with white. The combined image is limited to 64 million pixels. |

**Animation limits.** GIF uses a limited palette, binary transparency, and 10-millisecond timing increments. Colors, translucent edges, and playback timing can change. The manual converter and clipboard history use the same conversion logic.

## PDF and printing

- **Read a PDF.** Display one to four pages at a time, turn pages, jump to a page number, and zoom. Encrypted files require a decrypted copy.
- **Manage pages and edit objects.** Use the PDF menu to insert a blank page, another PDF, or an image. Move pages forward or backward, rotate them, or delete them. Insert text and images, then move, resize, replace, or delete editable objects. Apply the changes to the document when ready.
- **Annotate a page.** Double-click a page to mark it up in the image editor at its original dimensions. Pages changed in the image editor are written back as images, so their original text can no longer be selected. Unchanged pages retain their content. Save a copy if you need the original text.
- **Export and combine.** Export the current image as a PDF or combine multiple images into a multipage PDF. With **Export pages as PNG**, choose the current page, all pages, or a range such as `1-3,5`. Set the DPI and choose whether to include image adjustments made in the viewer.
- **Print.** Print a single image or a batch. Choose a printer, paper size, orientation, page range, copies, color or grayscale, duplex mode, and collation. Available settings depend on the printer.

## Recording and trimming

| Stage | Options |
| --- | --- |
| Source | Record a window or object, rectangular region, fixed-ratio region, previous region, full screen, screen without the taskbar, or just a webcam. |
| Sound and video | Select a microphone, capture system audio, overlay a webcam and adjust its size, or include the mouse pointer. |
| Frame rate and format | Choose 15, 24, 30, or 60 fps. Save as MP4, MKV, WMV, or GIF. GIF has no audio. Its small, balanced, and high-quality presets set different limits on dimensions, frame rate, and color count. |
| Recording controls | Monitor elapsed time, pause, resume, stop and save, or discard an unsaved recording. Set a default save folder. Keep the target visible when using desktop capture compatibility mode. |
| Trim a recording | Open a video from the recorder or **Tools → Edit recording** in the tray menu. Preview it, seek on the timeline, drag the in and out points, optionally mute the audio, and export the clip to a new MP4 or WMV file. |

## Text recognition and translation

1. Open **Settings and help → Gemini settings** in the viewer. Enter the API key, recognition and translation model, and target language. You can choose to remember the key for the current Windows user.
2. Use **Capture text (OCR)** to select text on screen or **Translate capture** to get the original and translated text. You can also run either command on the current image in the viewer.
3. Copy the result or retry. For long documents, capture smaller sections separately.

**What gets sent.** Both operations require an internet connection. Screen selection sends the selected region to Gemini. Running a command from the viewer sends the current image. Check the area for private content before submitting it.

## Settings and Windows integration

- **Office and external editors.** Insert images into Word, Excel, or PowerPoint, send them to OneNote, or create an Outlook draft with an image attachment. These actions require the corresponding desktop applications. You can also export a PNG and open it in an external editor of your choice.
- **Remote uploads.** Upload the current image as a PNG to a specified server path over FTP or FTPS with explicit TLS. FTP uses a plaintext connection.
- **Windows integration.** Register FastCapture as an image viewer, open files through **Open with**, and start the toolbar at sign-in. Closing the viewer leaves the tray app available. Choose **Quit FastCapture** to exit.
- **Save folders.** Set a default folder for new images, automatic captures, and recordings. You can change the autosave folder separately from the tray.
- **Appearance and languages.** Switch between light and dark themes. The interface follows the system language by default. Choose Simplified Chinese, Traditional Chinese, English, Japanese, German, or French and restart to apply the change.
- **Updates.** The packaged app checks for updates in the background when you first open the viewer. Once a new release has downloaded, FastCapture prompts you to install it on the next launch.

## Common keyboard shortcuts

Open **Settings and help → Keyboard shortcuts** to review or change bindings for the desktop, image editor, and drawing window separately. These are the defaults. A key can have different functions in different windows.

| Context | Shortcut | Action |
| --- | --- | --- |
| Desktop | **Ctrl + Alt + R** / **Ctrl + Alt + S** / **Ctrl + Alt + W** | Rectangular capture / full screen / active window |
| Desktop | **Win + V** | Toggle clipboard history, controlled separately in Clipboard settings |
| Viewer | **Ctrl + O** / **Q** / **D** | Open an image / capture and edit / edit the current image |
| Viewer | **F** / **1** / **F11** | Fit window / actual size / Compact mode |
| Viewer | **Alt + ←** / **Alt + →** / **Ctrl + W** | Previous tab / next tab / close current tab |
| Workspace | **Ctrl + Tab** / **Ctrl + F12** / **Shift + W** | Cycle workspaces / configure workspace / open workspace folder |
| Workspace | **Ctrl + digit** / **Shift + digit** / **Ctrl + Shift + digit** | Switch to a workspace / move the current tab there / copy it there. Use `0` for workspace 10. |
| Recent files | **Alt + 1** through **Alt + 9** / **Alt + A** | Open a specific recent file / open all recent files |
| Viewer | **Ctrl + R** / **B** / **O** | Resize / blur and mosaic / spotlight |
| Image editing | **Ctrl + Z** / **Ctrl + Y** / **Ctrl + Shift + V** | Undo / redo / paste in place |
| Image selection | **Ctrl + J** / **X** / **Shift + S** | Copy as a separate object / crop to selection / save selection |
| Viewer | **Ctrl + G** / **Ctrl + H** | Combine images into a PDF / stitch vertically |
| Saving and output | **Ctrl + S** / **F12** / **Ctrl + Shift + S** / **Ctrl + P** | Save / Save As in the viewer / save all in the viewer / print |

<details>
<summary>Build and publish from source</summary>

A full build requires Python 3.12, the Visual C++ x86/x64 build tools, the stable Rust toolchain, and FFmpeg with its license file. Building the installer also requires Inno Setup 6. See [build.ps1](build.ps1) for dependency setup and native compilation.

To run from source, use `py -3.12 main.py` from the repository root. Application modules live in `fastcapture/`, native image and Windows components in `native/`, build scripts in `scripts/`, and regression tests in `tests/`.

Run [package.cmd](package.cmd) or [build_pkg.bat](build_pkg.bat) in a configured Windows build environment. Enter a version or press Enter to keep the current one. Use `build_pkg.bat --version 1.0.6` to specify a version, or `build_pkg.bat --yes --skip-installer` to build only the application directory. Versions have three numeric components, each at most 65535. A failed build restores [VERSION](VERSION). The build produces `build/package/FastCapture` and `release/FastCapture-Setup-x64.exe` without replacing the portable `dist` directory.

For releases, use a tag matching VERSION and keep the installer filename exactly `FastCapture-Setup-x64.exe` so the updater can find it. The viewer checks for updates in the background and downloads new versions. Once a download is ready, FastCapture prompts you to install it on the next launch. The build installs Pillow under `build/packtools`. To use animated image conversion from source, install `Pillow==12.0.0` in the Python environment running FastCapture.

</details>
