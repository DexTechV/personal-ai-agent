@echo off
title Project Nadeem (نديم) — Live Assistant
cd /d "%~dp0"
echo ===========================================================================
echo    Starting Project Nadeem Live WhatsApp Assistant...
echo ===========================================================================
echo Cleaning up old background sessions...
taskkill /F /IM node.exe >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq Project Nadeem*" /IM python.exe >nul 2>&1

python run_live.py 1
pause
