@echo off
title YouTube Stream Shorts Clipper
color 0A
cls
echo ======================================================================
echo       YOUTUBE SHORTS AUTO-CLIPPER
echo ======================================================================
echo  - Format: 9:16 Vertical (1080x1920)
echo  - Layout: Split-screen for gaming streams, full-screen crop for other videos
echo  - Duration: 45 Seconds each
echo  - ChatterMate API temporarily disabled
echo  - Ranks moments locally using video, audio and captions
echo  - Scans the entire source and makes up to 10 strong clips
echo ======================================================================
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

py -3.11 -c "import cv2, numpy, yt_dlp, imageio_ffmpeg" >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Required Python packages are missing.
    echo Run: py -3.11 -m pip install -r requirements.txt
    pause
    exit /b 1
)

py -3.11 -X utf8 -u "%~dp0auto_clipper_cli.py" %*
if errorlevel 1 (
    echo [ERROR] The clipper failed. See the output above.
    pause
    exit /b 1
)

echo.
echo ======================================================================
echo Finished! Check the 'generated_shorts' folder.
echo Run publish_shorts.bat to review and schedule these clips
echo Suggested times and scoreboard: POSTING_PLAN.txt
echo ======================================================================
pause
