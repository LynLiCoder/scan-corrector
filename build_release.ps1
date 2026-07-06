$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$VendorTess = Join-Path $ScriptDir "vendor\tesseract"
$TessExe = Join-Path $VendorTess "tesseract.exe"
$OsdData = Join-Path $VendorTess "tessdata\osd.traineddata"
$ReleaseRoot = Join-Path $ScriptDir "release"
$ReleaseDir = Join-Path $ReleaseRoot "扫描件智能纠偏工具"
$SpecFile = Join-Path $ScriptDir "build_dual_onedir.spec"
$DistDir = Join-Path $ScriptDir "dist\扫描件智能纠偏工具"
$DefaultBuildPython = Join-Path $ScriptDir ".venv-build\Scripts\python.exe"
$PythonExe = if ($env:BUILD_PYTHON) { $env:BUILD_PYTHON } elseif (Test-Path -LiteralPath $DefaultBuildPython) { $DefaultBuildPython } else { "python" }

Write-Host "============================================================"
Write-Host "scan-corrector onedir release build"
Write-Host "============================================================"

if (-not (Test-Path -LiteralPath $SpecFile)) {
    throw "Missing build_dual_onedir.spec"
}

$hasTess = (Test-Path -LiteralPath $TessExe) -and
           (Test-Path -LiteralPath $OsdData) -and
           ((Get-ChildItem -LiteralPath $VendorTess -Filter *.dll -ErrorAction SilentlyContinue | Measure-Object).Count -gt 0)

if ($hasTess) {
    Write-Host "[CHECK] Testing portable Tesseract ..."
    & $TessExe --version | Out-Null
    $tessdataDir = Join-Path $VendorTess "tessdata"
    $env:TESSDATA_PREFIX = $tessdataDir
    $langs = & $TessExe --tessdata-dir $tessdataDir --list-langs 2>&1
    if ($LASTEXITCODE -ne 0 -or (($langs -join "`n") -notmatch "osd")) {
        throw "Portable Tesseract cannot load osd.traineddata"
    }
    Write-Host "[OK] Tesseract smoke test passed"
} else {
    Write-Host "[WARN] Portable Tesseract was not found or is incomplete. Building EXE only."
}

Write-Host "[1/4] Cleaning old build output ..."
foreach ($path in @((Join-Path $ScriptDir "build"), (Join-Path $ScriptDir "dist"), $ReleaseRoot)) {
    if (Test-Path -LiteralPath $path) {
        Remove-Item -LiteralPath $path -Recurse -Force
    }
}
New-Item -ItemType Directory -Path $ReleaseRoot | Out-Null
Write-Host "[OK] Cleaned"

Write-Host "[2/4] Building GUI and CLI with shared onedir dependencies ..."
Write-Host "[INFO] Python: $PythonExe"
Push-Location $ScriptDir
try {
    & $PythonExe -m PyInstaller --noconfirm --clean $SpecFile
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed" }
} finally {
    Pop-Location
}

$GuiExe = Join-Path $DistDir "扫描件智能纠偏工具.exe"
$CliExe = Join-Path $DistDir "扫描件智能纠偏工具-cli.exe"
if (-not (Test-Path -LiteralPath $GuiExe)) { throw "GUI executable was not created" }
if (-not (Test-Path -LiteralPath $CliExe)) { throw "CLI executable was not created" }
New-Item -ItemType Directory -Path $ReleaseDir -Force | Out-Null
$ReleaseInternal = Join-Path $ReleaseDir "_internal"
if (Test-Path -LiteralPath $ReleaseInternal) {
    Remove-Item -LiteralPath $ReleaseInternal -Recurse -Force
}
New-Item -ItemType Directory -Path $ReleaseInternal | Out-Null
Copy-Item -Path (Join-Path (Join-Path $DistDir "_internal") "*") -Destination $ReleaseInternal -Recurse -Force
Copy-Item -LiteralPath $GuiExe -Destination $ReleaseDir -Force
Copy-Item -LiteralPath $CliExe -Destination $ReleaseDir -Force
Write-Host "[OK] Copied GUI and CLI release files"

Write-Host "[3/4] Preparing release folder ..."
if ($hasTess) {
    Copy-Item -LiteralPath $VendorTess -Destination (Join-Path $ReleaseDir "tesseract") -Recurse -Force
    Write-Host "[OK] Copied portable Tesseract"
}
Copy-Item -LiteralPath (Join-Path $ScriptDir "RELEASE_NOTES.md") -Destination (Join-Path $ReleaseDir "使用说明.md") -Force
Copy-Item -LiteralPath (Join-Path $ScriptDir "RELEASE_NOTES.txt") -Destination (Join-Path $ReleaseDir "使用说明.txt") -Force

Get-ChildItem -LiteralPath $ReleaseDir -Recurse -File |
    Where-Object { $_.Name -match "^(processing_report|analysis_report|manual_report).*\.(json|xlsx)$" } |
    Remove-Item -Force
Write-Host "[OK] Release folder prepared"

Write-Host "[4/4] Writing SHA256SUMS.txt ..."
$hashPath = Join-Path $ReleaseDir "SHA256SUMS.txt"
$hashLines = Get-ChildItem -LiteralPath $ReleaseDir -Filter "*.exe" | Sort-Object Name | ForEach-Object {
    $hash = Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256
    "$($hash.Hash.ToLowerInvariant())  $($_.Name)"
}
# UTF-8 without BOM (PowerShell 5.1 的 UTF8 默认带 BOM)
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)
[System.IO.File]::WriteAllLines($hashPath, $hashLines, $utf8NoBom)
Write-Host "[OK] SHA256SUMS.txt created"

foreach ($path in @((Join-Path $ScriptDir "build"), (Join-Path $ScriptDir "dist"))) {
    if (Test-Path -LiteralPath $path) {
        Remove-Item -LiteralPath $path -Recurse -Force
    }
}

if (Get-ChildItem -LiteralPath $ReleaseDir -Recurse -File |
    Where-Object { $_.Name -match "^processing_report.*\.(json|xlsx)$" }) {
    throw "Release folder still contains processing reports"
}

Write-Host "============================================================"
Write-Host "Release build complete"
Write-Host "Release folder: $ReleaseDir"
Write-Host "============================================================"
Get-ChildItem -LiteralPath $ReleaseDir | Select-Object Mode, Length, Name | Format-Table -AutoSize


