@echo off
title YouTube Stream Shorts Clipper
color 0A
cls
echo ======================================================================
echo       YOUTUBE SHORTS AUTO-CLIPPER (SPLIT-SCREEN + FACECAM)
echo ======================================================================
echo  - Format: 9:16 Vertical (1080x1920)
echo  - Layout: Gameplay top + zoomed facecam bottom + captions
echo  - Duration: 45 Seconds each
echo  - ChatterMate API temporarily disabled
echo  - Uses the local keyword-based clipper
echo ======================================================================
echo.

set /p YT_URL="Paste YouTube Video URL: "

if "%YT_URL%"=="" (
    echo [ERROR] No URL provided. Exiting.
    pause
    exit /b
)

echo.
echo [+] Starting auto-clipping process...
echo.

where py >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python Launcher was not found. Install Python 3.11 and enable the Python Launcher.
    pause
    exit /b 1
)

py -3.11 --version >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python 3.11 was not found. Install Python 3.11 ^(64-bit^) first.
    pause
    exit /b 1
)

py -3.11 -c "import cv2, yt_dlp, imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Required Python packages are missing.
    echo Run: py -3.11 -m pip install -r requirements.txt
    pause
    exit /b 1
)

py -3.11 -u "%~dp0auto_clipper_cli.py" "%YT_URL%"
if errorlevel 1 (
    echo [ERROR] The clipper failed. See the output above.
    pause
    exit /b 1
)

echo.
echo ======================================================================
echo Finished! Check the 'generated_shorts' folder.
echo Copy per-app captions from UPLOAD_READY.txt
echo Suggested times and scoreboard: POSTING_PLAN.txt
echo ======================================================================
pause
