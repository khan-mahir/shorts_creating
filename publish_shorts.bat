@echo off
title YouTube Shorts, Facebook Reels, and Instagram Reels Uploader
cd /d "%~dp0"
chcp 65001 >nul
setlocal
set "CLIP_PY=py"
set "CLIP_VERSION=-3.11"
if exist "%USERPROFILE%\AppData\Local\Programs\Python\Python311\python.exe" (
    set "CLIP_PY=%USERPROFILE%\AppData\Local\Programs\Python\Python311\python.exe"
    set "CLIP_VERSION="
)
echo Folder publishing selects up to two reviewed clips. See TOP_2.txt.
if exist "%~dp0.venv\Scripts\python.exe" (
    set "CLIP_PY=%~dp0.venv\Scripts\python.exe"
    set "CLIP_VERSION="
)
"%CLIP_PY%" %CLIP_VERSION% -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>nul
if errorlevel 1 (
    echo Python 3.11 is required. Follow the setup instructions in README.md.
    pause
    exit /b 1
)
"%CLIP_PY%" %CLIP_VERSION% -B -X utf8 -u "%~dp0publish_shorts.py" %*
if errorlevel 1 (
    pause
    exit /b 1
)
