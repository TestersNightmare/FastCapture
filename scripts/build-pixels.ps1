# Build the image kernels with a static runtime for portable Windows 10/11 installs.
$ErrorActionPreference = 'Stop'
Push-Location (Split-Path $PSScriptRoot)
try {
    $locator = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    $vs = & $locator -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (-not $vs) { throw "The Visual C++ x64 build tools are required." }
    $setup = Join-Path $vs 'VC\Auxiliary\Build\vcvars64.bat'
    $stage = New-Item -ItemType Directory -Force build\pixels
    # Package the exact supplied artwork for both shell icon and thumbnail views.
    & py -3.12 -m scripts.build_art
    if ($LASTEXITCODE -ne 0) { throw "Format artwork generation failed" }
    $artCommand = 'call "' + $setup + '" >nul && rc /nologo /fo build\pixels\formats.res build\pixels\formats.rc && cl /nologo /std:c++17 /EHsc /O2 /MT /LD native\windows\format_thumbnails.cpp /Fobuild\pixels\format_thumbnails.obj /link /EXPORT:DllGetClassObject /EXPORT:DllCanUnloadNow build\pixels\formats.res windowscodecs.lib ole32.lib gdi32.lib uuid.lib /OUT:build\pixels\format_thumbnails.dll /IMPLIB:build\pixels\format_thumbnails.lib'
    & cmd.exe /d /c $artCommand
    if ($LASTEXITCODE -ne 0) { throw "Format thumbnail compilation failed" }
    $command = 'call "' + $setup + '" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT /LD native\windows\image_pixels.cpp /Fobuild\pixels\image_pixels.obj /link /OUT:build\pixels\image_pixels.dll /IMPLIB:build\pixels\image_pixels.lib'
    & cmd.exe /d /c $command
    if ($LASTEXITCODE -ne 0) { throw "Image kernel compilation failed" }
    # Windowless controls expose their hit rectangles through Windows UI Automation.
    $pickerCommand = 'call "' + $setup + '" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT /LD native\windows\window_target.cpp /Fobuild\pixels\window_target.obj /link user32.lib ole32.lib uiautomationcore.lib uuid.lib /OUT:build\pixels\window_target.dll /IMPLIB:build\pixels\window_target.lib'
    & cmd.exe /d /c $pickerCommand
    if ($LASTEXITCODE -ne 0) { throw "Window picker compilation failed" }
    # FFmpeg's Windows distribution needs a WASAPI source for the system playback mix.
    $media = New-Item -ItemType Directory -Force build\media
    $audioCommand = 'call "' + $setup + '" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT native\windows\loopback.cpp /Fobuild\pixels\loopback.obj /link ole32.lib /OUT:build\media\loopback.exe'
    & cmd.exe /d /c $audioCommand
    if ($LASTEXITCODE -ne 0) { throw "WASAPI loopback compilation failed" }
    # Record GPU-composited windows using the system Windows Graphics Capture API.
    $captureCommand = 'call "' + $setup + '" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT native\windows\graphics_capture.cpp /Fobuild\pixels\graphics_capture.obj /link windowsapp.lib d3d11.lib dxgi.lib user32.lib /OUT:build\media\graphics_capture.exe'
    & cmd.exe /d /c $captureCommand
    if ($LASTEXITCODE -ne 0) { throw "Graphics capture compilation failed" }
    # The reference recorder is x86: camera filters registered only in the 32-bit COM view need an x86 host.
    $x86Setup = Join-Path $vs 'VC\Auxiliary\Build\vcvars32.bat'
    $webcamCommand = 'call "' + $x86Setup + '" >nul && cl /nologo /std:c++17 /EHsc /O2 /MT native\windows\webcam_capture.cpp /Fobuild\pixels\webcam_capture.obj /link strmiids.lib ole32.lib oleaut32.lib uuid.lib /OUT:build\media\webcam_capture.exe'
    & cmd.exe /d /c $webcamCommand
    if ($LASTEXITCODE -ne 0) { throw "DirectShow camera compilation failed" }
} finally { Pop-Location }
