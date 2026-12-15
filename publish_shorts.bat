@echo off
title YouTube Shorts, Facebook Reels, and Instagram Reels Uploader
cd /d "%~dp0"
chcp 65001 >nul
py -3.11 --version >nul 2>nul
if errorlevel 1 (
    echo Install Python 3.11 with the Windows Python Launcher enabled.
    pause
    exit /b 1
)
py -3.11 -B -X utf8 -u "%~dp0publish_shorts.py"
if errorlevel 1 (
    pause
    exit /b 1
)
