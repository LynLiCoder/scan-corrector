@echo off
setlocal enabledelayedexpansion
REM ============================================================
REM 准备 Tesseract OCR 便携文件 — 安全版
REM
REM 安全设计：
REM   - osd.traineddata: SHA-256 校验通过才接受
REM   - Tesseract 安装包: 下载后显示 SHA-256，用户人工确认
REM   - 用 7z 提取安装包，绝不执行下载的 exe
REM   - 无法自动提取时给出清晰的手动指引
REM   - 提取后执行 tesseract --version + OSD 冒烟测试
REM ============================================================

set "VENDOR_DIR=%~dp0vendor\tesseract"
set "TESSDATA_DIR=%VENDOR_DIR%\tessdata"
set "TEMP_DIR=%~dp0vendor\_tmp"

set "TESS_VERSION=5.4.0.20240606"
set "INSTALLER=tesseract-ocr-w64-setup-%TESS_VERSION%.exe"
set "INSTALLER_PATH=%TEMP_DIR%\%INSTALLER%"

REM ---- osd.traineddata SHA-256（已知正确值，约 10.1 MB）----
set "OSD_SHA256=E19F2AE860792FDF372CF48D8CE70AE5DA3C4052962FE22E9DE1F680C374BB0E"

REM ---- tesseract 安装包 SHA-256（已知正确值，约 48 MB）----
set "TESS_SHA256=C885FFF6998E0608BA4BB8AB51436E1C6775C2BAFC2559A19B423E18678B60C9"
set "TESS_SIGNER=Universität Mannheim"

echo ============================================================
echo  准备 Tesseract OCR 便携文件（安全校验版）
echo ============================================================
echo.

REM ---- 检查是否已就绪 ----
if exist "%VENDOR_DIR%\tesseract.exe" (
    if exist "%TESSDATA_DIR%\osd.traineddata" (
        echo [√] vendor\tesseract\ 已包含所需文件。
        echo.
        echo     如需重新获取，请先删除 vendor\tesseract\ 目录后重试。
        goto :done
    )
)

REM ---- 创建目录 ----
if not exist "%VENDOR_DIR%" mkdir "%VENDOR_DIR%"
if not exist "%TESSDATA_DIR%" mkdir "%TESSDATA_DIR%"
if not exist "%TEMP_DIR%" mkdir "%TEMP_DIR%"

REM ============================================================
REM 第1步：下载 osd.traineddata（方向检测模型，约 10.1 MB）
REM ============================================================
echo [1/3] 下载方向检测模型 osd.traineddata ...
echo       来源: GitHub tesseract-ocr/tessdata
echo       大小: 约 10.1 MB

set "OSD_URL=https://github.com/tesseract-ocr/tessdata/raw/main/osd.traineddata"
set "OSD_FILE=%TEMP_DIR%\osd.traineddata"

powershell -NoProfile -Command ^
  "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; ^
   $ProgressPreference = 'SilentlyContinue'; ^
   try { ^
     Invoke-WebRequest -Uri '%OSD_URL%' -OutFile '%OSD_FILE%' -UseBasicParsing ^
   } catch { exit 1 }"

if %ERRORLEVEL% neq 0 (
    echo [X] osd.traineddata 下载失败（网络问题或 GitHub 不可达）
    goto :manual_osd
)

