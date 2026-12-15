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

chcp 65001 >nul
setlocal
set "CLIP_PY=py"
set "CLIP_VERSION=-3.11"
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

"%CLIP_PY%" %CLIP_VERSION% -B -c "import numpy, yt_dlp, imageio_ffmpeg; from cv2 import CascadeClassifier; from zoneinfo import ZoneInfo; ZoneInfo('Asia/Dhaka')"
if errorlevel 1 (
    echo Run the dependency installation step in README.md.
    pause
    exit /b 1
)
"%CLIP_PY%" %CLIP_VERSION% -B -X utf8 -u "%~dp0auto_clipper_cli.py" %*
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
