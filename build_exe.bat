@echo off
setlocal enabledelayedexpansion
REM ============================================================
REM 扫描件智能纠偏工具 — 一站式打包脚本
REM
REM 产物结构：
REM   release\扫描件智能纠偏工具\
REM     ├── 扫描件智能纠偏工具.exe        (GUI 主程序, --windowed)
REM     ├── 扫描件智能纠偏工具-cli.exe     (CLI 命令行, --console)
REM     └── tesseract\                     (便携版 OCR 引擎)
REM         ├── tesseract.exe
REM         ├── *.dll
REM         └── tessdata\
REM             └── osd.traineddata
REM
REM release\ 是独立的干净目录，不含旧文件、wheel 或报告。
REM ============================================================

set "SCRIPT_DIR=%~dp0"
set "VENDOR_TESS=%SCRIPT_DIR%vendor\tesseract"
set "TESS_EXE=%VENDOR_TESS%\tesseract.exe"
set "OSD_DATA=%VENDOR_TESS%\tessdata\osd.traineddata"
set "RELEASE_DIR=%SCRIPT_DIR%release\扫描件智能纠偏工具"

echo ============================================================
echo  扫描件智能纠偏工具 — 一站式打包
echo ============================================================
echo.

REM ============================================================
REM 前置检查：Tesseract 便携文件完整性
REM ============================================================
set "HAS_TESS=0"
if exist "%TESS_EXE%" (
    if exist "%OSD_DATA%" (
        REM 检查是否至少有一个 DLL（tesseract.exe 需要 leptonica 等）
        set /a DLLS=0
        for %%f in ("%VENDOR_TESS%\*.dll") do set /a DLLS+=1
        if !DLLS! gtr 0 (
            set "HAS_TESS=1"
        )
    )
)

if "%HAS_TESS%"=="0" (
    echo [注意] 未找到完整的便携版 Tesseract 文件。
    echo.
    echo   一站式便携版需要 vendor\tesseract\ 目录包含：
    echo     tesseract.exe + *.dll（至少 1 个）+ tessdata\osd.traineddata
    echo.
    echo   请先运行: setup_tesseract_portable.bat
    echo.
    echo   或按照 setup_tesseract_portable.bat 中的手动指引放置文件。
    echo.
    choice /C YN /M "是否继续仅打包 EXE（不含 Tesseract，用户需自行安装）"
    if errorlevel 2 exit /b 1
    echo.
    echo ============================================================
    echo  仅打包模式（不含 Tesseract）
    echo ============================================================
)

REM ============================================================
REM Tesseract 冒烟测试（如果存在）
REM ============================================================
if "%HAS_TESS%"=="1" (
    echo [检查] 验证便携版 Tesseract 完整性 ...
    "%TESS_EXE%" --version >nul 2>&1
    if !ERRORLEVEL! neq 0 (
        echo [X] tesseract.exe 无法执行！可能缺少 VC++ 运行库或 DLL 不完整。
        echo     请重新运行 setup_tesseract_portable.bat 检查。
        echo     如继续打包，生成的发布包中 Tesseract 将无法使用。
        choice /C YN /M "是否继续"
        if errorlevel 2 exit /b 1
        set "HAS_TESS=0"
    ) else (
        REM 快速冒烟：确认 osd 模型可加载
        set "TESSDATA_PREFIX=%VENDOR_TESS%\tessdata"
        "%TESS_EXE%" --list-langs 2>&1 | findstr /I "osd" >nul
        if !ERRORLEVEL! neq 0 (
            echo [X] tesseract 不识别 osd 模型，请检查 tessdata\osd.traineddata
            choice /C YN /M "是否继续"
            if errorlevel 2 exit /b 1
            set "HAS_TESS=0"
        ) else (
            echo   [√] Tesseract 冒烟测试通过
        )
    )
    echo.
)

REM ============================================================
REM 第1步：清理旧构建产物
REM ============================================================
echo [1/4] 清理旧构建 ...

if exist "%SCRIPT_DIR%build" rmdir /s /q "%SCRIPT_DIR%build" 2>nul
if exist "%SCRIPT_DIR%dist"  rmdir /s /q "%SCRIPT_DIR%dist"  2>nul
if exist "%SCRIPT_DIR%*.spec" del /q "%SCRIPT_DIR%*.spec" 2>nul
if exist "%RELEASE_DIR%" rmdir /s /q "%RELEASE_DIR%" 2>nul
mkdir "%RELEASE_DIR%"

echo   [√] 已清理

REM ============================================================
REM 第2步：构建 GUI EXE（--windowed, main.py）
REM ============================================================
echo [2/4] PyInstaller 打包 GUI 版 ...

python -m PyInstaller --noconfirm --clean ^
  --onefile ^
  --windowed ^
  --name "扫描件智能纠偏工具" ^
  --collect-submodules fitz ^
  --collect-submodules pytesseract ^
  --collect-submodules PIL ^
  --collect-submodules cv2 ^
  --collect-submodules numpy ^
  --collect-submodules openpyxl ^
  --exclude-module PySide2 ^
  --exclude-module PySide6 ^
  --exclude-module PyQt6 ^
  --exclude-module torch ^
  --exclude-module tensorflow ^
  --exclude-module pandas ^
  --exclude-module sklearn ^
  --exclude-module scipy ^
  --exclude-module matplotlib ^
  --exclude-module seaborn ^
  --exclude-module notebook ^
  --exclude-module jupyter ^
  --exclude-module sympy ^
  --exclude-module pytest ^
  --exclude-module IPython ^
  --exclude-module django ^
  --exclude-module flask ^
  --exclude-module sqlalchemy ^
  main.py

