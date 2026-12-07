<p align="center"><img src="icon/logo.png" width="72" alt="FastCapture"></p>

# FastCapture

**A Windows desktop tool for screen capture, annotation, and recording.** Capture from the floating toolbar and each screenshot opens in its own editor tab. Take a series of screenshots, then number the steps, highlight details, or combine the images into a PDF.

[简体中文](README.md) · **English**　｜　[Download for Windows](https://github.com/TestersNightmare/FastCapture/releases)

## Get started

1. Download and run `FastCapture-Setup-x64.exe` from the releases page. FastCapture supports 64-bit Windows 10 (version 1809 or later) and Windows 11.
2. Choose the rectangular capture tool on the desktop toolbar and drag over the area you want. Release to annotate the result in the editor. Each subsequent capture opens in a new tab.
3. Press **Ctrl + S** to save to the default folder. The filename uses the capture time, for example `2026.12.07_14.16.53.png`. Choose **Save As** to change the name or format.

## What you can do

| Task | How FastCapture helps |
| --- | --- |
| Capture a screen | Capture a window, a control, the whole screen, or a freehand region. Use a fixed size or aspect ratio for consistent screenshots, or scrolling capture for long pages. |
| Illustrate a process | Add arrows, callouts, shapes, and numbered steps. Apply a mosaic over details and adjust the stacking order, visibility, and opacity of annotation layers. |
| Browse and pin images | Drop images into the viewer to open them in separate tabs. Pin a reference image to the desktop and resize it while you work. |
| Work with PDFs | View one to four pages at a time. Double-click a page to mark it up in the image editor, combine several images into a PDF, or export selected pages as PNG files. |
| Record a demonstration | Record the screen or a selected area, with optional system audio, microphone input, or webcam video. Save recordings as MP4, MKV, or GIF. |
| Extract text and convert images | Select an area of the screen to recognize or translate its text. In the viewer, open **Tools → Format Conversion** to turn a PNG into an ICO at a preset or custom size. |

## Everyday tips

- **In the image viewer**, scroll to move between images in the same folder. Hold **Ctrl** and scroll to zoom around the pointer. Press **F** to fit the image to the window or **1** to see it at actual size.
- **When marking up a PDF**, each page you change in the image editor is written back as an image, so its original text can no longer be selected. Other pages retain their original content.
- **Text recognition and translation** require an API key in the viewer’s **Settings → Gemini Settings**. Using either feature sends the selected image to Gemini for processing.
- **The desktop toolbar** can hide at the edge of the screen or start when you sign in to Windows. It stays available for new captures after you close the viewer or editor.
- **Appearance and language** can be changed independently. Switch between light and dark themes, or choose Simplified Chinese, Traditional Chinese, English, Japanese, German, or French. The interface follows the system language by default. Restart to apply a language change.

<details>
<summary>Build and publish from source</summary>

To run from source, use `py -3.12 main.py` from the repository root. Application modules live in `fastcapture/`, native image and Windows components in `native/`, build scripts in `scripts/`, and regression tests in `tests/`.

Run [package.cmd](package.cmd) in a configured Windows build environment to create the distribution. For releases, use a tag matching [VERSION](VERSION) and keep the installer filename exactly `FastCapture-Setup-x64.exe` so the updater can find it. The viewer checks for updates in the background and downloads new versions. Once a download is ready, FastCapture prompts you to install it on the next launch.

</details>