REM ---- 校验 SHA-256 ----
powershell -NoProfile -Command ^
  "$hash = (Get-FileHash -Path '%OSD_FILE%' -Algorithm SHA256).Hash; ^
   if ($hash -eq '%OSD_SHA256%') { exit 0 } else { Write-Host \"[X] SHA-256 不匹配! 预期: %OSD_SHA256% 实际: $hash\"; exit 1 }"

if %ERRORLEVEL% neq 0 (
    echo [X] osd.traineddata 校验失败！文件可能被篡改，已拒绝。
    del "%OSD_FILE%" 2>nul
    goto :manual_osd
)

move /Y "%OSD_FILE%" "%TESSDATA_DIR%\osd.traineddata" >nul
echo   [√] osd.traineddata 下载并校验通过

REM ============================================================
REM 第2步：下载 Tesseract 安装包
REM ============================================================
echo.
echo [2/3] 下载 Tesseract OCR v%TESS_VERSION% ...
echo       来源: GitHub UB-Mannheim releases
echo       大小: 约 48 MB

set "TESS_URL=https://github.com/UB-Mannheim/tesseract/releases/download/v%TESS_VERSION%/%INSTALLER%"

powershell -NoProfile -Command ^
  "[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; ^
   $ProgressPreference = 'SilentlyContinue'; ^
   try { ^
     Invoke-WebRequest -Uri '%TESS_URL%' -OutFile '%INSTALLER_PATH%' -UseBasicParsing ^
   } catch { exit 1 }"

if %ERRORLEVEL% neq 0 (
    echo [X] 安装包下载失败（网络问题、URL 变更或 GitHub 不可达）
    del "%INSTALLER_PATH%" 2>nul
    goto :manual_tesseract
)

REM ---- 双重校验：SHA-256 + Authenticode 签名（任一通过即可）----
echo.
echo   [i] 安装包下载完成，开始安全校验 ...

set "VERIFY_OK=0"

REM 第1道防线：SHA-256 哈希比对
powershell -NoProfile -Command ^
  "$hash = (Get-FileHash -Path '%INSTALLER_PATH%' -Algorithm SHA256).Hash; ^
   if ($hash -eq '%TESS_SHA256%') { ^
     Write-Host \"   [√] SHA-256 匹配\"; ^
     exit 0 ^
   } else { ^
     Write-Host \"   [i] SHA-256 不匹配预期值\"; ^
     Write-Host \"   预期: %TESS_SHA256%\"; ^
     Write-Host \"   实际: $hash\"; ^
     exit 1 ^
   }"

if %ERRORLEVEL% equ 0 (
    set "VERIFY_OK=1"
) else (
    REM 第2道防线：Authenticode 签名 + 签名者校验
    echo   尝试 Authenticode 签名验证 ...
    powershell -NoProfile -Command ^
      "$sig = Get-AuthenticodeSignature -FilePath '%INSTALLER_PATH%'; ^
       if ($sig.Status -eq 'Valid' -and $sig.SignerCertificate.Subject -match 'Universit.*t Mannheim') { ^
         Write-Host \"   [√] 数字签名有效，签名者匹配: Universität Mannheim\"; ^
         exit 0 ^
       } else { ^
         Write-Host \"   [X] 签名状态: $($sig.Status)\"; ^
         if ($sig.SignerCertificate) { ^
           Write-Host \"   签名者: $($sig.SignerCertificate.Subject)\" ^
         }; ^
         exit 1 ^
       }" && set "VERIFY_OK=1"
)

if "!VERIFY_OK!"=="1" (
    echo   [√] 安装包通过安全校验，自动继续提取。
) else (
    echo.
    echo [X] 安装包未能通过 SHA-256 或签名校验！
    echo     文件可能不是官方构建，或被中间人篡改。
    echo.
    echo     如确认从以下地址手动下载，可强制继续：
    echo       https://github.com/UB-Mannheim/tesseract/releases/tag/v%TESS_VERSION%
    echo.
    choice /C YN /M "是否强制继续"
    if errorlevel 2 (
        del "%INSTALLER_PATH%" 2>nul
        goto :manual_tesseract
    )
)

REM ============================================================
REM 第3步：安全提取（用 7z，不执行安装包）
REM ============================================================
echo.
echo [3/3] 从安装包安全提取文件 ...

REM ---- 查找 7z ----
set "SZ_EXE="
for %%p in (
    "C:\Program Files\7-Zip\7z.exe"
    "C:\Program Files (x86)\7-Zip\7z.exe"
    "%ProgramFiles%\7-Zip\7z.exe"
) do (
    if exist %%p set "SZ_EXE=%%~p"
)
where 7z.exe >nul 2>&1 && set "SZ_EXE=7z.exe"

if "%SZ_EXE%"=="" (
    echo.
    echo [注意] 未找到 7-Zip，无法自动提取。
    echo.
    echo 请手动操作（任选其一）：
    echo.
    echo   方案A（推荐）：安装 7-Zip 后重新运行本脚本
    echo     winget install 7zip.7zip
    echo     https://7-zip.org/
    echo.
    echo   方案B：手动用 7-Zip / WinRAR 打开安装包
    echo     "%INSTALLER_PATH%"
    echo     把里面的 tesseract.exe 和所有 *.dll 解压到：
    echo     "%VENDOR_DIR%"
    echo.
    goto :cleanup
)

echo   使用 7z: %SZ_EXE%
"%SZ_EXE%" x "%INSTALLER_PATH%" -o"%TEMP_DIR%\extracted" -y >nul 2>&1

if not exist "%TEMP_DIR%\extracted\tesseract.exe" (
    echo [X] 提取失败。安装包结构可能已变化。
    goto :manual_tesseract
)

REM ---- 复制 tesseract.exe 和所有 DLL 到 vendor ----
copy /Y "%TEMP_DIR%\extracted\tesseract.exe" "%VENDOR_DIR%\" >nul
set /a DLL_COUNT=0
for %%f in ("%TEMP_DIR%\extracted\*.dll") do (
    copy /Y "%%f" "%VENDOR_DIR%\" >nul
    set /a DLL_COUNT+=1
)
echo   [√] 已提取 tesseract.exe + !DLL_COUNT! 个 DLL 到 %VENDOR_DIR%

REM ============================================================
REM 冒烟测试
REM ============================================================
echo.
echo [测试] 验证 Tesseract 是否可执行 ...

set "TEST_TESSDATA=%VENDOR_DIR%\tessdata"
"%VENDOR_DIR%\tesseract.exe" --version >nul 2>&1
if %ERRORLEVEL% neq 0 (
    echo [X] tesseract.exe 执行失败！可能缺少必须的 DLL 或 VC 运行库。
    echo     请确保已安装 Visual C++ Redistributable:
    echo     https://aka.ms/vs/17/release/vc_redist.x64.exe
    goto :eof
)
echo   [√] tesseract --version 通过

REM ---- 验证 osd.traineddata 被识别 ----
set "TESSDATA_PREFIX=%TESSDATA_DIR%"
"%VENDOR_DIR%\tesseract.exe" --list-langs 2>&1 | findstr /I "osd" >nul
if %ERRORLEVEL% neq 0 (
    echo [X] tesseract 未识别到 osd 模型！
    echo     tessdata 目录: %TESSDATA_DIR%
    echo     请确认 osd.traineddata 文件完整且未被损坏。
    goto :eof
)
echo   [√] osd 模型加载通过

REM ---- 清理 ----
:cleanup
echo.
echo 清理临时文件 ...
rmdir /s /q "%TEMP_DIR%" 2>nul

:done
echo.
echo ============================================================
echo  便携文件状态检查
echo ============================================================
set "ALL_OK=1"

if exist "%VENDOR_DIR%\tesseract.exe" (
    echo   [√] tesseract.exe
) else (
    echo   [X] tesseract.exe — 缺失
    set "ALL_OK=0"
)

set /a DLL_FOUND=0
for %%f in ("%VENDOR_DIR%\*.dll") do set /a DLL_FOUND+=1
if !DLL_FOUND! gtr 0 (
    echo   [√] DLL 文件: !DLL_FOUND! 个
) else (
    echo   [X] DLL 文件缺失 — tesseract.exe 可能无法运行
    set "ALL_OK=0"
)

if exist "%TESSDATA_DIR%\osd.traineddata" (
    echo   [√] osd.traineddata
) else (
    echo   [X] osd.traineddata — 缺失
    set "ALL_OK=0"
)

if "%ALL_OK%"=="1" (
    echo.
    echo === 便携文件已全部就绪 ===
    echo 现在可以运行 build_exe.bat 生成一站式发布包。
) else (
    echo.
    echo === 文件不完整，请按上述手动指引补全后重试 ===
)
goto :eof

REM ============================================================
REM 手动备用指引
REM ============================================================
:manual_osd
echo.
echo ============================================================
echo  手动获取 osd.traineddata（约 10.1 MB）
echo ============================================================
echo.
echo   浏览器打开:
echo     https://github.com/tesseract-ocr/tessdata/raw/main/osd.traineddata
echo.
echo   下载后放入:
echo     %TESSDATA_DIR%
echo.
echo   SHA-256（需匹配）:
echo     %OSD_SHA256%
echo.
echo   校验命令:
echo     certutil -hashfile "%TESSDATA_DIR%\osd.traineddata" SHA256
goto :eof

:manual_tesseract
echo.
echo ============================================================
echo  手动获取 Tesseract OCR
echo ============================================================
echo.
echo   浏览器打开:
echo     https://github.com/UB-Mannheim/tesseract/releases
echo.
echo   下载最新 Windows 64-bit 安装包（约 48 MB）。
echo   SHA-256 请在官方发布页确认后，用 7-Zip 打开 .exe，提取:
echo     - tesseract.exe
echo     - 所有 *.dll
echo.
echo   放入: %VENDOR_DIR%
echo.
echo   也可运行安装包后从 C:\Program Files\Tesseract-OCR\ 复制。
goto :eof
