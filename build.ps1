param(
    [string]$Ffmpeg = (Get-Command ffmpeg.exe -ErrorAction Stop).Source,
    [string]$FfmpegLicense = (Join-Path (Split-Path (Split-Path $Ffmpeg)) 'LICENSE'),
    [string]$InstallPath = 'dist\FastCapture',
    [string]$InnoCompiler,
    [switch]$PackageOnly,
    [switch]$SkipInstaller
)
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$originalPath = $env:PATH
$originalPythonPath = $env:PYTHONPATH
$originalCache = $env:PYINSTALLER_CONFIG_DIR
try {
    if (-not $SkipInstaller -and -not $InnoCompiler) {
        $InnoCompiler = @((Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source,
            "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
            "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") |
            Where-Object { $_ -and (Test-Path -LiteralPath $_ -PathType Leaf) } | Select-Object -First 1
    }
    if (-not $SkipInstaller -and -not $InnoCompiler) { throw "Install Inno Setup 6 or pass -InnoCompiler." }
    $tools = (New-Item -ItemType Directory -Force build\packtools).FullName
    $env:PYTHONPATH = @($tools,$originalPythonPath) -join ';'
    py -3.12 -c "import PyInstaller, PySide6"
    if ($LASTEXITCODE -ne 0) {
        py -3.12 -m pip install --upgrade --target $tools PySide6==6.10.0 PyInstaller==6.19.0
        if ($LASTEXITCODE -ne 0) { throw "Could not prepare the Python build dependencies." }
    }
    # Animated WebP decoding and exact GIF encoding are bundled with the application.
    py -3.12 -c "import PIL; from PIL import features; assert PIL.__version__ == '12.0.0' and features.check('webp')" 2>$null
    if ($LASTEXITCODE -ne 0) {
        py -3.12 -m pip install --upgrade --target $tools Pillow==12.0.0
        if ($LASTEXITCODE -ne 0) { throw "Could not prepare Pillow for animated images." }
    }
    py -3.12 -m fastcapture.app.release_version build\windows-version.txt
    if ($LASTEXITCODE -ne 0) { throw "Invalid VERSION or Windows version resource." }
    # Bundle the same native pixel kernels used by the source editor.
    & (Join-Path $PSScriptRoot 'scripts/build-pixels.ps1')
    py -3.12 -m scripts.build_craft_tools
    if ($LASTEXITCODE -ne 0) { throw "PhotoCraft kernel build failed" }
    $encoder = (Resolve-Path -LiteralPath $Ffmpeg).Path
    $license = (Resolve-Path -LiteralPath $FfmpegLicense).Path
    $stage = New-Item -ItemType Directory -Path build\media -Force
    Copy-Item -LiteralPath $encoder -Destination (Join-Path $stage.FullName 'ffmpeg.exe') -Force
    Copy-Item -LiteralPath $license -Destination (Join-Path $stage.FullName 'FFmpeg-LICENSE.txt') -Force
    $pythonExe = py -3.12 -c "import sys;print(sys.executable)"
    # Keep unrelated SDK copies of ICU and OpenSSL out of Qt's DLL dependency scan.
    $env:PATH = @((Split-Path $pythonExe), "$env:SystemRoot\System32", "$env:SystemRoot") -join ';'
    $env:PYINSTALLER_CONFIG_DIR = (New-Item -ItemType Directory -Path build\pyi-cache -Force).FullName
    # Assemble outside the live installation so loaded, unchanged Qt plugins can stay in place.
    & $pythonExe -m PyInstaller --noconfirm --distpath build\package --workpath build\freeze FastCapture.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed ($LASTEXITCODE)" }
    # Produce the publishable installer even if the developer's portable copy is currently open.
    if (-not $SkipInstaller) {
        # Generate shell registrations from the same formats supported by the viewer.
        py -3.12 -m scripts.build_file_associations
        if ($LASTEXITCODE -ne 0) { throw "Could not generate file associations." }
        & $InnoCompiler /Q FastCapture.iss
        if ($LASTEXITCODE -ne 0) { throw "Release installer packaging failed." }
        Write-Output (Resolve-Path 'release\FastCapture-Setup-x64.exe').Path
    }
    if (-not $PackageOnly) {
        & $pythonExe scripts\install_portable.py $InstallPath
        if ($LASTEXITCODE -ne 0) { throw "Could not refresh portable files. The installer is in release." }
        Write-Output (Resolve-Path (Join-Path $InstallPath 'FastCapture.exe')).Path
    } else {
        Write-Output (Resolve-Path 'build\package\FastCapture\FastCapture.exe').Path
    }
} finally {
    $env:PATH = $originalPath
    $env:PYTHONPATH = $originalPythonPath
    $env:PYINSTALLER_CONFIG_DIR = $originalCache
    Pop-Location
}