if %ERRORLEVEL% neq 0 (
    echo [X] GUI EXE 打包失败！
    exit /b 1
)

set "DIST_GUI=%SCRIPT_DIR%dist\扫描件智能纠偏工具.exe"
if not exist "%DIST_GUI%" (
    echo [X] 未找到 GUI 打包产物
    exit /b 1
)
copy /Y "%DIST_GUI%" "%RELEASE_DIR%\" >nul
echo   [√] GUI EXE 打包完成

REM ---- 清理 spec/build，避免与 CLI 构建冲突 ----
if exist "%SCRIPT_DIR%build" rmdir /s /q "%SCRIPT_DIR%build" 2>nul
if exist "%SCRIPT_DIR%*.spec" del /q "%SCRIPT_DIR%*.spec" 2>nul

REM ============================================================
REM 第3步：构建 CLI EXE（--console, cli.py）
REM ============================================================
echo [3/4] PyInstaller 打包 CLI 版 ...

python -m PyInstaller --noconfirm --clean ^
  --onefile ^
  --console ^
  --name "扫描件智能纠偏工具-cli" ^
  --collect-submodules fitz ^
  --collect-submodules pytesseract ^
  --collect-submodules PIL ^
  --collect-submodules cv2 ^
  --collect-submodules numpy ^
  --collect-submodules openpyxl ^
  --exclude-module PySide2 ^
  --exclude-module PySide6 ^
  --exclude-module PyQt6 ^
  --exclude-module torch ^
  --exclude-module tensorflow ^
  --exclude-module pandas ^
  --exclude-module sklearn ^
  --exclude-module scipy ^
  --exclude-module matplotlib ^
  --exclude-module seaborn ^
  --exclude-module notebook ^
  --exclude-module jupyter ^
  --exclude-module sympy ^
  --exclude-module pytest ^
  --exclude-module IPython ^
  --exclude-module django ^
  --exclude-module flask ^
  --exclude-module sqlalchemy ^
  cli.py

if %ERRORLEVEL% neq 0 (
    echo [X] CLI EXE 打包失败！
    exit /b 1
)

set "DIST_CLI=%SCRIPT_DIR%dist\扫描件智能纠偏工具-cli.exe"
if not exist "%DIST_CLI%" (
    echo [X] 未找到 CLI 打包产物
    exit /b 1
)
copy /Y "%DIST_CLI%" "%RELEASE_DIR%\" >nul
echo   [√] CLI EXE 打包完成

REM ============================================================
REM 第4步：复制 Tesseract 便携文件（如果存在）
REM ============================================================
if "%HAS_TESS%"=="1" (
    echo [4/4] 复制便携版 Tesseract ...

    set "TESS_DEST=%RELEASE_DIR%\tesseract"
    xcopy /E /I /Q /Y "%VENDOR_TESS%" "!TESS_DEST!" >nul

    set /a FILE_COUNT=0
    for /r "!TESS_DEST!" %%f in (*) do set /a FILE_COUNT+=1

    echo   [√] 已复制 !FILE_COUNT! 个文件到 release\扫描件智能纠偏工具\tesseract\
) else (
    echo [4/4] 跳过（无便携 Tesseract）
)

REM ---- 清理 PyInstaller 临时目录 ----
if exist "%SCRIPT_DIR%build" rmdir /s /q "%SCRIPT_DIR%build" 2>nul
if exist "%SCRIPT_DIR%dist"  rmdir /s /q "%SCRIPT_DIR%dist"  2>nul
if exist "%SCRIPT_DIR%*.spec" del /q "%SCRIPT_DIR%*.spec" 2>nul

REM ============================================================
REM 完成
REM ============================================================
echo.
echo ============================================================
if "%HAS_TESS%"=="1" (
    echo  一站式便携版打包完成！
) else (
    echo  EXE 打包完成（不含 Tesseract）
)
echo ============================================================
echo.
echo  发布目录: %RELEASE_DIR%\
echo.
echo  包含文件:
dir /B "%RELEASE_DIR%"

if "%HAS_TESS%"=="1" (
    echo.
    echo  便携发布包内置完整 OCR 引擎和方向检测模型。
    echo  用户解压后直接运行 EXE，无需安装任何依赖。
    echo.
    echo  命令行用法:
    echo    扫描件智能纠偏工具.exe               ← 启动 GUI
    echo    扫描件智能纠偏工具-cli.exe --dry-run test.pdf  ← 命令行检测
    echo    扫描件智能纠偏工具-cli.exe input.pdf            ← 命令行处理
    echo    扫描件智能纠偏工具-cli.exe --manual input.pdf 3:90  ← 手动指定
    echo.
    echo  建议：用 7-Zip 压缩整个 release\ 文件夹为 zip 即可分发。
) else (
    echo.
    echo  用户仍需单独安装 Tesseract OCR。
    echo  如需一站式便携版，请先运行 setup_tesseract_portable.bat。
)

endlocal
