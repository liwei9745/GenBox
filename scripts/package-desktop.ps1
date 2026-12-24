# GenBox 桌面版（Electron）打包脚本
#
# 产出：electron/dist/GenBox-<version>-win-x64.exe（NSIS 安装包）
#       electron/dist/GenBox-<version>-win-x64.zip（免安装绿色版，解压即用）
#
# 依赖（仅打包机需要，终端用户不需要）：
#   - Python 3.10+ 与 requirements-build.txt（PyInstaller 打后端单文件）
#   - Rust 工具链（编译 OpenTake 宿主 release 版）
#   - Node.js + npm（Electron / electron-builder）
#   - 一份 Windows 版 ffmpeg（默认取 C:\ffmpeg\bin，可用 -FfmpegSource 指定）

[CmdletBinding()]
param(
    [string]$FfmpegSource = "C:\ffmpeg\bin",
    [string]$OpenTakeRoot = "e:\AI\OpenTake-genbox-adapter",
    [switch]$SkipBackend,
    [switch]$SkipOpenTake,
    [switch]$SkipInstall
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

function Step($text) {
    Write-Host ""
    Write-Host "=== $text ===" -ForegroundColor Cyan
}

# ── 1. 后端单文件（内含 Python 运行时与全部依赖）────────────────
if (-not $SkipBackend) {
    Step "构建后端 GenBox.exe（PyInstaller）"
    python build.py
    if (-not (Test-Path "dist/GenBox.exe")) { throw "dist/GenBox.exe 未生成" }
}

# ── 2. OpenTake 宿主（Tauri release）────────────────────────────
$openTakeTarget = Join-Path $root "vendor/opentake/opentake.exe"
if (-not $SkipOpenTake) {
    Step "构建 OpenTake 宿主（release）"
    if (-not (Test-Path $OpenTakeRoot)) { throw "找不到 OpenTake 源码目录：$OpenTakeRoot" }
    Push-Location $OpenTakeRoot
    try {
        # 不编译 whisper/ort 原生后端（需要 CMake + libclang），GenBox 只用剪辑/导出能力。
        cargo build --release --no-default-features `
            --features "playback-engine,embed-bridge,custom-protocol" -p opentake-tauri
    }
    finally {
        Pop-Location
    }
    $built = Join-Path $OpenTakeRoot "target/release/opentake.exe"
    if (-not (Test-Path $built)) { throw "OpenTake release 构建产物缺失：$built" }
    New-Item -ItemType Directory -Force (Split-Path $openTakeTarget) | Out-Null
    Copy-Item $built $openTakeTarget -Force
}
if (-not (Test-Path $openTakeTarget)) { throw "vendor/opentake/opentake.exe 缺失" }

# ── 3. ffmpeg / ffprobe ────────────────────────────────────────
Step "整理 ffmpeg"
$ffmpegTarget = Join-Path $root "vendor/ffmpeg"
New-Item -ItemType Directory -Force $ffmpegTarget | Out-Null
foreach ($tool in @("ffmpeg.exe", "ffprobe.exe")) {
    $source = Join-Path $FfmpegSource $tool
    if (-not (Test-Path $source)) { throw "缺少 $source（用 -FfmpegSource 指定 ffmpeg 所在目录）" }
    Copy-Item $source (Join-Path $ffmpegTarget $tool) -Force
}

# ── 4. WebView2 引导程序（仅 Windows 10 旧版本需要）─────────────
Step "准备 WebView2 引导程序"
$webview2 = Join-Path $root "vendor/webview2/MicrosoftEdgeWebview2Setup.exe"
if (-not (Test-Path $webview2)) {
    New-Item -ItemType Directory -Force (Split-Path $webview2) | Out-Null
    Invoke-WebRequest -Uri "https://go.microsoft.com/fwlink/p/?LinkId=2124703" `
        -OutFile $webview2 -UseBasicParsing
}

# ── 5. Electron 外壳与安装包 ───────────────────────────────────
Step "打包 Electron 安装包与绿色版"
Push-Location (Join-Path $root "electron")
try {
    if (-not $SkipInstall -or -not (Test-Path "node_modules")) {
        npm ci --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { npm install --no-audit --no-fund }
    }
    # npm 有时会跳过 electron 的 postinstall，这里补一次二进制下载。
    if (-not (Test-Path "node_modules/electron/dist/electron.exe")) {
        node node_modules/electron/install.js
    }
    npx electron-builder --win nsis zip
    if ($LASTEXITCODE -ne 0) { throw "electron-builder 失败" }
}
finally {
    Pop-Location
}

Step "完成"
Get-ChildItem (Join-Path $root "electron/dist") -Filter "GenBox-*" |
    Select-Object Name, @{n = "MB"; e = { [math]::Round($_.Length / 1MB, 1) } } |
    Format-Table -AutoSize